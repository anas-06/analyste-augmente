# S4 — Boucle de réparation

Trace brute produite par `python src/scenarios.py S4` le 2026-12-11 23:52.

### Tentative 1 — demande (537 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur demande une heatmap du nombre d'offres par niveau de poste et par année, ainsi que la liste des 10 compétences les plus demandées pour les Data Scientists. Cette demande correspond à une visualisation graphique.

```text
[utilisateur] Montre les 10 compétences (colonne Job Skills, liste séparée par des virgules) les plus demandées pour les Data Scientists, puis une heatmap du nombre d'offres par niveau de poste et par année.
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur les compétences les plus demandées pour les Data Scientists et une heatmap du nombre d'offres par niveau de poste et par année. Les colonnes utiles sont `Job Title`, `Job Position Level`, `Posting Year`, et `Job Skills`. Attention à la colonne `Job Skills` qui contient des valeurs textuelles et peut contenir de nombreuses valeurs uniques.", "graphiques": [{"type": "bar", "x": "Job Skills", "y": null, "couleur": "Job Title", "titre": "Compétences les plus demandées pour les Data Scientists", "justification": "Un diagramme en barres montre les compétences les plus fréquentes pour les postes de Data Scientist."}, {"type": "heatmap", "x": "Job Position Level", "y": "Posting Year", "couleur": null, "titre": "Heatmap du nombre d'offres par niveau de poste et par année", "justification": "Une heatmap visualise la fréquence des offres par niveau de poste et par année."}]}
Essai 1/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
 To use the index, pass it in directly as `df.index`.
Essai 2/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
 To use the index, pass it in directly as `df.index`.
Essai 3/3 : succès, 2 figure(s) (515 s au total).
```

**Présenté à l'humain (interrupt) :**
- titres des figures : ['Compétences les plus demandées pour les Data Scientists', "Heatmap du nombre d'offres par niveau de poste et par année"]

```python
import plotly.express as px

# Compétences les plus demandées pour les Data Scientists
data_skills = df[df["Job Title"] == "Data Scientist"]["Job Skills"].dropna()
skills_list = data_skills.str.split(', ').explode().value_counts().head(15).reset_index()
skills_list.columns = ['Job Skills', 'count']
fig_skills = px.bar(skills_list, x="Job Skills", y="count", color="Job Skills", title="Compétences les plus demandées pour les Data Scientists", labels={"Job Skills": "Compétences", "count": "Nombre d'occurrences"})
figures = [fig_skills]

# Heatmap du nombre d'offres par niveau de poste et par année
c = df.groupby(["Job Position Level", "Posting Year"]).size().reset_index(name="Nombre d'offres")
fig_heatmap = px.density_heatmap(c, x="Job Position Level", y="Posting Year", z="Nombre d'offres", title="Heatmap du nombre d'offres par niveau de poste et par année", labels={"z": "Nombre d'offres"})
figures.append(fig_heatmap)
```

### Tentative 1 — validation humaine : ok (0 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur demande une heatmap du nombre d'offres par niveau de poste et par année, ainsi que la liste des 10 compétences les plus demandées pour les Data Scientists. Cette demande correspond à une visualisation graphique.

```text
[assistant] Dashboard validé et exporté (2 figures) : C:\Users\Hp\agentic-ai\mini-projet-analyste-augmente\dashboards\dashboard_004.html
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur les compétences les plus demandées pour les Data Scientists et une heatmap du nombre d'offres par niveau de poste et par année. Les colonnes utiles sont `Job Title`, `Job Position Level`, `Posting Year`, et `Job Skills`. Attention à la colonne `Job Skills` qui contient des valeurs textuelles et peut contenir de nombreuses valeurs uniques.", "graphiques": [{"type": "bar", "x": "Job Skills", "y": null, "couleur": "Job Title", "titre": "Compétences les plus demandées pour les Data Scientists", "justification": "Un diagramme en barres montre les compétences les plus fréquentes pour les postes de Data Scientist."}, {"type": "heatmap", "x": "Job Position Level", "y": "Posting Year", "couleur": null, "titre": "Heatmap du nombre d'offres par niveau de poste et par année", "justification": "Une heatmap visualise la fréquence des offres par niveau de poste et par année."}]}
Essai 1/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
 To use the index, pass it in directly as `df.index`.
Essai 2/3 : échec -> ValueError: Value of 'x' is not the name of a column in 'data_frame'. Expected one of ['Job Skills', 'count'] but received: index
 To use the index, pass it in directly as `df.index`.
Essai 3/3 : succès, 2 figure(s) (515 s au total).
```

**Réparation réussie à la tentative 1** : erreur d'exécution corrigée par la boucle.
