# Scénarios de démonstration

Les traces complètes, **non retouchées**, sont produites par `python src/scenarios.py S1 … S6` et
déposées dans ce dossier (`S{n}_trace.md`). Ce fichier en donne la synthèse selon le modèle
`templates/scenarios.md`. Modèle : `qwen2.5:7b` (Ollama, contexte 8 192 tokens, CPU).

## S1 — Question sur la documentation (Agentic AI)

- **Demande :** « Quelles tâches et quels logiciels O*NET associe-t-il au métier de Data Scientist ? Cite ta source. »
- **Branche choisie par le routeur et son raisonnement :** `documentation` — « L'utilisateur demande des
  informations sur les tâches et les logiciels associés au métier de Data Scientist selon la documentation
  O*NET. Cette question cherche une description détaillée du métier […] ».
- **Trace :** voir `S1_trace.md`. Requêtes planifiées (une par aspect) puis exécutées via MCP :
  - `chercher_documentation("Data Scientists tasks")` → section *Tasks*, scores 0,76 à 0,80 ;
  - `chercher_documentation("Data Scientists software skills technology")` → section *Software Skills*, 0,75 à 0,78 ;
  - `chercher_documentation("Data Scientists source")` → 0,61 à 0,67.
- **Réponse, avec les sources citées :** tâches (analyser et traiter de grands ensembles de données, créer
  des visualisations, tester et valider des modèles, présenter les résultats…) et logiciels (IBM SPSS
  Statistics, SAS, TensorFlow, MATLAB, Docker, GitHub, Kubernetes, Apache Spark, Power BI, Snowflake…),
  avec la source « onet_15-2051_00_Data_Scientists.txt, section « Tasks », p. 2 ; section « Software
  Skills », p. 9 ». Les logiciels cités ont été vérifiés dans la fiche.
- **Question hors corpus :** « Que dit la documentation sur la convention collective des boulangers en
  France ? » → 3 recherches, passages sans rapport (scores 0,35 à 0,67, logiciels et salaires d'autres
  métiers) → « La documentation ne contient pas d'informations spécifiques sur la convention collective
  des boulangers en France. », **sans source inventée**.
- **Avant correction** (première exécution) : l'agent répondait à la question hors corpus sans chercher, avec
  « (source : N/A) », et ne faisait qu'une recherche pour « tâches et logiciels ». D'où la planification
  des requêtes dans le nœud `documentation` (voir le rapport).

## S2 — Question chiffrée sur le dataset (Agentic AI)

- **Demande :** « Quel est le salaire annuel minimum moyen par niveau de poste (Job Position Level) ? »,
  puis la question de suivi « Et combien d'offres de Data Scientist sont en contrat (Contract) ? ».
- **Branche choisie :** `analyse` pour les deux (la question de suivi est comprise grâce à la mémoire du `thread_id`).
- **Trace (outils appelés et résultats) :** voir `S2_trace.md`.
  - `statistiques(colonne="Minimum Pay", operation="mean", groupe_par="Job Position Level")`
  - `statistiques(colonne="Job Title", operation="count", filtres="Job Title == Data Scientist; Job Position Type == Contract")`
- **Réponse :** Director 143 217 $, Executive 129 250 $, Mid-Senior level 113 181 $, Associate 83 695 $,
  Entry level 73 768 $, Internship 55 818 $ (sur 1 812 offres renseignées) ; puis « 770 offres ».
- **Vérification du chiffre (calcul indépendant, pandas hors de l'assistant) :**

  ```python
  df.groupby("Job Position Level")["Minimum Pay"].agg(["mean", "count"])
  ((df["Job Title"] == "Data Scientist") & (df["Job Position Type"] == "Contract")).sum()
  ```

  | Niveau | Moyenne | Nb |
  | --- | --- | --- |
  | Director | 143 217,39 | 23 |
  | Executive | 129 250,00 | 4 |
  | Mid-Senior level | 113 181,15 | 1 093 |
  | Associate | 83 695,28 | 466 |
  | Entry level | 73 767,44 | 215 |
  | Internship | 55 818,18 | 11 |

  Data Scientist en contrat : **770**. Les chiffres de l'assistant sont identiques.

## S3 — Dashboard jusqu'à l'export (DataViz)

- **Demande :** « Fais un dashboard des offres par intitulé de poste, par type de contrat et par mois de publication. »
- **Recommandation JSON (avec le raisonnement) :**

  ```json
  {"raisonnement": "La demande porte sur le nombre d'offres par intitulé de poste, par type de contrat et par mois de publication. Les colonnes utiles sont `Job Title`, `Job Position Type` et `Posting Month`. Attention à la présence de valeurs manquantes […]",
   "graphiques": [
    {"type": "bar",  "x": "Job Title",         "y": null, "titre": "Nombre d'offres par intitulé de poste (15 plus fréquents)"},
    {"type": "bar",  "x": "Job Position Type", "y": null, "titre": "Nombre d'offres par type de contrat"},
    {"type": "line", "x": "Posting Month",     "y": null, "titre": "Tendance du nombre d'offres par mois de publication"}]}
  ```

- **Code généré :**

  ```python
  job_title_counts = df["Job Title"].value_counts().head(15).reset_index()
  job_title_counts.columns = ["Job Title", "Nombre d'offres"]
  fig1 = px.bar(job_title_counts, x="Job Title", y="Nombre d'offres", title="Nombre d'offres par intitulé de poste (15 plus fréquents)")
  figures = [fig1]
  position_type_counts = df.groupby("Job Position Type").size().reset_index(name="Nombre d'offres")
  fig2 = px.bar(position_type_counts, x="Job Position Type", y="Nombre d'offres", title="Nombre d'offres par type de contrat")
  figures.append(fig2)
  posting_month_counts = df.groupby("Posting Month").size().reset_index(name="Nombre d'offres")
  fig3 = px.line(posting_month_counts, x="Posting Month", y="Nombre d'offres", title="Tendance du nombre d'offres par mois de publication")
  figures.append(fig3)
  ```

  (La ligne `import plotly.express as px` écrite par le modèle est retirée par l'exécution isolée : `px` est déjà fourni.)
- **Validation humaine :** « ok ».
- **Fichier du dashboard :** `scenarios/S3_dashboard.html` (3 figures).

## S4 — Boucle de réparation (DataViz)

- **Demande :** « Montre les 10 compétences (colonne Job Skills, liste séparée par des virgules) les plus
  demandées pour les Data Scientists, puis une heatmap du nombre d'offres par niveau de poste et par année. »
- **Journal des essais (erreur de chaque essai) :**

  ```text
  Essai 1/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
  Essai 2/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
  Essai 3/3 : succès, 2 figure(s) (515 s au total).
  ```

  Après `value_counts().reset_index()`, le modèle utilisait une colonne `index` qui n'existe plus avec
  pandas 2. L'erreur et le code ont été renvoyés au LLM à chaque essai ; au 3ᵉ, il renomme les colonnes.
- **Code final :**

  ```python
  data_skills = df[df["Job Title"] == "Data Scientist"]["Job Skills"].dropna()
  skills_list = data_skills.str.split(', ').explode().value_counts().head(15).reset_index()
  skills_list.columns = ['Job Skills', 'count']
  fig_skills = px.bar(skills_list, x="Job Skills", y="count", color="Job Skills",
                      title="Compétences les plus demandées pour les Data Scientists",
                      labels={"Job Skills": "Compétences", "count": "Nombre d'occurrences"})
  figures = [fig_skills]
  c = df.groupby(["Job Position Level", "Posting Year"]).size().reset_index(name="Nombre d'offres")
  fig_heatmap = px.density_heatmap(c, x="Job Position Level", y="Posting Year", z="Nombre d'offres",
                                   title="Heatmap du nombre d'offres par niveau de poste et par année")
  figures.append(fig_heatmap)
  ```

- **Fichier du dashboard :** `scenarios/S4_dashboard.html`.
- **Limite constatée :** le modèle garde 15 compétences au lieu de 10, et `density_heatmap` regroupe les
  années deux par deux. Le contrôle qualité ne détecte pas ces écarts sémantiques : c'est la validation
  humaine qui doit les repérer.
- Une première exécution de S4 (`S4_trace_sans_reparation.md`, demande plus simple) avait réussi du
  premier coup : nous l'avons gardée pour montrer qu'une réparation ne se déclenche que sur une erreur réelle.

## S5 — Refus puis correction par l'humain (Agentic AI)

- **Demande :** « Montre le nombre d'offres par niveau de poste (Job Position Level) dans un diagramme en barres. »
- **Résultat présenté à l'humain (1) :** une figure, « Nombre d'offres par niveau de poste », barres triées.
- **Remarque de l'humain :** « Mets les barres dans l'ordre décroissant, colore-les par type de contrat et
  ajoute un titre plus explicite. » (reprise par `Command(resume=remarque)`)
- **Résultat corrigé :** barres empilées colorées par `Job Position Type`, titre « Nombre d'offres par niveau
  de poste et type de contrat (dans l'ordre décroissant) ». Le code régénéré part de la version précédente.
- **Validation :** « ok » → export `scenarios/S5_dashboard.html`.
- **Limite constatée :** le tri porte d'abord sur le nom du niveau : l'ordre décroissant n'est respecté
  qu'en partie. Un second refus aurait été possible (3 révisions au maximum).

## S6 — Mémoire longue (Agentic AI, critère « Mémoire »)

- **Objectif :** démontrer le critère « Mémoire » : conversation par `thread_id` et résumé de l'historique
  au-delà de `N_MAX_MESSAGES = 10` messages (nœud `memoire`, `RemoveMessage`).
- **Déroulé :** 6 questions chiffrées dans le même `thread_id`, puis « Reprends ma toute première question de
  cette conversation : quel métier concernait-elle, et quel est le salaire minimum moyen de ce métier ? ».
- **Résumé conservé dans l'état** (les messages correspondants ont été retirés) :

  ```text
  - Combien d'offres de Data Engineer y a-t-il? → Il y a 3462 offres pour le poste de Data Engineer.
  - Sur tout le dataset, combien d'offres sont en contrat (Contract)? → Il y a 5023 offres en contrat sur tout le dataset.
  - Quel intitulé de poste a le plus d'offres? → Le poste de "Software Engineer" a le plus d'offres avec 8112 offres.
  - Combien d'offres de niveau Entry level? → Il y a 4133 offres pour des postes de niveau Entry level.
  ```

- **Réponse finale :** `statistiques(colonne="Minimum Pay", operation="mean", filtres="Job Title == Data Engineer")`
  → « 116 363,64 dollars par an, sur 220 offres ». Vérifié avec pandas : 116 363,64 sur 220. ✔
- **Vérification des autres chiffres (pandas) :** 3 462 Data Engineer ✔, 4 133 Entry level ✔, 1 485 Data Analyst ✔,
  5 023 en contrat ✔, Software Engineer 8 112 ✔.
- **Défaut constaté (échange 5) :** « Quelle taille d'entreprise publie le plus d'offres ? » → l'agent a lu le
  résumé du dataset et répondu avec le **secteur** (« Internet », 5 052 offres, chiffre exact mais pour
  `Company Industry`) au lieu de `Company Size` (« 1,001-5,000 employees », 10 171). Lors d'une exécution
  précédente, il avait appelé une colonne inexistante (« Employer Size ») et le garde-fou avait refusé de répondre.
- **Corrections apportées grâce à ce scénario :** (1) le résumé est désormais *ajouté* au précédent par le code
  (le LLM perdait les premiers échanges en réécrivant tout) ; (2) le résumé est placé en tête de la conversation
  donnée à l'agent (dans le system prompt, il était ignoré). Les exécutions précédentes sont décrites dans le rapport.
