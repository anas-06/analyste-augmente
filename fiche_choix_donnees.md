# Fiche de choix des données

**Nom :** Anas EL ALAOUI
**Domaine :** Emploi — offres d'emploi dans la tech et la data aux États-Unis (2017-2021)

## Dataset

| | |
| --- | --- |
| Lien | `job_postings.csv`, fourni dans les séances 7 à 10 d'Agentic DataViz (dépôt du cours) — **source d'origine et licence à confirmer** |
| Licence | à confirmer (jeu de données fourni par l'enseignant) |
| Nombre de lignes | 25 114 offres (17 colonnes), publiées entre le 01/01/2017 et le 31/12/2021 |
| Colonnes numériques (au moins 3) | `Years of Experience`, `Minimum Pay`, `Maximum Pay`, `Number of Applicants` (+ `Job Posting Date`, temporelle) |
| Colonnes catégorielles (au moins 2) | `Job Title` (53 intitulés), `Job Position Type` (6), `Job Position Level` (6), `Company Industry` (119), `Company Size` (8), `Pay Rate` (yr / hr), `Job Location` ; plus `Job Skills` (liste de compétences en texte) |

Limites déjà repérées : salaires renseignés pour 1 812 offres seulement (7 %) ; ce sont des montants annuels en dollars, y compris pour les 316 offres marquées `Pay Rate = hr` (montant déjà annualisé, médiane 102 500 $) ; nombre de candidats manquant pour 30 % des offres ; 5 138 offres localisées seulement « United States ».

## Corpus documentaire

Fiches métier **O*NET OnLine** (U.S. Department of Labor), licence **CC BY 4.0**, converties en texte (`data/corpus/`). Chaque fiche décrit un métier : tâches, compétences et logiciels utilisés, niveau de formation et d'expérience (*Job Zone*), salaires médians, perspectives d'emploi.

| Document | Lien | Pages (≈ 3 000 caractères) |
| --- | --- | --- |
| Software Developers (15-1252.00) | https://www.onetonline.org/link/summary/15-1252.00 | 9 |
| Database Architects (15-1243.00) | https://www.onetonline.org/link/summary/15-1243.00 | 9 |
| Data Warehousing Specialists (15-1243.01) | https://www.onetonline.org/link/summary/15-1243.01 | 7 |
| Data Scientists (15-2051.00) | https://www.onetonline.org/link/summary/15-2051.00 | 7 |
| Business Intelligence Analysts (15-2051.01) | https://www.onetonline.org/link/summary/15-2051.01 | 8 |
| Management Analysts (13-1111.00) | https://www.onetonline.org/link/summary/13-1111.00 | 10 |
| Computer Systems Analysts (15-1211.00) | https://www.onetonline.org/link/summary/15-1211.00 | 10 |
| Web and Digital Interface Designers (15-1255.00) | https://www.onetonline.org/link/summary/15-1255.00 | 9 |
| Market Research Analysts (13-1161.00) | https://www.onetonline.org/link/summary/13-1161.00 | 8 |
| Financial and Investment Analysts (13-2051.00) | https://www.onetonline.org/link/summary/13-2051.00 | 5 |
| Software QA Analysts and Testers (15-1253.00) | https://www.onetonline.org/link/summary/15-1253.00 | 10 |
| Project Management Specialists (13-1082.00) | https://www.onetonline.org/link/summary/13-1082.00 | 8 |
| Sales Engineers (41-9031.00) | https://www.onetonline.org/link/summary/41-9031.00 | 8 |
| Computer Systems Engineers/Architects (15-1299.08) | https://www.onetonline.org/link/summary/15-1299.08 | 10 |
| Compensation and Job Analysis Specialists (13-1141.00) | https://www.onetonline.org/link/summary/13-1141.00 | 8 |
| **Total** | 15 fiches, ≈ 383 000 caractères | **≈ 130** |

**En quoi le corpus aide à comprendre ou interpréter le dataset (2 lignes) :**
Les 15 fiches couvrent les 53 intitulés de poste du dataset (chaque fiche indique les `Job Title` qu'elle décrit) : elles définissent ces métiers, leurs compétences attendues et leur niveau d'expérience. Elles permettent d'interpréter les colonnes `Job Title`, `Job Skills`, `Years of Experience` et de comparer les salaires des offres aux salaires médians de référence.

## Trois exemples de questions

| Branche | Question |
| --- | --- |
| Documentation | « Quelles tâches et quels logiciels O*NET associe-t-il au métier de Data Scientist ? Cite ta source. » |
| Analyse | « Quel est le salaire annuel minimum moyen par niveau de poste (`Job Position Level`), en ne gardant que les offres payées à l'année ? » |
| Visualisation | « Fais un dashboard qui compare les offres par intitulé de poste, type de contrat et taille d'entreprise, avec l'évolution du nombre d'offres par mois. » |

---
*Validation de l'enseignant :* ☐ validé · ☐ à revoir — commentaire :
