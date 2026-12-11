# S3 — Dashboard jusqu'à l'export

Trace brute produite par `python src/scenarios.py S3` le 2026-11-25 22:31.

### Demande (453 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur souhaite un dashboard des offres d'emploi tech, classées par intitulé de poste, type de contrat et mois de publication. Cette demande correspond à une visualisation demandant une représentation graphique des données.

```text
[utilisateur] Fais un dashboard des offres par intitulé de poste, par type de contrat et par mois de publication.
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur le nombre d'offres par intitulé de poste, par type de contrat et par mois de publication. Les colonnes utiles sont `Job Title`, `Job Position Type` et `Posting Month`. Attention à la présence de valeurs manquantes, notamment pour `Minimum Pay` et `Maximum Pay` qui pourraient affecter l'interprétation des graphiques.", "graphiques": [{"type": "bar", "x": "Job Title", "y": null, "couleur": null, "titre": "Nombre d'offres par intitulé de poste (15 plus fréquents)", "justification": "Un diagramme en barres compare des effectifs entre catégories."}, {"type": "bar", "x": "Job Position Type", "y": null, "couleur": null, "titre": "Nombre d'offres par type de contrat", "justification": "Un diagramme en barres compare des effectifs entre catégories."}, {"type": "line", "x": "Posting Month", "y": null, "couleur": null, "titre": "Tendance du nombre d'offres par mois de publication", "justification": "Un diagramme en ligne montre la tendance temporelle des offres."}]}
Essai 1/3 : succès, 3 figure(s) (429 s au total).
```

**Présenté à l'humain (interrupt) :**
- titres des figures : ["Nombre d'offres par intitulé de poste (15 plus fréquents)", "Nombre d'offres par type de contrat", "Tendance du nombre d'offres par mois de publication"]

```python
import plotly.express as px

# Nombre d'offres par intitulé de poste (15 plus fréquents)
job_title_counts = df["Job Title"].value_counts().head(15).reset_index()
job_title_counts.columns = ["Job Title", "Nombre d'offres"]
fig1 = px.bar(job_title_counts, x="Job Title", y="Nombre d'offres", title="Nombre d'offres par intitulé de poste (15 plus fréquents)")
figures = [fig1]

# Nombre d'offres par type de contrat
position_type_counts = df.groupby("Job Position Type").size().reset_index(name="Nombre d'offres")
fig2 = px.bar(position_type_counts, x="Job Position Type", y="Nombre d'offres", title="Nombre d'offres par type de contrat")
figures.append(fig2)

# Tendance du nombre d'offres par mois de publication
posting_month_counts = df.groupby("Posting Month").size().reset_index(name="Nombre d'offres")
fig3 = px.line(posting_month_counts, x="Posting Month", y="Nombre d'offres", title="Tendance du nombre d'offres par mois de publication")
figures.append(fig3)
```

### Validation humaine : ok (0 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur souhaite un dashboard des offres d'emploi tech, classées par intitulé de poste, type de contrat et mois de publication. Cette demande correspond à une visualisation demandant une représentation graphique des données.

```text
[assistant] Dashboard validé et exporté (3 figures) : C:\Users\Hp\agentic-ai\mini-projet-analyste-augmente\dashboards\dashboard_001.html
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur le nombre d'offres par intitulé de poste, par type de contrat et par mois de publication. Les colonnes utiles sont `Job Title`, `Job Position Type` et `Posting Month`. Attention à la présence de valeurs manquantes, notamment pour `Minimum Pay` et `Maximum Pay` qui pourraient affecter l'interprétation des graphiques.", "graphiques": [{"type": "bar", "x": "Job Title", "y": null, "couleur": null, "titre": "Nombre d'offres par intitulé de poste (15 plus fréquents)", "justification": "Un diagramme en barres compare des effectifs entre catégories."}, {"type": "bar", "x": "Job Position Type", "y": null, "couleur": null, "titre": "Nombre d'offres par type de contrat", "justification": "Un diagramme en barres compare des effectifs entre catégories."}, {"type": "line", "x": "Posting Month", "y": null, "couleur": null, "titre": "Tendance du nombre d'offres par mois de publication", "justification": "Un diagramme en ligne montre la tendance temporelle des offres."}]}
Essai 1/3 : succès, 3 figure(s) (429 s au total).
```

Dashboard copié dans `scenarios/S3_dashboard.html` (original : `C:\Users\Hp\agentic-ai\mini-projet-analyste-augmente\dashboards\dashboard_001.html`).
