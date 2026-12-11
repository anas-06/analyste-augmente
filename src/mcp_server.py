"""Serveur MCP du projet : il expose TOUS les outils de l'assistant.

Lancé par le client en stdio :
    python src/mcp_server.py
Ne jamais utiliser print() ici : stdout est le canal du protocole MCP.
Voir docs/03_architecture.md, section 4.

Règles suivies par chaque outil :
- la docstring est le « prompt » de l'outil : elle dit ce qu'il renvoie, quand l'utiliser et les valeurs permises ;
- les arguments sont bornés (max_lignes, k, n, liste fermée d'opérations) ;
- une erreur est RENVOYÉE comme un message lisible (« Erreur : ... ») au lieu d'une exception :
  l'agent peut la lire et corriger son appel au lieu de faire planter le graphe.
"""
import logging
import os
import re
import sys
from pathlib import Path

import pandas as pd
from mcp.server.fastmcp import FastMCP

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")      # pas de barres de progression
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_OFFLINE", "1")                     # modèle déjà téléchargé par src/rag.py
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")           # ChromaDB
from donnees import charger_dataset, resumer  # noqa: E402

logging.basicConfig(filename=SRC.parent / "mcp_server.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
log = logging.getLogger("mcp_server")

mcp = FastMCP("analyste")
DF = charger_dataset()                     # chargé une seule fois au démarrage

# Le modèle d'embeddings et l'index sont chargés AU DÉMARRAGE, dans le thread principal :
# sous Windows, charger les DLL de scipy/torch pour la première fois dans le thread de travail
# où MCP exécute les outils provoque un interblocage (constaté : la recherche ne revenait jamais).
try:
    from rag import _get_collection, chercher
    _get_collection().query(query_texts=["warm-up"], n_results=1)
    log.info("index RAG chargé")
except Exception as _e:  # noqa: BLE001  (index absent : l'outil renverra un message d'erreur lisible)
    log.warning("index RAG indisponible : %s", _e)

    def chercher(*_a, **_k):
        raise RuntimeError("index RAG absent")
OPERATIONS = ("count", "mean", "median", "min", "max", "sum", "std", "nunique", "top")
OPERATEURS = ("==", "!=", ">=", "<=", ">", "<", "contient")


def _colonne(nom: str) -> str:
    """Retrouve une colonne sans tenir compte de la casse ni des espaces ; lève ValueError sinon."""
    if nom in DF.columns:
        return nom
    cle = re.sub(r"[\s_]+", "", nom).lower()
    for c in DF.columns:
        if re.sub(r"[\s_]+", "", c).lower() == cle:
            return c
    raise ValueError(f"colonne inconnue « {nom} ». Colonnes disponibles : {', '.join(DF.columns)}")


def _appliquer_filtres(df: pd.DataFrame, filtres: str | None) -> pd.DataFrame:
    """Filtres séparés par « ; », chacun de la forme « colonne opérateur valeur »."""
    if not filtres or not filtres.strip():
        return df
    for cond in filtres.split(";"):
        cond = cond.strip()
        if not cond:
            continue
        m = re.match(r"^(.+?)\s*(==|!=|>=|<=|>|<|\bcontient\b)\s*(.+)$", cond)
        if not m:
            raise ValueError(f"filtre illisible « {cond} ». Forme attendue : colonne opérateur valeur, "
                             f"opérateurs : {', '.join(OPERATEURS)}")
        col, op, val = _colonne(m.group(1).strip().strip("`\"'")), m.group(2), m.group(3).strip().strip("\"'")
        s = df[col]
        if op == "contient":
            df = df[s.astype(str).str.contains(val, case=False, na=False, regex=False)]
            continue
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
            v = pd.to_datetime(val) if pd.api.types.is_datetime64_any_dtype(s) else float(val)
        else:
            s, v = s.astype(str).str.lower(), val.lower()
        df = df[{"==": s == v, "!=": s != v, ">=": s >= v, "<=": s <= v, ">": s > v, "<": s < v}[op]]
    return df


@mcp.tool()
def resumer_dataset(max_lignes: int = 5) -> str:
    """Résumé du dataset des offres d'emploi tech aux États-Unis (2017-2021, 25 114 offres).

    Renvoie : le nom exact de chaque colonne, son type (numérique, catégorielle, date, texte),
    le pourcentage de valeurs renseignées, les statistiques (min, médiane, moyenne, max) ou les valeurs
    les plus fréquentes, puis un échantillon aléatoire de `max_lignes` lignes (entre 1 et 20).
    À appeler EN PREMIER pour connaître les noms exacts des colonnes avant d'appeler `statistiques`.
    Ne renvoie pas les données complètes : utiliser `statistiques` pour tout calcul.
    """
    try:
        log.info("resumer_dataset(max_lignes=%s)", max_lignes)
        return resumer(DF, max_lignes)
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {e}"


@mcp.tool()
def valeurs_colonne(colonne: str, n: int = 15) -> str:
    """Liste les `n` valeurs les plus fréquentes d'une colonne (entre 1 et 50) avec leur nombre d'offres.

    À utiliser pour connaître l'orthographe exacte d'une catégorie avant de filtrer
    (ex. colonne « Job Position Level » -> « Mid-Senior level », « Entry level »...).
    """
    try:
        log.info("valeurs_colonne(%r, n=%s)", colonne, n)
        col, n = _colonne(colonne), max(1, min(int(n), 50))
        vc = DF[col].value_counts(dropna=True)
        return (f"`{col}` : {DF[col].nunique()} valeurs distinctes, {DF[col].isna().sum()} manquantes.\n"
                + vc.head(n).to_string())
    except Exception as e:  # noqa: BLE001
        return f"Erreur : {e}"


@mcp.tool()
def statistiques(colonne: str, operation: str = "mean", groupe_par: str | None = None,
                 filtres: str | None = None, n: int = 15) -> str:
    """Calcule une statistique exacte sur le dataset des offres d'emploi. Tout chiffre donné à l'utilisateur
    doit venir de cet outil.

    Arguments :
    - colonne : nom exact d'une colonne (voir `resumer_dataset`), ex. « Minimum Pay », « Years of Experience ».
    - operation : une valeur parmi count, mean, median, min, max, sum, std, nunique, top.
      « count » compte les lignes (valeurs non vides de la colonne) ; « top » donne les valeurs les plus
      fréquentes ; mean/median/min/max/sum/std exigent une colonne numérique.
    - groupe_par : (facultatif) colonne catégorielle pour calculer la statistique par groupe,
      ex. « Job Position Level » ; le résultat est trié par valeur décroissante.
    - filtres : (facultatif) conditions séparées par « ; », de la forme « colonne opérateur valeur »,
      opérateurs ==, !=, >, <, >=, <=, contient. Ex. « Job Position Type == Contract ; Job Title == Data Scientist ».
      Le type de contrat est dans la colonne « Job Position Type » (Full-time, Contract, Internship...).
      « Minimum Pay » et « Maximum Pay » sont des salaires ANNUELS en dollars pour toutes les offres
      (y compris Pay Rate == hr : le montant est déjà annualisé) ; ils ne sont renseignés que pour ~7 % des offres.
    - n : nombre maximal de groupes affichés (entre 1 et 50).
    Renvoie un texte court : le nombre de lignes utilisées puis le résultat ; ou « Erreur : ... ».
    """
    try:
        log.info("statistiques(%r, %r, groupe_par=%r, filtres=%r, n=%s)", colonne, operation, groupe_par, filtres, n)
        operation = operation.strip().lower()
        if operation not in OPERATIONS:
            return f"Erreur : opération « {operation} » non permise. Opérations : {', '.join(OPERATIONS)}."
        col, n = _colonne(colonne), max(1, min(int(n), 50))
        df = _appliquer_filtres(DF, filtres)
        entete = f"Lignes après filtres : {len(df)} sur {len(DF)}" + (f" (filtres : {filtres})" if filtres else "")
        if df.empty:
            return entete + "\nAucune ligne ne correspond aux filtres."
        if operation in ("mean", "median", "min", "max", "sum", "std") and not pd.api.types.is_numeric_dtype(df[col]):
            return f"Erreur : « {col} » n'est pas numérique ; utiliser count, nunique ou top."
        valides = df[col].notna().sum()
        entete += f" ; valeurs renseignées de `{col}` : {valides}"
        if col in ("Minimum Pay", "Maximum Pay"):
            entete += (f"\nNote : salaires annuels en dollars, renseignés pour {valides} offres seulement "
                       f"(sur {len(df)}).")
        if operation == "top":
            if groupe_par:
                g = _colonne(groupe_par)
                res = df.groupby(g)[col].agg(lambda s: s.mode().iat[0] if not s.mode().empty else None)
                return f"{entete}\nValeur la plus fréquente de `{col}` par `{g}` :\n{res.head(n).to_string()}"
            return f"{entete}\nValeurs les plus fréquentes de `{col}` :\n{df[col].value_counts().head(n).to_string()}"
        if groupe_par:
            g = _colonne(groupe_par)
            grp = df.groupby(g)[col]
            res = grp.agg(operation).sort_values(ascending=False)
            effectifs = grp.count()
            table = pd.DataFrame({operation: res.round(2), "nb_valeurs": effectifs.reindex(res.index)})
            suite = f"\n({len(res) - n} groupes de plus non affichés)" if len(res) > n else ""
            return f"{entete}\n{operation} de `{col}` par `{g}` :\n{table.head(n).to_string()}{suite}"
        val = getattr(df[col], operation)()
        if operation in ("count", "nunique"):
            val = int(val)
        elif isinstance(val, (int, float)) or hasattr(val, "item"):
            val = round(float(val), 2)
        return f"{entete}\n{operation} de `{col}` = {val}"
    except Exception as e:  # noqa: BLE001
        log.exception("statistiques")
        return f"Erreur : {e}"


@mcp.tool()
def chercher_documentation(requete: str, k: int = 4) -> list[dict]:
    """Recherche sémantique dans la documentation : 15 fiches métier O*NET OnLine (U.S. Department of Labor)
    qui décrivent les métiers du dataset (Software Developers, Data Scientists, Database Architects,
    Business Intelligence Analysts, Computer Systems Analysts, UX/Web Designers, Project Management...).
    Chaque fiche contient : résumé du métier, tâches, logiciels et technologies, compétences, formation,
    expérience (Job Zone), salaires médians et perspectives d'emploi.

    - requete : la question ou des mots-clés, en français ou en anglais (le corpus est en anglais :
      mettre le nom du métier en anglais améliore la recherche, ex. « Data Scientists tasks »).
    - k : nombre de passages renvoyés (entre 1 et 8).
    Renvoie une liste de passages {texte, source (fichier), page (numéro de section), section, score}.
    Score = similarité cosinus : au-dessus de 0.6, passage pertinent ; en dessous de 0.45, passage
    hors sujet (la documentation ne traite probablement pas la question).
    """
    try:
        log.info("chercher_documentation(%r, k=%s)", requete, k)
        res = chercher(requete, max(1, min(int(k), 8)))
        log.info("recherche terminée : scores %s", [p["score"] for p in res])
        return res
    except Exception as e:  # noqa: BLE001
        log.exception("chercher_documentation")
        return [{"erreur": f"Erreur : {e}. L'index existe-t-il ? Lancer : python src/rag.py"}]


if __name__ == "__main__":
    mcp.run()
