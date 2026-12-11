# S2 — Question chiffrée sur le dataset

Trace brute produite par `python src/scenarios.py S2` le 2026-12-11 23:23.

### Question (150 s)
- **Branche choisie par le routeur :** `analyse`
- **Raisonnement du routeur :** L'utilisateur demande une analyse chiffrée sur le salaire annuel minimum moyen par niveau de poste (Job Position Level) dans les offres d'emploi tech.

```text
[utilisateur] Quel est le salaire annuel minimum moyen par niveau de poste (Job Position Level) ?

[appel d'outil] statistiques({"colonne": "Minimum Pay", "operation": "mean", "groupe_par": "Job Position Level", "n": 50})

[résultat de statistiques]
[
 {
  "type": "text",
  "text": "Lignes après filtres : 25114 sur 25114 ; valeurs renseignées de `Minimum Pay` : 1812\nNote : salaires annuels en dollars, renseignés pour 1812 offres seulement (sur 25114).\nmean de `Minimum Pay` par `Job Position Level` :\n                         mean  nb_valeurs\nJob Position Level                       \nDirector            143217.39          23\nExecutive           129250.00           4\nMid-Senior level    113181.15        1093\nAssociate            83695.28         466\nEntry level          73767.44         215\nInternship           55818.18          11",
  "id": "lc_f9edce5a-9eb0-489c-b379-79747c3ba2ab"
 }
]

[assistant] Le salaire annuel minimum moyen par niveau de poste est comme suit :

- Director : 143,217.39 USD
- Executive : 129,250.00 USD
- Mid-Senior level : 113,181.15 USD
- Associate : 83,695.28 USD
- Entry level : 73,767.44 USD
- Internship : 55,818.18 USD

Ces valeurs sont basées sur 1,812 offres où le salaire minimum a été renseigné.
```

### Question de suivi (mémoire) (45 s)
- **Branche choisie par le routeur :** `analyse`
- **Raisonnement du routeur :** L'utilisateur demande le nombre d'offres de Data Scientist en fonction du type de contrat, ce qui nécessite une analyse des données.

```text
[utilisateur] Et combien d'offres de Data Scientist sont en contrat (Contract) ?

[appel d'outil] statistiques({"colonne": "Job Title", "operation": "count", "filtres": "Job Title == Data Scientist; Job Position Type == Contract"})

[résultat de statistiques]
[
 {
  "type": "text",
  "text": "Lignes après filtres : 770 sur 25114 (filtres : Job Title == Data Scientist; Job Position Type == Contract) ; valeurs renseignées de `Job Title` : 770\ncount de `Job Title` = 770",
  "id": "lc_6c82cb57-334d-4273-b60e-7c6b106c31b8"
 }
]

[assistant] Il y a 770 offres de Data Scientist en contrat.
```
