"""Chargement et résumé du dataset, partagés par le serveur MCP et le pipeline de visualisation."""
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent.parent
load_dotenv(RACINE / ".env")


@lru_cache(maxsize=1)
def charger_dataset(chemin: str | None = None) -> pd.DataFrame:
    """Charge le dataset (CSV ou Parquet) une seule fois et ajoute des colonnes dérivées utiles."""
    chemin = Path(chemin or os.getenv("DATASET_PATH", "data/dataset.csv"))
    if not chemin.is_absolute():
        chemin = RACINE / chemin
    df = pd.read_parquet(chemin) if chemin.suffix == ".parquet" else pd.read_csv(chemin)
    if "Job Posting Date" in df.columns:
        df["Job Posting Date"] = pd.to_datetime(df["Job Posting Date"], errors="coerce")
        df["Posting Year"] = df["Job Posting Date"].dt.year
        df["Posting Month"] = df["Job Posting Date"].dt.to_period("M").astype(str)
    return df


def resumer(df: pd.DataFrame, max_lignes: int = 10) -> str:
    """Résumé qui tient dans la fenêtre de contexte : schéma, valeurs manquantes, statistiques, échantillon.

    On n'envoie jamais les données brutes : 25 000 lignes représenteraient ~2 millions de tokens.
    Le résumé fait ~1 500 tokens quelle que soit la taille du dataset.
    """
    max_lignes = max(1, min(int(max_lignes), 20))
    n = len(df)
    lignes = [f"Dataset : {n} lignes, {df.shape[1]} colonnes.", "", "Colonnes (type ; % renseigné ; détail) :"]
    for col in df.columns:
        s = df[col]
        rempli = f"{100 * s.notna().mean():.0f} %"
        if pd.api.types.is_numeric_dtype(s):
            d = s.describe()
            detail = (f"min={d['min']:.6g}, médiane={s.median():.6g}, moyenne={d['mean']:.6g}, max={d['max']:.6g}"
                      if s.notna().any() else "vide")
            typ = "numérique"
        elif pd.api.types.is_datetime64_any_dtype(s):
            detail, typ = f"du {s.min():%Y-%m-%d} au {s.max():%Y-%m-%d}", "date"
        else:
            nb = s.nunique()
            if nb <= 30 or s.astype(str).str.len().mean() < 40:
                top = ", ".join(f"{k} ({v})" for k, v in s.value_counts().head(6).items())
                detail, typ = f"{nb} valeurs distinctes ; plus fréquentes : {top}", "catégorielle"
            else:
                detail, typ = f"{nb} valeurs distinctes (texte libre)", "texte"
        lignes.append(f"- `{col}` ({typ} ; {rempli}) : {detail}")
    echantillon = df.sample(min(max_lignes, n), random_state=0).copy()
    for col in echantillon.columns:
        if echantillon[col].dtype == object:
            echantillon[col] = echantillon[col].astype(str).str.slice(0, 40)
    lignes += ["", f"Échantillon aléatoire de {len(echantillon)} lignes (textes tronqués à 40 caractères) :",
               echantillon.to_csv(index=False)]
    return "\n".join(lignes)
