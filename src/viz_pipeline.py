"""Pipeline de visualisation — évalué pour la note Agentic DataViz.

C'est un WORKFLOW (étapes fixes, dans un ordre fixe) et non un agent : le LLM ne choisit pas
la suite des opérations, il remplit deux étapes (recommandation, code). Il s'appelle SEUL, hors du graphe :

    from viz_pipeline import pipeline, exporter_dashboard
    figures, journal = pipeline(df, "Compare les salaires par niveau de poste")
    exporter_dashboard(figures, "dashboard.html")

Voir docs/03_architecture.md, section 7.
"""
import ast
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pydantic import BaseModel, Field, model_validator

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))
from donnees import resumer as _resumer  # noqa: E402
from sortie import structurer  # noqa: E402

MAX_GRAPHIQUES = 4


class Graphique(BaseModel):
    type: str = Field(description="bar, line, scatter, histogram, box, pie…")
    x: str = Field(description="nom EXACT d'une colonne du dataset")
    y: str | None = Field(default=None, description="nom EXACT d'une colonne, ou null")
    couleur: str | None = Field(default=None, description="nom EXACT d'une colonne catégorielle, ou null")
    titre: str
    justification: str

    @model_validator(mode="before")
    @classmethod
    def _synonymes(cls, v):
        """Les modèles locaux répondent souvent avec des clés anglaises (title, color, names...) :
        on les ramène au schéma au lieu de rejeter une recommandation par ailleurs correcte."""
        if not isinstance(v, dict):
            return v
        v = dict(v)
        for src, dst in (("title", "titre"), ("color", "couleur"), ("colour", "couleur"), ("reason", "justification"),
                         ("justify", "justification"), ("rationale", "justification"), ("names", "x"),
                         ("labels", "x"), ("values", "y"), ("chart_type", "type"), ("kind", "type")):
            if src in v and dst not in v:
                v[dst] = v.pop(src)
        if "x" not in v and isinstance(v.get("path"), list) and v["path"]:
            v["x"] = v["path"][0]
        if isinstance(v.get("x"), list):
            v["x"] = v["x"][0] if v["x"] else ""
        v.setdefault("justification", "")
        if "titre" not in v:
            v["titre"] = f"{v.get('type', 'graphique')} de {v.get('x', '')}".strip()
        return v


class Recommandation(BaseModel):
    raisonnement: str = Field(description="Raisonnement pas à pas AVANT de choisir les graphiques : ce que "
                                          "demande l'utilisateur, quelles colonnes y répondent, quels pièges "
                                          "(valeurs manquantes, unités, catégories trop nombreuses)")
    graphiques: list[Graphique] = Field(description=f"1 à {MAX_GRAPHIQUES} graphiques")


# ---------------------------------------------------------------- 1. résumé

def resumer(df: pd.DataFrame, max_lignes: int = 10) -> str:
    """Résumé du dataset qui tient dans la fenêtre de contexte (jamais les données brutes complètes)."""
    return _resumer(df, max_lignes)


# ---------------------------------------------------------------- 2. recommandation (JSON + chain-of-thought)

def recommander(llm, resume: str, demande: str, remarque: str | None = None) -> Recommandation:
    """Recommandation en sortie structurée, validée par Pydantic (voir src/sortie.py, fonction structurer).

    Le champ `raisonnement` est placé AVANT `graphiques` : le modèle écrit son raisonnement
    (chain-of-thought) avant de s'engager sur un choix, ce qui améliore la pertinence des graphiques.
    """
    consigne = f"""Tu es un expert en visualisation de données. Voici le résumé d'un dataset :

{resume}

Demande de l'utilisateur : « {demande} »
{f"Remarque de l'utilisateur sur la version précédente, à respecter : « {remarque} »" if remarque else ""}

Recommande de 1 à {MAX_GRAPHIQUES} graphiques Plotly qui répondent à la demande
(si la demande parle de « dashboard », propose 3 ou 4 graphiques complémentaires).
Règles :
- écris d'abord le champ `raisonnement` (3 à 5 phrases), puis la liste `graphiques` ;
- x, y et couleur sont des noms EXACTS de colonnes du résumé, ou null ;
- y est une colonne NUMÉRIQUE, ou null pour « nombre d'offres » (comptage) : jamais une colonne texte ;
- pour une colonne catégorielle avec beaucoup de valeurs, prévois de ne garder que les 10 à 15 plus fréquentes ;
- tiens compte des valeurs manquantes (ex. un salaire renseigné pour peu d'offres) ;
- types permis : bar, line, scatter, histogram, box, pie.

Forme EXACTE attendue (clés en français, exactement celles-ci) :
{{"raisonnement": "La demande porte sur ... ; les colonnes utiles sont ... ; attention à ...",
  "graphiques": [
    {{"type": "bar", "x": "Job Title", "y": null, "couleur": null,
      "titre": "Nombre d'offres par intitulé de poste (15 plus fréquents)",
      "justification": "Un diagramme en barres compare des effectifs entre catégories."}}
  ]}}"""
    reco = structurer(llm, Recommandation, consigne)
    reco.graphiques = reco.graphiques[:MAX_GRAPHIQUES]
    return reco


# ---------------------------------------------------------------- 3. génération et extraction du code

CONSIGNES_CODE = """Contraintes du code :
- le DataFrame est déjà chargé dans la variable `df` (ne le relis pas depuis un fichier) ;
  `pd` (pandas), `px` (plotly.express) et `go` (plotly.graph_objects) sont déjà importés : n'écris AUCUN import ;
- la colonne « Job Posting Date » est déjà de type datetime ; « Posting Month » (texte AAAA-MM) et
  « Posting Year » (entier) existent déjà ;
- utilise les noms de colonnes EXACTS du résumé, entre crochets : df["Minimum Pay"] ;
- AGRÈGE avant de tracer un bar/line/pie : ne trace jamais les 25 000 lignes brutes, et ne mets jamais
  une colonne texte en y. Pour compter des offres :
    c = df.groupby("Job Position Type").size().reset_index(name="Nombre d'offres")
    fig = px.bar(c.sort_values("Nombre d'offres", ascending=False), x="Job Position Type", y="Nombre d'offres",
                 title="...", labels={"Job Position Type": "Type de contrat"})
  pour une évolution dans le temps : df.groupby("Posting Month").size().reset_index(name="Nombre d'offres") ;
  pour une catégorie à beaucoup de valeurs : garde les 10 à 15 plus fréquentes (value_counts().head(15)) ;
- histogram et box peuvent utiliser les lignes brutes (colonne numérique) ; « Minimum Pay » et
  « Maximum Pay » sont des salaires annuels (unité « $/an »), vides pour 93 % des offres : utilise dropna() ;
- interdits : open(), os, sys, subprocess, eval, exec, fig.show(), fig.write_html() ;
- crée UNE figure par graphique recommandé, avec un titre, des axes nommés EN FRANÇAIS via `labels={...}`
  et les unités ($/an, nombre d'offres...) ;
- à la fin, la variable `figures` doit être la LISTE des figures Plotly, dans l'ordre de la recommandation.
Réponds avec un seul bloc ```python ... ```."""


def generer_code(llm, resume: str, reco: Recommandation, erreur: str | None = None,
                 code_precedent: str | None = None, remarque: str | None = None) -> str:
    """Demande au LLM le code Plotly ; en cas de réparation, lui renvoie le code précédent et l'erreur.

    Le prompt contient le résumé et la recommandation, JAMAIS les données brutes.
    """
    reco_json = json.dumps(reco.model_dump(), ensure_ascii=False, indent=1)
    if erreur and code_precedent:
        prompt = f"""Le code Python ci-dessous a échoué.

```python
{code_precedent}
```

Erreur obtenue : {erreur}

Résumé du dataset (noms de colonnes exacts) :
{resume}

Corrige le code pour qu'il produise les graphiques de cette recommandation :
{reco_json}

{CONSIGNES_CODE}"""
    else:
        prompt = f"""Écris du code Python Plotly qui produit les graphiques recommandés.

Résumé du dataset :
{resume}

Recommandation (JSON) :
{reco_json}
{f"Remarque de l'utilisateur à respecter : « {remarque} »" if remarque else ""}
{f"Version précédente du code, à modifier selon la remarque :{chr(10)}```python{chr(10)}{code_precedent}{chr(10)}```" if code_precedent and remarque else ""}

{CONSIGNES_CODE}"""
    return llm.invoke(prompt).content


def extraire_code(texte: str) -> str:
    """Extrait le bloc ```python ... ``` de la réponse du LLM (le plus long s'il y en a plusieurs)."""
    blocs = re.findall(r"```(?:python|py)?\s*\n(.*?)```", texte, re.S)
    if blocs:
        return max(blocs, key=len).strip()
    debut = re.search(r"```(?:python|py)?\s*\n(.*)", texte, re.S)          # bloc non refermé (réponse tronquée)
    return (debut.group(1) if debut else texte).strip()


# ---------------------------------------------------------------- 4. exécution isolée

INTERDITS = ("import os", "import sys", "subprocess", "open(", "__import__", "eval(", "exec(", "socket",
             "compile(", "globals(", "locals(", "getattr(", "setattr(", "write_html", "write_image",
             "to_csv", "to_pickle", "read_csv", "read_parquet", "shutil", "pathlib", "requests", "urllib")
AUTORISES = ("import pandas", "import plotly", "from plotly", "import numpy")   # retirés : déjà fournis
import builtins as _b  # noqa: E402

BUILTINS_SURS = {n: getattr(_b, n)
                 for n in ("len", "range", "min", "max", "sum", "sorted", "round", "list", "dict", "str", "int",
                       "float", "bool", "tuple", "set", "enumerate", "zip", "abs", "any", "all", "isinstance",
                       "reversed", "map", "filter", "print", "ValueError", "KeyError", "Exception")}


def _verifier_code(code: str) -> str | None:
    """Renvoie un motif de refus, ou None si le code passe les contrôles."""
    for motif in INTERDITS:
        if motif in code:
            return f"Code refusé : instruction interdite « {motif} »."
    try:
        arbre = ast.parse(code)
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    for noeud in ast.walk(arbre):
        if isinstance(noeud, (ast.Import, ast.ImportFrom)):
            return "Code refusé : import non autorisé (pd, px et go sont déjà fournis)."
        if isinstance(noeud, ast.Attribute) and noeud.attr.startswith("__"):
            return f"Code refusé : accès à l'attribut interne « {noeud.attr} »."
        if isinstance(noeud, ast.Name) and noeud.id.startswith("__"):
            return f"Code refusé : nom interne « {noeud.id} »."
    return None


def executer_isole(code: str, df: pd.DataFrame):
    """Exécute le code dans un espace de noms restreint ; renvoie (figures, erreur).

    - imports pandas/plotly/numpy retirés (les modules sont fournis), tout autre import refusé ;
    - motifs dangereux refusés avant exécution (os, open, subprocess, eval, dunder...) ;
    - builtins réduits : pas d'open, d'__import__, d'eval ;
    - le code travaille sur une COPIE de df.
    Isolation pédagogique, pas une protection contre un attaquant déterminé.
    """
    code = "\n".join(l for l in code.splitlines() if not l.strip().startswith(AUTORISES))
    refus = _verifier_code(code)
    if refus:
        return None, refus
    import numpy as np
    espace = {"df": df.copy(), "pd": pd, "px": px, "go": go, "np": np}
    try:
        exec(compile(code, "<code_genere>", "exec"), {"__builtins__": BUILTINS_SURS, **espace}, espace)
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"
    figures = espace.get("figures")
    if figures is None and "fig" in espace:
        figures = [espace["fig"]]
    if isinstance(figures, go.Figure):
        figures = [figures]
    if not figures or not all(isinstance(f, go.Figure) for f in figures):
        return None, "ValueError: la variable `figures` doit être une liste non vide de figures Plotly."
    probleme = verifier_figures(figures)
    if probleme:
        return None, probleme
    return figures, None


MAX_POINTS = 1000    # au-delà, un bar/line/pie n'a pas été agrégé


def verifier_figures(figures: list) -> str | None:
    """Contrôle qualité après exécution : un code qui tourne peut produire un graphique faux ou illisible.

    Le problème trouvé est traité comme une erreur d'exécution : il repart dans la boucle de réparation.
    """
    import numpy as np
    for i, fig in enumerate(figures, start=1):
        if not fig.data:
            return f"QualityError: la figure {i} est vide (aucune trace)."
        for trace in fig.data:
            if trace.type not in ("bar", "scatter", "pie", "scattergl"):
                continue
            valeurs = trace.values if trace.type == "pie" else trace.y
            if valeurs is None:
                continue
            valeurs = np.asarray(valeurs, dtype=object)
            mode = getattr(trace, "mode", None) or ""
            est_nuage = trace.type in ("scatter", "scattergl") and mode == "markers"
            if len(valeurs) > MAX_POINTS and not est_nuage:
                return (f"QualityError: la figure {i} ({trace.type}) trace {len(valeurs)} points bruts : "
                        "agrège d'abord avec groupby(...).size() ou value_counts().")
            if len(valeurs) and isinstance(valeurs[0], str) and trace.orientation != "h":
                return (f"QualityError: la figure {i} ({trace.type}) a du texte en y (ex. « {valeurs[0]} ») : "
                        "y doit être numérique (ex. un nombre d'offres obtenu par groupby(...).size()).")
        titre = fig.layout.title.text
        if not titre:
            return f"QualityError: la figure {i} n'a pas de titre."
    return None


# ---------------------------------------------------------------- 5. pipeline complet + réparation

@dataclass
class ResultatPipeline:
    figures: list = field(default_factory=list)
    journal: list[str] = field(default_factory=list)
    code: str = ""
    recommandation: Recommandation | None = None
    reussi: bool = False


def executer_pipeline(df: pd.DataFrame, demande: str, llm=None, max_essais: int = 3, resume: str | None = None,
                      remarque: str | None = None, code_precedent: str | None = None,
                      reco: Recommandation | None = None) -> ResultatPipeline:
    """Version détaillée du pipeline (utilisée par le graphe) : renvoie aussi le code et la recommandation."""
    if llm is None:
        from llm import get_llm
        llm = get_llm(max_tokens=2500)
    max_essais = max(1, min(int(max_essais), 3))                        # boucle bornée
    res = ResultatPipeline()
    t0 = time.time()
    resume = resume or resumer(df, max_lignes=3)
    res.journal.append(f"Résumé du dataset : {len(resume)} caractères (au lieu de {len(df)} lignes).")
    res.recommandation = reco if (reco and not remarque) else recommander(llm, resume, demande, remarque)
    res.journal.append("Recommandation : " + json.dumps(res.recommandation.model_dump(), ensure_ascii=False))
    erreur, code = None, None
    for essai in range(1, max_essais + 1):
        if essai == 1:
            reponse = generer_code(llm, resume, res.recommandation, remarque=remarque, code_precedent=code_precedent)
        else:
            reponse = generer_code(llm, resume, res.recommandation, erreur=erreur, code_precedent=code)
        code = extraire_code(reponse)
        figures, erreur = executer_isole(code, df)
        res.code = code
        if erreur is None:
            res.figures, res.reussi = figures, True
            res.journal.append(f"Essai {essai}/{max_essais} : succès, {len(figures)} figure(s) "
                               f"({time.time() - t0:.0f} s au total).")
            break
        res.journal.append(f"Essai {essai}/{max_essais} : échec -> {erreur}")
        if erreur.startswith("Code refusé"):
            res.journal.append("Code dangereux refusé : il est renvoyé au LLM pour correction.")
    else:
        res.journal.append(f"Abandon après {max_essais} essais : aucune figure produite.")
    return res


def pipeline(df: pd.DataFrame, demande: str, llm=None, max_essais: int = 3):
    """Résumé → recommandation → code → exécution isolée → réparation (max_essais). Renvoie (figures, journal)."""
    res = executer_pipeline(df, demande, llm=llm, max_essais=max_essais)
    return res.figures, res.journal


# ---------------------------------------------------------------- 6. dashboard

def exporter_dashboard(figures: list, chemin: str = "dashboard.html", titre: str = "Dashboard",
                       sous_titre: str = "") -> str:
    """Écrit toutes les figures dans un seul fichier HTML (plotly.js inclus une fois) ; renvoie le chemin."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    blocs = []
    for i, fig in enumerate(figures):
        fig.update_layout(template="plotly_white", margin=dict(l=60, r=30, t=70, b=60), height=450)
        blocs.append('<div class="carte">' + fig.to_html(full_html=False, include_plotlyjs=(i == 0)) + "</div>")
    html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre}</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 0; background: #f4f5f7; color: #1d2433; }}
 header {{ padding: 20px 28px; background: #1d2433; color: #fff; }}
 header h1 {{ margin: 0; font-size: 22px; }} header p {{ margin: 6px 0 0; opacity: .8; font-size: 14px; }}
 main {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 16px; padding: 16px; }}
 .carte {{ background: #fff; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,.1); padding: 8px; min-width: 0; }}
 @media (max-width: 600px) {{ main {{ grid-template-columns: 1fr; }} }}
</style></head>
<body><header><h1>{titre}</h1><p>{sous_titre}</p></header>
<main>{''.join(blocs)}</main></body></html>"""
    chemin.write_text(html, encoding="utf-8")
    return str(chemin)


if __name__ == "__main__":
    from donnees import charger_dataset
    demande = " ".join(sys.argv[1:]) or "Fais un dashboard des offres par intitulé de poste, type de contrat et mois"
    r = executer_pipeline(charger_dataset(), demande)
    print("\n".join(r.journal))
    print("\n--- code final ---\n" + r.code)
    if r.figures:
        print("Dashboard :", exporter_dashboard(r.figures, SRC.parent / "dashboard.html", titre=demande))
