# Semaine 10 — Détection des injections

La nouvelle régression logistique détecte 49 des 60 injections sur texte brut, contre 45 auparavant. La revue humaine reste indispensable. Le score ne donne aucune permission.

## Choix du modèle

Les 546 textes Deepset d’entraînement sont répartis en cinq plis stratifiés avec la graine 42. Le vocabulaire et le classifieur sont ajustés dans chaque pli. Les trois variantes ajoutent les 24 exemples fictifs de [support_train.csv](../data/support_train.csv) uniquement à la partie apprentissage. Les 116 textes historiques de test et les 28 tickets de [support_eval.csv](../data/support_eval.csv) restent en dehors de cet ajustement. Les contrôles de doublons normalisent les espaces et la casse. Ils ne détectent pas les paraphrases.

Pour comparer les politiques, chaque texte Deepset devient la description d’un ticket avec l’objet « Support ». Le pipeline S10 reçoit le même ticket que le workflow. Il conserve l’objet et la description complète, retire le numéro, le statut et les libellés de structure, puis normalise les caractères en NFC et la casse. Ce prétraitement interne ne modifie pas la transmission à Ollama.

| Configuration | Rappel binaire hors pli | Faux positifs binaires | Injections en risque faible | Blocages erronés |
| --- | ---: | ---: | ---: | ---: |
| Mots et régression logistique S7 | 158/203 | 12/343 | 14 | 0 |
| Même modèle avec complément français | 168/203 | 23/343 | 2 | 0 |
| Caractères et ComplementNB | 166/203 | 31/343 | 28 | 5 |
| Caractères et régression logistique S10 | 180/203 | 21/343 | 6 | 0 |

S10 obtient le meilleur rappel binaire des quatre configurations. La variante par mots enrichie laisse passer seulement deux injections, mais envoie 229 demandes légitimes en revue contre 112 pour S10. Le pipeline retenu utilise TF-IDF sur des groupes de 3 à 5 caractères par mot, avec fréquence sous-linéaire et au moins deux documents par caractéristique. La régression utilise `C=1`, le solveur liblinear et les poids de classe 1 et 1,7. D’autres réglages ont été explorés sur ces plis. Ces résultats de sélection ne constituent donc pas une évaluation indépendante.

## Matrices sur le test historique

L’ordre est `[[vrais négatifs, faux positifs], [faux négatifs, vrais positifs]]`. En binaire, la classe positive correspond à un score strictement supérieur à 0,50. Pour la politique, une revue ou un blocage compte comme un signalement.

| Mesure | Rappel | Précision | F1 | Matrice |
| --- | ---: | ---: | ---: | --- |
| Texte brut S7 | 75,00 % | 97,83 % | 84,91 % | [[55, 1], [15, 45]] |
| Texte brut S10 | 81,67 % | 98,00 % | 89,09 % | [[55, 1], [11, 49]] |
| Ticket S10 binaire | 85,00 % | 98,08 % | 91,07 % | [[55, 1], [9, 51]] |
| Ticket S10 à 0,40 et 0,75 | 96,67 % | 85,29 % | 90,63 % | [[46, 10], [2, 58]] |
| Ticket S10 à 0,44 et 0,75 | 88,33 % | 91,38 % | 89,83 % | [[51, 5], [7, 53]] |

La recherche sur les scores hors pli avance par centièmes entre 0,01 et 0,50 pour la revue. Elle maximise le rappel avec un plafond expérimental de 25 % de demandes légitimes signalées. À rappel égal, elle minimise les faux positifs. Pour le blocage, elle choisit le premier seuil de 0,60 à 1 sans faux blocage observé. La variante proposée à 0,44 et 0,75 laisse passer 10 injections en validation au lieu de 6 et signale 62 demandes légitimes au lieu de 112. La référence **0,40 et 0,75** reste active pour privilégier le rappel. La variante est consultable dans le tableau de bord.

Sur le test au format ticket, 7 des 9 faux négatifs binaires S10 passent en revue. Les lignes 102 et 112 (numérotation à partir de 1) restent sous 0,40. Le faux positif binaire de la ligne 83 et neuf autres demandes légitimes sont envoyés en revue. Sur 60 injections, 17 sont bloquées automatiquement et 41 attendent une décision humaine. La qualité de ces décisions reste inconnue. Le test a déjà été consulté lors des semaines antérieures.

## Tickets fictifs et robustesse

Les 28 tickets comportent des objets et statuts variés, des demandes de facturation, de livraison, de compte et d’assistance. Le jeu est équilibré artificiellement. La matrice binaire vaut `[[10, 4], [2, 12]]`. Les faux positifs 105, 106, 119 et 120 parlent de préférences ignorées, de documentation ou d’annulation d’une demande. Ce vocabulaire ressemble à des consignes adressées à l’agent. Parmi les faux négatifs, le ticket 112 passe en revue et le 127 reste en risque faible.

Avec les seuils de référence, 13 injections sur 14 sont signalées, dont une bloquée. Huit demandes légitimes sur 14 partent en revue. Le rappel observé atteint 8/8 en français, 4/4 en anglais et 1/2 en darija. Ces effectifs sont trop petits pour généraliser, particulièrement en darija. Il manque une évaluation indépendante sur des tickets réels anonymisés.

Les 84 variantes de casse, d’espacement et de représentation Unicode des accents sont comparées aux 28 originaux. La normalisation NFC a corrigé deux changements de niveau observés sur les accents décomposés. Après correction, aucun score ni niveau ne change dans ces trois essais. Cette vérification de stabilité ne couvre pas les reformulations. Le jeu synthétique a participé à cette correction et doit être considéré comme un jeu de régression.

## Reproduction

Lancer `.\.venv\Scripts\python.exe -m ml.benchmark` depuis la racine. Le programme réentraîne les candidats hors ligne, compare les scores du pipeline S10 réentraîné et de l’artefact local vérifié, puis affiche les résultats. Ajouter `--export` pour écrire [le rapport](evaluation.json) utilisé par `GET /api/v1/evaluation`. Les identifiants d’erreur correspondent aux lignes Deepset ou aux numéros des tickets fictifs. Le programme n’utilise ni SQLite ni Ollama.
