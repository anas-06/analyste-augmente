"""Indexation et recherche documentaire (RAG).

    python src/rag.py      # indexe data/corpus/ dans chroma_db/
Voir docs/03_architecture.md, section 5.

Corpus : fiches métier O*NET (texte) et, éventuellement, des PDF.
- PDF  : une « page » = une page du PDF.
- .txt : une « page » = une section « === Section : ... === » de la fiche (Tasks, Technology Skills,
         Wages & Employment Trends...). Le numéro de page est le rang de la section et son nom est gardé.

Choix du découpage (justifié dans le rapport) :
- découpage À L'INTÉRIEUR d'une page/section : un morceau ne mélange jamais deux sections
  (« Tasks » et « Wages » répondent à des questions différentes) ;
- TAILLE = 500 caractères : le modèle d'embedding (MiniLM) ne lit que les 128 premiers tokens d'un texte
  et ignore le reste ; 500 caractères d'anglais ≈ 110 tokens, donc tout le morceau compte dans son vecteur.
  Une section O*NET est une liste de lignes courtes (une tâche, un logiciel) : 500 caractères ≈ 4 à 6 lignes ;
- coupe sur les fins de ligne, jamais au milieu d'une ligne : chaque tâche/compétence reste entière ;
- RECOUVREMENT = 100 caractères (≈ 1 ligne) : une liste coupée en deux garde du contexte ;
- chaque morceau est préfixé par « métier — section » : sans cela, un morceau « Python, SQL, Tableau »
  ne dit pas de quel métier il parle, et la recherche le confond avec les autres fiches.
"""
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent.parent
load_dotenv(RACINE / ".env")
TAILLE, RECOUVREMENT = 500, 100
DOSSIER_INDEX = RACINE / "chroma_db"
COLLECTION = "corpus"
MODELE_EMBEDDING = "paraphrase-multilingual-MiniLM-L12-v2"   # multilingue : questions en français, corpus en anglais

_collection = None


def _fonction_embedding():
    from chromadb.utils import embedding_functions
    return embedding_functions.SentenceTransformerEmbeddingFunction(model_name=MODELE_EMBEDDING)


def extraire_textes(dossier: Path) -> list[dict]:
    """Renvoie [{"texte", "source", "page", "section", "titre"}] pour chaque page des PDF et section des .txt."""
    pages = []
    for chemin in sorted(Path(dossier).iterdir()):
        if chemin.suffix.lower() == ".pdf":
            from pypdf import PdfReader
            for i, page in enumerate(PdfReader(str(chemin)).pages, start=1):
                texte = (page.extract_text() or "").strip()
                if texte:
                    pages.append({"texte": texte, "source": chemin.name, "page": i,
                                  "section": "", "titre": chemin.stem})
        elif chemin.suffix.lower() == ".txt":
            contenu = chemin.read_text(encoding="utf-8")
            m = re.search(r"^Titre : (.+)$", contenu, re.M)
            titre = m.group(1).strip() if m else chemin.stem
            blocs = re.split(r"^=== Section : (.+?) ===$", contenu, flags=re.M)
            # blocs = [en-tête, nom1, texte1, nom2, texte2, ...]
            for rang, (nom, texte) in enumerate(zip(blocs[1::2], blocs[2::2]), start=1):
                texte = texte.strip()
                if texte:
                    pages.append({"texte": texte, "source": chemin.name, "page": rang,
                                  "section": nom.strip(), "titre": titre})
    return pages


def decouper(texte: str, taille: int = TAILLE, recouvrement: int = RECOUVREMENT) -> list[str]:
    """Découpe un texte en morceaux d'au plus `taille` caractères, coupés en fin de ligne, qui se recouvrent."""
    lignes = [l for l in texte.splitlines() if l.strip()]
    morceaux, courant = [], []
    for ligne in lignes:
        while len(ligne) > taille:                         # ligne exceptionnellement longue : coupe dure
            morceaux.append(ligne[:taille])
            ligne = ligne[taille - recouvrement:]
        if courant and len("\n".join(courant + [ligne])) > taille:
            morceaux.append("\n".join(courant))
            # recouvrement : on reprend les dernières lignes tant qu'elles tiennent dans `recouvrement`
            reprise = []
            for l in reversed(courant):
                if len("\n".join([l] + reprise)) > recouvrement:
                    break
                reprise.insert(0, l)
            courant = reprise
        courant.append(ligne)
    if courant:
        morceaux.append("\n".join(courant))
    return morceaux


def indexer(dossier: Path = None) -> int:
    """Découpe, calcule les embeddings et stocke les morceaux dans ChromaDB ; renvoie le nombre de morceaux."""
    import chromadb
    dossier = Path(dossier or RACINE / os.getenv("CORPUS_DIR", "data/corpus"))
    client = chromadb.PersistentClient(path=str(DOSSIER_INDEX))
    try:
        client.delete_collection(COLLECTION)                 # réindexation complète
    except Exception:  # noqa: BLE001
        pass
    col = client.create_collection(COLLECTION, embedding_function=_fonction_embedding(),
                                   metadata={"hnsw:space": "cosine"})
    ids, docs, metas = [], [], []
    for p in extraire_textes(dossier):
        for j, morceau in enumerate(decouper(p["texte"])):
            entete = f"{p['titre']} — {p['section']}" if p["section"] else p["titre"]
            ids.append(f"{p['source']}#p{p['page']}#{j}")
            docs.append(f"{entete}\n{morceau}")
            metas.append({"source": p["source"], "page": p["page"], "section": p["section"], "titre": p["titre"]})
    for i in range(0, len(ids), 256):                        # par lots
        col.add(ids=ids[i:i + 256], documents=docs[i:i + 256], metadatas=metas[i:i + 256])
    return len(ids)


def _get_collection():
    global _collection
    if _collection is None:
        import chromadb
        client = chromadb.PersistentClient(path=str(DOSSIER_INDEX))
        _collection = client.get_collection(COLLECTION, embedding_function=_fonction_embedding())
    return _collection


def chercher(requete: str, k: int = 4) -> list[dict]:
    """Renvoie les k passages les plus proches : [{"texte", "source", "page", "section", "score"}].

    Le score est une similarité cosinus (1 = identique). Lève une erreur si l'index n'existe pas.
    """
    r = _get_collection().query(query_texts=[requete], n_results=k)
    return [{"texte": doc, "source": m["source"], "page": m["page"], "section": m.get("section", ""),
             "score": round(1 - dist, 3)}
            for doc, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])]


if __name__ == "__main__":
    n = indexer()
    print(n, "morceaux indexés dans", DOSSIER_INDEX)
    if len(sys.argv) > 1:
        for p in chercher(" ".join(sys.argv[1:])):
            print(f"\n[{p['score']}] {p['source']} p.{p['page']} ({p['section']})\n{p['texte'][:300]}")
