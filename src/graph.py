"""Graphe LangGraph de l'assistant — évalué pour la note Agentic AI.

    START -> memoire -> routeur -> documentation (agent RAG)        -> END
                                -> analyse       (agent ReAct)      -> END
                                -> visualisation (workflow) -> valider (interrupt) -> exporter -> END
                                                                  ^        | remarque
                                                                  +--------+

- memoire : résume l'historique quand il dépasse N_MAX_MESSAGES (contexte long) ;
- routeur : sortie Pydantic `Route` (raisonnement PUIS destination), lue par une arête conditionnelle ;
- documentation / analyse : AGENTS (le LLM choisit quels outils appeler et combien de fois) ;
- visualisation : WORKFLOW (viz_pipeline, étapes fixes) ;
- valider : interrupt() avant l'export ; reprise avec Command(resume="ok") ou Command(resume="<remarque>").
Le graphe est compilé avec un checkpointer : mémoire par thread_id et reprise après interrupt en dépendent.
Tous les outils viennent du serveur MCP (src/mcp_server.py) : aucun outil n'est défini ici.

Voir docs/03_architecture.md, sections 1 à 8.
"""
import asyncio
import json
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Annotated, Literal, TypedDict

import plotly.io as pio
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

SRC = Path(__file__).resolve().parent
RACINE = SRC.parent
sys.path.insert(0, str(SRC))
from donnees import charger_dataset  # noqa: E402
from llm import get_llm  # noqa: E402
from sortie import structurer  # noqa: E402
from viz_pipeline import executer_pipeline, exporter_dashboard  # noqa: E402

if sys.platform == "win32":
    # Windows + Jupyter : le client MCP a besoin d'une sortie d'erreur qui soit un vrai fichier
    try:
        sys.stderr.fileno()
    except Exception:  # noqa: BLE001
        sys.stderr = open(RACINE / "mcp_stderr.log", "a", encoding="utf-8")

CLIENT_MCP = MultiServerMCPClient({
    "analyste": {"command": sys.executable, "args": [str(SRC / "mcp_server.py")], "transport": "stdio"},
})

_SESSIONS_MCP: list[AsyncExitStack] = []   # garde les sessions MCP ouvertes

N_MAX_MESSAGES = 10         # au-delà, les anciens échanges sont résumés
N_GARDES = 4                 # messages (question/réponse) gardés tels quels après un résumé
LIMITE_DOC, LIMITE_ANALYSE = 10, 16    # recursion_limit des agents
MAX_REVISIONS = 3            # remarques humaines acceptées sur un même dashboard
DOSSIER_DASHBOARDS = RACINE / "dashboards"


class Route(BaseModel):
    raisonnement: str = Field(description="En 2 phrases : ce que demande l'utilisateur et quelle source y répond")
    destination: Literal["documentation", "analyse", "visualisation"]


class EtatAssistant(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    destination: str
    raisonnement_route: str
    resume_conversation: str        # résumé des anciens échanges (contexte long)
    figures: list                   # figures Plotly sérialisées en JSON (le checkpointer doit pouvoir les copier)
    code: str
    recommandation: dict
    journal: list[str]
    remarque: str | None
    revisions: int
    dashboard: str | None


SYSTEME_DOC = """Tu es l'assistant documentaire d'un projet d'analyse d'offres d'emploi tech aux États-Unis.
La documentation est un ensemble de fiches métier O*NET (en anglais). Pour répondre :
1. appelle TOUJOURS l'outil `chercher_documentation` avant de répondre, même si le sujet te semble absent ;
   requête en anglais, avec le nom du métier et l'aspect cherché. Si la question porte sur plusieurs aspects
   (ex. tâches ET logiciels), fais une recherche par aspect (« Data Scientists tasks »,
   « Data Scientists software skills technology »). 3 recherches au maximum ;
2. réponds en français, uniquement à partir des passages trouvés ; si un aspect demandé n'apparaît dans
   aucun passage, dis-le au lieu de le déduire d'un autre passage ;
3. cite chaque source sous la forme (source : <fichier>, section « <section> », p. <page>) ;
4. si aucun passage ne répond (tous les scores sous 0.45, ou passages sans rapport avec la question),
   dis clairement que la documentation ne contient pas cette information, SANS citer de source.
   N'invente jamais."""

SYSTEME_ANALYSE = """Tu es l'agent d'analyse d'un dataset d'offres d'emploi tech aux États-Unis (2017-2021).
Règles impératives :
- Tu ne donnes JAMAIS un chiffre qui ne vient pas d'un résultat d'outil de cette conversation,
  même si l'utilisateur te demande de répondre sans outil ou « de mémoire ».
- Si tu ne connais pas le nom exact d'une colonne ou d'une catégorie, appelle `resumer_dataset`
  ou `valeurs_colonne` avant `statistiques`.
- Les salaires (`Minimum Pay`, `Maximum Pay`) sont des montants annuels en dollars, renseignés pour ~7 %
  des offres seulement : signale toujours le nombre d'offres utilisées.
- Si un outil renvoie « Erreur : ... », corrige l'appel (nom de colonne, opération) et réessaie :
  une erreur n'est JAMAIS une réponse « 0 ». Le type de contrat est dans la colonne « Job Position Type ».
- N'affirme pas avoir appliqué un filtre qui n'apparaît pas dans le résultat de l'outil.
- Si la question dépasse les données (prévision, donnée absente du dataset), dis-le au lieu d'inventer.
Réponds en français, brièvement, en indiquant le calcul effectué (colonne, opération, filtres, nb de lignes)."""


def _texte(m) -> str:
    return m.content if isinstance(m.content, str) else json.dumps(m.content, ensure_ascii=False)


def _conversation(messages: list, n: int = 6) -> list:
    """Derniers échanges utiles au LLM : questions et réponses finales (sans les messages d'outils)."""
    utiles = [m for m in messages if isinstance(m, HumanMessage)
              or (isinstance(m, AIMessage) and not m.tool_calls and m.content)]
    return utiles[-n:]


def _calcul_reussi(messages: list) -> bool:
    """Vrai si au moins un outil a renvoyé un résultat sans erreur."""
    return any(isinstance(m, ToolMessage) and "Erreur :" not in _texte(m)[:200] for m in messages)


def _demande(etat: EtatAssistant) -> str:
    """Dernière demande de l'utilisateur, hors remarques faites pendant la validation humaine."""
    return next(_texte(m) for m in reversed(etat["messages"]) if isinstance(m, HumanMessage)
                and not _texte(m).startswith("Remarque sur le dashboard"))


def _contexte(etat: EtatAssistant) -> str:
    r = etat.get("resume_conversation")
    return f"\n\nRésumé de la conversation précédente (mémoire) :\n{r}" if r else ""


async def construire_graphe(checkpointer=None):
    """Charge les outils MCP, crée les nœuds et compile le graphe avec un checkpointer."""
    llm = get_llm()
    llm_viz = get_llm(max_tokens=2500)
    # Session MCP PERSISTANTE : un seul processus serveur pour toute la vie du graphe
    # (sinon chaque appel d'outil relance le serveur et recharge dataset + modèle d'embeddings : ~15 s).
    # Conséquence : le graphe doit être utilisé dans la boucle asyncio où il a été construit.
    pile = AsyncExitStack()
    session = await pile.enter_async_context(CLIENT_MCP.session("analyste"))
    _SESSIONS_MCP.append(pile)
    outils = {o.name: o for o in await load_mcp_tools(session)}
    outils_doc = [outils["chercher_documentation"]]
    outils_analyse = [outils["resumer_dataset"], outils["valeurs_colonne"], outils["statistiques"]]
    df = charger_dataset()                   # utilisé seulement pour EXÉCUTER le code généré (isolé)

    # ------------------------------------------------------------ mémoire (contexte long)
    async def memoire(etat: EtatAssistant):
        messages = etat["messages"]
        if len(messages) <= N_MAX_MESSAGES:
            return {}
        humains = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
        debut_garde = humains[-(N_GARDES // 2)] if len(humains) >= N_GARDES // 2 else 0
        anciens = messages[:debut_garde]
        if not anciens:
            return {}
        texte = "\n".join(f"{'Utilisateur' if isinstance(m, HumanMessage) else 'Assistant'} : {_texte(m)[:600]}"
                          for m in _conversation(anciens, n=50))
        precedent = etat.get("resume_conversation", "")
        resume = (await llm.ainvoke(
            f"Résume en 5 lignes maximum cette conversation entre un utilisateur et un assistant d'analyse "
            f"de données. Garde les chiffres obtenus, les métiers, colonnes et filtres mentionnés.\n"
            f"{('Résumé antérieur : ' + precedent) if precedent else ''}\n\n{texte}")).content
        return {"resume_conversation": resume,
                "messages": [RemoveMessage(id=m.id) for m in anciens]}

    # ------------------------------------------------------------ routeur
    async def routeur(etat: EtatAssistant):
        historique = "\n".join(f"{'Utilisateur' if isinstance(m, HumanMessage) else 'Assistant'} : {_texte(m)[:300]}"
                               for m in _conversation(etat["messages"], n=5)[:-1])
        question = _texte(etat["messages"][-1])
        consigne = f"""Tu es le routeur d'un assistant d'analyse d'offres d'emploi tech.
Classe la DERNIÈRE demande de l'utilisateur dans UNE branche :
- documentation : définition d'un métier, tâches, compétences, logiciels, formation, salaires médians
  ou perspectives selon les fiches métier O*NET (documentation de référence) ;
- analyse : une question chiffrée sur le dataset des offres (combien, moyenne, maximum, quelle catégorie...) ;
- visualisation : graphique, courbe, distribution à montrer, comparaison visuelle ou dashboard.
Une question de suivi (« et pour ... ? ») va dans la même branche que la demande précédente.
Dernière branche utilisée : {etat.get("destination", "aucune")}.{_contexte(etat)}

Échanges récents :
{historique or "(aucun)"}

Dernière demande : « {question} »"""
        route = await asyncio.to_thread(structurer, llm, Route, consigne)
        return {"destination": route.destination, "raisonnement_route": route.raisonnement,
                "remarque": None, "revisions": 0, "figures": [], "code": "", "recommandation": {},
                "journal": [], "dashboard": None}

    # ------------------------------------------------------------ branche documentation (agent RAG)
    async def documentation(etat: EtatAssistant):
        agent = create_agent(llm, outils_doc, system_prompt=SYSTEME_DOC + _contexte(etat))
        entree = _conversation(etat["messages"], n=5)
        res = await agent.ainvoke({"messages": entree}, {"recursion_limit": LIMITE_DOC})
        nouveaux = res["messages"][len(entree):]
        # Garde-fou : on ne peut affirmer « la documentation ne contient pas X » qu'après avoir cherché
        # (constaté : réponse sans aucun appel d'outil, avec une fausse citation « source : N/A »).
        if not any(isinstance(m, ToolMessage) for m in nouveaux):
            rappel = HumanMessage("Tu as répondu sans consulter la documentation. Appelle d'abord "
                                  "`chercher_documentation`, puis réponds à partir des passages trouvés.")
            res = await agent.ainvoke({"messages": entree + [rappel]}, {"recursion_limit": LIMITE_DOC})
            nouveaux = res["messages"][len(entree) + 1:]
        return {"messages": nouveaux}

    # ------------------------------------------------------------ branche analyse (agent ReAct)
    async def analyse(etat: EtatAssistant):
        agent = create_agent(llm, outils_analyse, system_prompt=SYSTEME_ANALYSE + _contexte(etat))
        entree = _conversation(etat["messages"], n=5)
        try:
            res = await agent.ainvoke({"messages": entree}, {"recursion_limit": LIMITE_ANALYSE})
            nouveaux = res["messages"][len(entree):]
            # Garde-fou « aucun chiffre sans calcul » : le system prompt ne suffit pas. Constaté :
            # (1) chiffre inventé sans appel d'outil ; (2) outil en erreur (mauvaise colonne) puis réponse
            # « 0 » au lieu de corriger l'appel. Si AUCUN appel d'outil n'a réussi, on relance UNE fois.
            if not _calcul_reussi(nouveaux):
                rappel = HumanMessage("Aucun de tes appels d'outil n'a réussi (ou tu n'en as fait aucun). Tout "
                                      "chiffre doit venir d'un résultat d'outil sans erreur : corrige l'appel "
                                      "(noms exacts des colonnes, par ex. le type de contrat est dans "
                                      "« Job Position Type ») et appelle `statistiques`, puis réponds.")
                res = await agent.ainvoke({"messages": entree + [rappel]}, {"recursion_limit": LIMITE_ANALYSE})
                nouveaux = res["messages"][len(entree) + 1:]
                if not _calcul_reussi(nouveaux):
                    nouveaux = [AIMessage("Je ne peux pas donner de chiffre sans l'avoir calculé avec un outil, "
                                          "et le calcul n'a pas abouti. Reformulez la question, par exemple en "
                                          "précisant la colonne et le filtre.")]
            return {"messages": nouveaux}
        except Exception as e:  # noqa: BLE001  (ex. GraphRecursionError : boucle bornée atteinte)
            return {"messages": [AIMessage(f"Je n'ai pas pu terminer l'analyse ({type(e).__name__}). "
                                           "Reformulez la question plus simplement.")]}

    # ------------------------------------------------------------ branche visualisation (workflow)
    async def visualisation(etat: EtatAssistant):
        demande = _demande(etat)
        resume = await outils["resumer_dataset"].ainvoke({"max_lignes": 3})       # via MCP
        if isinstance(resume, list):                                              # contenu MCP en blocs
            resume = "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in resume)
        remarque = etat.get("remarque")
        res = await asyncio.to_thread(executer_pipeline, df, demande, llm_viz, 3, resume,
                                      remarque, etat.get("code") if remarque else None)
        maj = {"figures": [f.to_json() for f in res.figures], "code": res.code,
               "recommandation": res.recommandation.model_dump() if res.recommandation else {},
               "journal": res.journal, "dashboard": None}
        if not res.reussi:
            maj["messages"] = [AIMessage("Je n'ai pas réussi à produire les graphiques après 3 essais.\n"
                                         + "\n".join(res.journal[-4:]))]
        return maj

    def apres_visualisation(etat: EtatAssistant) -> str:
        return "valider" if etat.get("figures") else END

    # ------------------------------------------------------------ validation humaine
    async def valider(etat: EtatAssistant) -> Command[Literal["exporter", "visualisation"]]:
        titres = [pio.from_json(f).layout.title.text for f in etat["figures"]]
        reponse = interrupt({
            "question": "Valider ce dashboard ? Répondez « ok » pour l'exporter, ou écrivez une remarque.",
            "raisonnement": etat.get("recommandation", {}).get("raisonnement", ""),
            "titres": titres,
            "code": etat["code"],
            "journal": etat.get("journal", []),
            "figures": etat["figures"],
        })
        texte = str(reponse).strip()
        if texte.lower() in ("ok", "oui", "valider", "valide", "yes", "") or etat.get("revisions", 0) >= MAX_REVISIONS:
            return Command(goto="exporter")
        return Command(goto="visualisation", update={
            "remarque": texte, "revisions": etat.get("revisions", 0) + 1,
            "messages": [HumanMessage(f"Remarque sur le dashboard : {texte}")]})

    async def exporter(etat: EtatAssistant):
        DOSSIER_DASHBOARDS.mkdir(exist_ok=True)
        n = len(list(DOSSIER_DASHBOARDS.glob("dashboard_*.html"))) + 1
        demande = _demande(etat)
        figures = [pio.from_json(f) for f in etat["figures"]]
        chemin = exporter_dashboard(figures, DOSSIER_DASHBOARDS / f"dashboard_{n:03d}.html", titre=demande,
                                    sous_titre="Offres d'emploi tech aux États-Unis, 2017-2021 — généré par LLM, validé par l'utilisateur")
        return {"dashboard": chemin,
                "messages": [AIMessage(f"Dashboard validé et exporté ({len(figures)} figures) : {chemin}")]}

    # ------------------------------------------------------------ assemblage
    g = StateGraph(EtatAssistant)
    g.add_node("memoire", memoire)
    g.add_node("routeur", routeur)
    g.add_node("documentation", documentation)
    g.add_node("analyse", analyse)
    g.add_node("visualisation", visualisation)
    g.add_node("valider", valider)
    g.add_node("exporter", exporter)
    g.add_edge(START, "memoire")
    g.add_edge("memoire", "routeur")
    g.add_conditional_edges("routeur", lambda e: e["destination"],
                            {"documentation": "documentation", "analyse": "analyse", "visualisation": "visualisation"})
    g.add_edge("documentation", END)
    g.add_edge("analyse", END)
    g.add_conditional_edges("visualisation", apres_visualisation, {"valider": "valider", END: END})
    g.add_edge("exporter", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())


async def _demo():
    """Petit essai en ligne de commande : python src/graph.py "ma question" """
    graphe = await construire_graphe()
    config = {"configurable": {"thread_id": "demo"}}
    question = " ".join(sys.argv[1:]) or "Quel est le nombre d'offres par niveau de poste ?"
    r = await graphe.ainvoke({"messages": [HumanMessage(question)]}, config)
    print("Route :", r.get("destination"), "—", r.get("raisonnement_route"))
    while "__interrupt__" in r:
        info = r["__interrupt__"][0].value
        print("Validation demandée :", info["titres"])
        r = await graphe.ainvoke(Command(resume="ok"), config)
    print(_texte(r["messages"][-1]))


if __name__ == "__main__":
    asyncio.run(_demo())
