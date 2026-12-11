"""Interface Streamlit. Lancer depuis la racine du projet : streamlit run src/app.py

Voir docs/03_architecture.md, section 9.
"""
import asyncio
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import plotly.io as pio
import streamlit as st
import streamlit.components.v1 as components
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

sys.path.insert(0, str(Path(__file__).resolve().parent))
from graph import construire_graphe  # noqa: E402

st.set_page_config(page_title="Analyste de données augmenté", page_icon="📊", layout="wide")


@st.cache_resource
def boucle_asyncio():
    """Une boucle asyncio unique, dans un thread, pour toute la vie de l'application.

    La session MCP reste ouverte (un seul processus serveur) : elle est liée à la boucle où elle a été
    créée, d'où cette boucle persistante au lieu d'un asyncio.run() par message.
    """
    boucle = asyncio.new_event_loop()
    threading.Thread(target=boucle.run_forever, daemon=True, name="boucle-graphe").start()
    return boucle


def lancer(coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, boucle_asyncio()).result()


@st.cache_resource(show_spinner="Démarrage : serveur MCP, dataset et index documentaire…")
def obtenir_graphe():
    """Graphe construit une seule fois : son checkpointer garde la mémoire de toutes les conversations."""
    return lancer(construire_graphe())


def executer(entree):
    """Appelle le graphe (asynchrone à cause des outils MCP) dans la conversation courante."""
    config = {"configurable": {"thread_id": st.session_state.thread_id}}
    return lancer(obtenir_graphe().ainvoke(entree, config))


def trace(messages) -> list[str]:
    """Appels d'outils et résultats, pour l'onglet « Trace »."""
    lignes = []
    for m in messages:
        if isinstance(m, AIMessage) and m.tool_calls:
            for tc in m.tool_calls:
                lignes.append(f"🔧 **{tc['name']}**(`{json.dumps(tc['args'], ensure_ascii=False)}`)")
        elif isinstance(m, ToolMessage):
            contenu = m.content if isinstance(m.content, str) else json.dumps(m.content, ensure_ascii=False)
            lignes.append(f"↳ résultat ({len(contenu)} caractères) :\n```\n{contenu[:1500]}\n```")
    return lignes


def traiter(resultat, duree: float):
    """Range la réponse du graphe dans l'historique affiché, ou prépare la validation humaine."""
    # nouveaux messages = ceux pas encore vus (les anciens peuvent avoir été résumés puis retirés)
    nouveaux = [m for m in resultat["messages"] if m.id not in st.session_state.vus]
    st.session_state.vus |= {m.id for m in resultat["messages"]}
    entree = {"role": "assistant", "route": resultat.get("destination"),
              "raisonnement": resultat.get("raisonnement_route"), "trace": trace(nouveaux),
              "duree": duree, "dashboard": None, "contenu": ""}
    if "__interrupt__" in resultat:
        st.session_state.en_attente = resultat["__interrupt__"][0].value
        entree["contenu"] = "Les graphiques sont prêts : validez-les ou faites une remarque ci-dessous."
    else:
        st.session_state.en_attente = None
        finale = next((m for m in reversed(nouveaux) if isinstance(m, AIMessage) and not m.tool_calls), None)
        entree["contenu"] = finale.content if finale else "(pas de réponse)"
        entree["dashboard"] = resultat.get("dashboard") if resultat.get("destination") == "visualisation" else None
    st.session_state.historique.append(entree)


def afficher(entree):
    with st.chat_message(entree["role"]):
        st.markdown(entree["contenu"])
        if entree["role"] != "assistant":
            return
        if entree.get("route"):
            st.caption(f"Branche : **{entree['route']}** · {entree.get('duree', 0):.0f} s")
        if entree.get("raisonnement") or entree.get("trace"):
            with st.expander("Raisonnement du routeur et trace des outils"):
                if entree.get("raisonnement"):
                    st.markdown(f"**Routeur :** {entree['raisonnement']}")
                for ligne in entree.get("trace", []):
                    st.markdown(ligne)
        if entree.get("dashboard") and Path(entree["dashboard"]).exists():
            html = Path(entree["dashboard"]).read_text(encoding="utf-8")
            components.html(html, height=1000, scrolling=True)
            st.download_button("Télécharger le dashboard (HTML)", html, file_name=Path(entree["dashboard"]).name,
                               mime="text/html", key=f"dl_{entree['dashboard']}_{id(entree)}")


# ------------------------------------------------------------------ état de la session
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())     # une conversation par session (onglet)
    st.session_state.historique = []
    st.session_state.en_attente = None
    st.session_state.vus = set()

with st.sidebar:
    st.header("Analyste augmenté")
    st.markdown("Offres d'emploi tech aux États-Unis (2017-2021, 25 114 offres) "
                "et fiches métier O*NET.")
    st.markdown("**Exemples**\n- Quelles tâches O*NET associe-t-il aux Data Scientists ?\n"
                "- Quel est le salaire annuel minimum moyen par niveau de poste ?\n"
                "- Fais un dashboard des offres par intitulé, type de contrat et mois.")
    st.caption(f"thread_id : `{st.session_state.thread_id[:8]}…`")
    if st.button("Nouvelle conversation"):
        for cle in ("thread_id", "historique", "en_attente", "vus"):
            st.session_state.pop(cle, None)
        st.rerun()

st.title("📊 Analyste de données augmenté")

for entree in st.session_state.historique:
    afficher(entree)

# ------------------------------------------------------------------ validation humaine (interrupt)
attente = st.session_state.en_attente
if attente:
    with st.container(border=True):
        st.subheader("Validation humaine")
        st.markdown(f"**Raisonnement de la recommandation :** {attente.get('raisonnement', '')}")
        for fig_json in attente["figures"]:
            st.plotly_chart(pio.from_json(fig_json), use_container_width=True)
        with st.expander("Code généré et journal des essais"):
            st.code(attente["code"], language="python")
            st.markdown("\n".join(f"- {l[:400]}" for l in attente.get("journal", [])))
        col1, col2 = st.columns([1, 3])
        valider = col1.button("✅ Valider et exporter", type="primary")
        with col2.form("remarque", clear_on_submit=True):
            remarque = st.text_input("Remarque (le dashboard sera régénéré)",
                                     placeholder="Ex. : mets les barres dans l'ordre décroissant")
            envoyer = st.form_submit_button("Envoyer la remarque")
    if valider or (envoyer and remarque.strip()):
        reponse = "ok" if valider else remarque.strip()
        st.session_state.historique.append({"role": "user", "contenu": "✅ Validé" if valider else f"Remarque : {reponse}"})
        with st.spinner("Export du dashboard…" if valider else "Régénération selon la remarque…"):
            t0 = time.time()
            traiter(executer(Command(resume=reponse)), time.time() - t0)
        st.rerun()

# ------------------------------------------------------------------ saisie
question = st.chat_input("Posez une question sur les offres d'emploi ou les métiers…", disabled=bool(attente))
if question:
    st.session_state.historique.append({"role": "user", "contenu": question})
    afficher(st.session_state.historique[-1])
    with st.spinner("L'assistant réfléchit (modèle local : cela peut prendre une à deux minutes)…"):
        t0 = time.time()
        try:
            traiter(executer({"messages": [HumanMessage(question)]}), time.time() - t0)
        except Exception as e:  # noqa: BLE001
            st.session_state.historique.append({"role": "assistant", "contenu": f"Erreur : {type(e).__name__} : {e}"})
    st.rerun()
