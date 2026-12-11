# Analyste de données augmenté — Offres d'emploi tech aux États-Unis

Mini-projet **Agentic DataViz** et **Agentic AI** · Master 2 I2A · Université Paris 8 · Pr Mehdi Ammi
**Étudiant :** Anas EL ALAOUI · travail individuel

Un assistant qui répond en langage naturel sur le marché de l'emploi tech aux États-Unis :

- **documentation** : il cherche dans 15 fiches métier O*NET et **cite ses sources** (fichier, section, page) ;
- **analyse** : il calcule une réponse chiffrée sur 25 114 offres d'emploi, **toujours par un outil** ;
- **visualisation** : il génère un **dashboard Plotly** (JSON de recommandation → code → exécution isolée →
  réparation), le soumet à **validation humaine**, puis l'exporte en HTML.

Tous les outils sont servis par **un serveur MCP** (`src/mcp_server.py`).

## Données

| Source | Contenu | Rôle |
| --- | --- | --- |
| `data/dataset.csv` | `job_postings.csv` du cours (séances 7 à 10) : 25 114 offres, 2017-2021, 17 colonnes (intitulé, type de contrat, niveau, expérience, salaires min/max, nb de candidats, secteur, taille d'entreprise…) | analyse et visualisation |
| `data/corpus/` | 15 fiches métier **O*NET OnLine** (U.S. Department of Labor, licence CC BY 4.0), converties en texte : tâches, logiciels, compétences, formation, salaires médians, perspectives | recherche documentaire (RAG) |

Chaque fiche indique les `Job Title` du dataset qu'elle décrit. Détail et questions types : [fiche_choix_donnees.md](fiche_choix_donnees.md).

## Installation et lancement (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env                       # puis choisir le modèle (voir ci-dessous)
ollama pull qwen2.5:7b                       # modèle local recommandé
ollama create qwen2.5-8k -f Modelfile        # même modèle, contexte 8 192 tokens, température 0
.\.venv\Scripts\python.exe src\check_setup.py        # doit afficher « OK »
.\.venv\Scripts\python.exe src\rag.py                # indexe le corpus dans chroma_db/ (une fois)
.\.venv\Scripts\streamlit.exe run src\app.py         # interface
```

`.env` : `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=qwen2.5-8k`, `DATASET_PATH=data/dataset.csv`,
`CORPUS_DIR=data/corpus`. Avec un modèle local sur CPU, une réponse prend de 30 s à 2 min, un dashboard plusieurs minutes.
Le contexte par défaut d'Ollama (4 096 tokens) est trop court pour le résumé du dataset et les passages
RAG : d'où le modèle dérivé `qwen2.5-8k` défini dans `Modelfile`.

Autres points d'entrée :

```powershell
.\.venv\Scripts\python.exe src\viz_pipeline.py "Compare les salaires par niveau de poste"   # pipeline SEUL, hors graphe
.\.venv\Scripts\python.exe src\graph.py "Combien d'offres en contrat ?"                    # graphe en ligne de commande
.\.venv\Scripts\python.exe src\scenarios.py                                                # rejoue les 5 scénarios -> scenarios/
```

## Architecture

```mermaid
flowchart TD
    START([START]) --> memoire[memoire<br/>résumé au-delà de 10 messages]
    memoire --> routeur{routeur<br/>Pydantic : raisonnement + destination}
    routeur -->|documentation| doc[agent RAG<br/>chercher_documentation]
    routeur -->|analyse| ana[agent ReAct<br/>resumer_dataset, valeurs_colonne, statistiques]
    routeur -->|visualisation| viz[pipeline de visualisation<br/>workflow]
    doc --> END([END])
    ana --> END
    viz -->|figures| valider{valider<br/>interrupt}
    viz -->|échec après 3 essais| END
    valider -->|ok| export[exporter<br/>dashboard HTML]
    valider -->|remarque| viz
    export --> END
```

| Fichier | Rôle |
| --- | --- |
| `src/mcp_server.py` | serveur MCP (FastMCP, stdio) : `resumer_dataset`, `valeurs_colonne`, `statistiques`, `chercher_documentation` |
| `src/rag.py` | extraction, découpage (500 caractères, recouvrement 100, par section), embeddings multilingues, ChromaDB |
| `src/donnees.py` | chargement du dataset et résumé adapté à la fenêtre de contexte |
| `src/viz_pipeline.py` | résumé → recommandation JSON (chain-of-thought) → code Plotly → exécution isolée → contrôle qualité → réparation (3 essais) → dashboard |
| `src/graph.py` | `StateGraph`, routeur, agents, validation humaine, mémoire par `thread_id` |
| `src/app.py` | interface Streamlit |
| `src/scenarios.py` | exécute les 5 scénarios et écrit les traces dans `scenarios/` |
| `src/llm.py`, `src/sortie.py`, `src/check_setup.py` | fournis par l'enseignant |

### Choix principaux

- **Routeur** : sortie `Route` (Pydantic) dont le premier champ est le raisonnement ; arête conditionnelle sur `destination`.
- **Documentation et analyse = agents** (le LLM choisit les outils et peut reformuler/réessayer) ;
  **visualisation = workflow** (étapes fixes, testable seul, plus fiable avec un petit modèle).
- **Aucun chiffre sans calcul** : le system prompt de l'agent d'analyse l'interdit ; l'outil `statistiques`
  n'accepte qu'une liste fermée d'opérations et des filtres simples.
- **Outils robustes** : arguments bornés, colonnes retrouvées sans tenir compte de la casse,
  erreurs **renvoyées** comme messages lisibles (« Erreur : colonne inconnue… ») que l'agent peut corriger.
- **Exécution isolée** : imports interdits (pd, px, go fournis), motifs dangereux refusés (`os`, `open(`,
  `eval(`, `getattr(`, dunder…), contrôle par l'AST, builtins réduits, copie du DataFrame.
- **Contrôle qualité des figures** : un code qui tourne peut produire un graphique faux (25 000 points bruts,
  texte en ordonnée, figure sans titre) ; ce défaut est renvoyé à la boucle de réparation comme une erreur.
- **Boucles bornées** : 3 essais de réparation, `recursion_limit` (10 et 16) sur les agents,
  `max_tokens` sur les appels, 3 remarques humaines au plus par dashboard.
- **Session MCP persistante** : un seul processus serveur pour toute la vie du graphe (sinon ~15 s de
  démarrage par appel d'outil). Le modèle d'embeddings est chargé au démarrage du serveur, dans le thread
  principal : sous Windows, le charger dans le thread où MCP exécute les outils provoquait un interblocage.

## Scénarios

Traces brutes dans [scenarios/](scenarios/) (produites par `src/scenarios.py`) :
S1 documentation avec sources · S2 question chiffrée · S3 dashboard exporté (`scenarios/S3_dashboard.html`) ·
S4 boucle de réparation · S5 refus humain puis validation.

## Documentation du sujet

Le sujet complet est dans [docs/](docs/) : cahier des charges, architecture, livrables, évaluation,
guide technique, notions, démonstration.
