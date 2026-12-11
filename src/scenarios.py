"""Exécute les 5 scénarios de démonstration et écrit leurs traces brutes dans scenarios/.

    python src/scenarios.py            # tous
    python src/scenarios.py S2 S4      # certains

Les traces sont produites par le programme, sans retouche (messages, appels d'outils, résultats).
"""
import asyncio
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

SRC = Path(__file__).resolve().parent
RACINE = SRC.parent
sys.path.insert(0, str(SRC))
from graph import construire_graphe  # noqa: E402

DOSSIER = RACINE / "scenarios"


def _txt(c) -> str:
    return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, indent=1)


def formater(messages) -> str:
    lignes = []
    for m in messages:
        if isinstance(m, HumanMessage):
            lignes.append(f"[utilisateur] {_txt(m.content)}")
        elif isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                lignes.append(f"[appel d'outil] {tc['name']}({json.dumps(tc['args'], ensure_ascii=False)})")
        elif isinstance(m, ToolMessage):
            lignes.append(f"[résultat de {m.name}]\n{_txt(m.content)}")
        elif isinstance(m, AIMessage):
            lignes.append(f"[assistant] {_txt(m.content)}")
    return "\n\n".join(lignes)


class Session:
    def __init__(self, graphe, nom):
        self.graphe, self.config, self.vus, self.log = graphe, {"configurable": {"thread_id": nom}}, set(), []

    async def envoyer(self, entree, etiquette):
        t0 = time.time()
        r = await self.graphe.ainvoke(entree, self.config)
        nouveaux = [m for m in r["messages"] if m.id not in self.vus]
        self.vus |= {m.id for m in r["messages"]}
        bloc = [f"### {etiquette} ({time.time() - t0:.0f} s)",
                f"- **Branche choisie par le routeur :** `{r.get('destination')}`",
                f"- **Raisonnement du routeur :** {r.get('raisonnement_route')}",
                "", "```text", formater(nouveaux) or "(aucun nouveau message)", "```"]
        if r.get("journal"):
            bloc += ["", "**Journal du pipeline de visualisation :**", "```text", "\n".join(r["journal"]), "```"]
        if "__interrupt__" in r:
            info = r["__interrupt__"][0].value
            bloc += ["", "**Présenté à l'humain (interrupt) :**", f"- titres des figures : {info['titres']}",
                     "", "```python", info["code"], "```"]
        self.log.append("\n".join(bloc))
        print("\n".join(bloc)[:3000], flush=True)
        return r


async def s1(g):
    s = Session(g, "S1")
    await s.envoyer({"messages": [HumanMessage("Quelles tâches et quels logiciels O*NET associe-t-il au métier de "
                                               "Data Scientist ? Cite ta source.")]}, "Question")
    await s.envoyer({"messages": [HumanMessage("Que dit la documentation sur la convention collective "
                                               "des boulangers en France ?")]}, "Question hors corpus (réponse honnête attendue)")
    return s


async def s2(g):
    s = Session(g, "S2")
    await s.envoyer({"messages": [HumanMessage("Quel est le salaire annuel minimum moyen par niveau de poste "
                                               "(Job Position Level) ?")]}, "Question")
    await s.envoyer({"messages": [HumanMessage("Et combien d'offres de Data Scientist sont en contrat (Contract) ?")]},
                    "Question de suivi (mémoire)")
    return s


async def s3(g):
    s = Session(g, "S3")
    r = await s.envoyer({"messages": [HumanMessage("Fais un dashboard des offres par intitulé de poste, "
                                                   "par type de contrat et par mois de publication.")]}, "Demande")
    if "__interrupt__" in r:
        r = await s.envoyer(Command(resume="ok"), "Validation humaine : ok")
    if r.get("dashboard"):
        shutil.copy(r["dashboard"], DOSSIER / "S3_dashboard.html")
        s.log.append(f"Dashboard copié dans `scenarios/S3_dashboard.html` (original : `{r['dashboard']}`).")
    return s


DEMANDES_S4 = [
    # Demandes de difficulté croissante : on s'arrête dès qu'une erreur réelle a été réparée.
    "Montre les 10 compétences (colonne Job Skills, liste séparée par des virgules) les plus demandées "
    "pour les Data Scientists, puis une heatmap du nombre d'offres par niveau de poste et par année.",
    "Fais un graphique du salaire minimum médian par compétence (Job Skills) pour les 8 compétences les plus "
    "fréquentes, et un nuage de points de l'expérience demandée contre le nombre de candidats, coloré par "
    "taille d'entreprise, avec une droite de tendance.",
    "Trace la colonne Télétravail en fonction du mois de publication.",
]


async def s4(g):
    s = Session(g, "S4")
    for i, demande in enumerate(DEMANDES_S4, start=1):
        s.config = {"configurable": {"thread_id": f"S4-{i}"}}
        r = await s.envoyer({"messages": [HumanMessage(demande)]}, f"Tentative {i} — demande")
        journal = r.get("journal", [])
        repare = any("échec" in l for l in journal) and any("succès" in l for l in journal)
        if "__interrupt__" in r:
            await s.envoyer(Command(resume="ok"), f"Tentative {i} — validation humaine : ok")
        if repare:
            s.log.append(f"**Réparation réussie à la tentative {i}** : erreur d'exécution corrigée par la boucle.")
            break
        s.log.append(f"Tentative {i} : pas de réparation observée (succès direct ou abandon après 3 essais).")
    return s


async def s5(g):
    s = Session(g, "S5")
    r = await s.envoyer({"messages": [HumanMessage("Montre le nombre d'offres par niveau de poste "
                                                   "(Job Position Level) dans un diagramme en barres.")]}, "Demande")
    if "__interrupt__" in r:
        r = await s.envoyer(Command(resume="Mets les barres dans l'ordre décroissant, colore-les par type de "
                                           "contrat et ajoute un titre plus explicite."), "Refus avec remarque")
    if "__interrupt__" in r:
        await s.envoyer(Command(resume="ok"), "Validation de la version corrigée")
    return s


async def s6(g):
    """Mémoire longue : au-delà de 10 messages, les anciens échanges sont résumés (nœud `memoire`).

    Les 6 premiers échanges sont de vraies questions posées à l'assistant ; la dernière question ne se
    comprend qu'avec la mémoire (« le premier métier dont on a parlé »).
    """
    s = Session(g, "S6")
    questions = ["Combien d'offres de Data Engineer y a-t-il ?",
                 "Sur tout le dataset, combien d'offres sont en contrat (Contract) ?",
                 "Quel intitulé de poste a le plus d'offres ?",
                 "Combien d'offres de niveau Entry level ?",
                 "Quelle taille d'entreprise publie le plus d'offres ?",
                 "Combien d'offres de Data Analyst ?"]
    for i, q in enumerate(questions, start=1):
        await s.envoyer({"messages": [HumanMessage(q)]}, f"Échange {i}")
    r = await s.envoyer({"messages": [HumanMessage("Reprends ma toute première question de cette conversation : "
                                                   "quel métier concernait-elle, "
                                                   "et quel est le salaire minimum moyen de ce métier ?")]}, "Question qui dépend de la mémoire")
    etat = await g.aget_state(s.config)
    s.log.append("**Résumé de la conversation conservé dans l'état (`resume_conversation`) :**\n\n> "
                 + (etat.values.get("resume_conversation") or "(aucun résumé)").replace("\n", "\n> ")
                 + f"\n\nMessages encore présents dans l'état : {len(etat.values['messages'])}.")
    return s


SCENARIOS = {"S1": (s1, "Question sur la documentation"), "S2": (s2, "Question chiffrée sur le dataset"),
             "S3": (s3, "Dashboard jusqu'à l'export"), "S4": (s4, "Boucle de réparation"),
             "S5": (s5, "Refus puis correction par l'humain"),
             "S6": (s6, "Mémoire longue (résumé de l'historique)")}


async def main(noms):
    DOSSIER.mkdir(exist_ok=True)
    g = await construire_graphe()
    for nom in noms:
        fn, titre = SCENARIOS[nom]
        print(f"\n===== {nom} — {titre}", flush=True)
        s = await fn(g)
        entete = f"# {nom} — {titre}\n\nTrace brute produite par `python src/scenarios.py {nom}` le " \
                 f"{datetime.now():%Y-%m-%d %H:%M}.\n\n"
        (DOSSIER / f"{nom}_trace.md").write_text(entete + "\n\n".join(s.log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or list(SCENARIOS)))
