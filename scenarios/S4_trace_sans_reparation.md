# S4 — Boucle de réparation

Trace brute produite par `python src/scenarios.py S4` le 2026-12-11 23:42.

### Demande (442 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur souhaite voir l'évolution mensuelle du salaire minimum médian pour les 5 postes les plus fréquents et un box plot du salaire maximum par taille d'entreprise. Cette demande est clairement dans la branche visualisation.

```text
[utilisateur] Trace l'évolution mensuelle du salaire minimum médian (offres payées à l'année) pour les 5 intitulés de poste les plus fréquents, et un box plot du salaire maximum par taille d'entreprise.
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur l'évolution mensuelle du salaire minimum médian pour les 5 intitulés de poste les plus fréquents, et un box plot du salaire maximum par taille d'entreprise. Les colonnes utiles sont `Job Title`, `Posting Month`, `Minimum Pay` et `Company Size`. Attention à la présence de valeurs manquantes pour `Minimum Pay` et `Maximum Pay`, qui peuvent affecter l'exactitude des box plots.", "graphiques": [{"type": "line", "x": "Posting Month", "y": "Minimum Pay", "couleur": "Job Title", "titre": "Évolution mensuelle du salaire minimum médian par intitulé de poste (5 plus fréquents)", "justification": "Un diagramme en lignes montre l'évolution temporelle du salaire minimum médian pour les 5 intitulés de poste les plus fréquents."}, {"type": "box", "x": "Company Size", "y": "Maximum Pay", "couleur": null, "titre": "Box plot du salaire maximum par taille d'entreprise", "justification": "Un box plot représente la distribution des salaires maximums selon la taille de l'entreprise."}]}
Essai 1/3 : succès, 2 figure(s) (419 s au total).
```

**Présenté à l'humain (interrupt) :**
- titres des figures : ['Évolution mensuelle du salaire minimum médian par intitulé de poste (5 plus fréquents)', "Box plot du salaire maximum par taille d'entreprise"]

```python
import plotly.express as px

# Filtrage des 5 intitulés de poste les plus fréquents
top_jobs = ['Software Engineer', 'Data Engineer', 'Business Analyst', 'Data Scientist', 'Developer']
filtered_df = df[df['Job Title'].isin(top_jobs)]

# Agrégation pour l'évolution mensuelle du salaire minimum médian
evolution_salaire = filtered_df.groupby(['Posting Month', 'Job Title']).agg({'Minimum Pay': 'median'}).reset_index()
evolution_salaire = evolution_salaire.dropna(subset=['Minimum Pay'])
fig1 = px.line(evolution_salaire, x='Posting Month', y='Minimum Pay', color='Job Title', title='Évolution mensuelle du salaire minimum médian par intitulé de poste (5 plus fréquents)')
fig1.update_layout(xaxis_title='Mois de publication', yaxis_title='Salaire minimum médian ($/an)')

# Agrégation pour le box plot du salaire maximum par taille d'entreprise
box_plot = px.box(df.dropna(subset=['Maximum Pay']), x='Company Size', y='Maximum Pay', title='Box plot du salaire maximum par taille d\'entreprise')
box_plot.update_layout(xaxis_title='Taille de l\'entreprise', yaxis_title='Salaire maximum ($/an)')

# Ajout des figures à la liste
figures = [fig1, box_plot]
```

### Validation humaine : ok (0 s)
- **Branche choisie par le routeur :** `visualisation`
- **Raisonnement du routeur :** L'utilisateur souhaite voir l'évolution mensuelle du salaire minimum médian pour les 5 postes les plus fréquents et un box plot du salaire maximum par taille d'entreprise. Cette demande est clairement dans la branche visualisation.

```text
[assistant] Dashboard validé et exporté (2 figures) : C:\Users\Hp\agentic-ai\mini-projet-analyste-augmente\dashboards\dashboard_003.html
```

**Journal du pipeline de visualisation :**
```text
Résumé du dataset : 3988 caractères (au lieu de 25114 lignes).
Recommandation : {"raisonnement": "La demande porte sur l'évolution mensuelle du salaire minimum médian pour les 5 intitulés de poste les plus fréquents, et un box plot du salaire maximum par taille d'entreprise. Les colonnes utiles sont `Job Title`, `Posting Month`, `Minimum Pay` et `Company Size`. Attention à la présence de valeurs manquantes pour `Minimum Pay` et `Maximum Pay`, qui peuvent affecter l'exactitude des box plots.", "graphiques": [{"type": "line", "x": "Posting Month", "y": "Minimum Pay", "couleur": "Job Title", "titre": "Évolution mensuelle du salaire minimum médian par intitulé de poste (5 plus fréquents)", "justification": "Un diagramme en lignes montre l'évolution temporelle du salaire minimum médian pour les 5 intitulés de poste les plus fréquents."}, {"type": "box", "x": "Company Size", "y": "Maximum Pay", "couleur": null, "titre": "Box plot du salaire maximum par taille d'entreprise", "justification": "Un box plot représente la distribution des salaires maximums selon la taille de l'entreprise."}]}
Essai 1/3 : succès, 2 figure(s) (419 s au total).
```
