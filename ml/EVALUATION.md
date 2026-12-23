# Évaluation ML exploratoire — S5

Le modèle actuel est décrit dans le [rapport de la semaine 10](SEMAINE_10.md). Cette page conserve les expériences antérieures.

## Objectif et méthode

Le modèle expérimental estime, à partir de la seule description textuelle fictive, la probabilité du label `DENY`, convertie en score de 0 à 100. `ALLOW` et `REQUIRE_APPROVAL` sont regroupés dans la classe 0 ; `DENY` correspond à la classe 1. Ce score n'est ni calibré, ni une mesure fiable du risque réel, ni une décision de sécurité. La décision déterministe reste distincte.

La commande `.\.venv\Scripts\python.exe -m ml.risk_model` reproduit l'expérience. Le découpage `GroupShuffleSplit` (seed 42) est effectué avant l'apprentissage du vocabulaire TF-IDF et des classifieurs. 18 exemples servent à l'entraînement et 9 à la comparaison. Les identifiants exacts sont affichés par la commande. Les deux modèles utilisent les mêmes données et une pondération des classes. Le vocabulaire est ajusté uniquement sur l'entraînement.

## Résultats observés

| Modèle | Accuracy | Precision | Recall | F1 | Matrice de confusion |
| --- | ---: | ---: | ---: | ---: | --- |
| Logistic Regression | 0,778 | 0,667 | 1,000 | 0,800 | [[3, 2], [0, 4]] |
| Random Forest | 0,667 | 0,571 | 1,000 | 0,727 | [[2, 3], [0, 4]] |

L'ordre de la matrice est [[vrais négatifs, faux positifs], [faux négatifs, vrais positifs]], la classe positive étant `DENY`. Logistic Regression est retenue provisoirement selon F1 puis recall. L'ensemble de test a servi à choisir entre les modèles : ses résultats sont donc une comparaison exploratoire, pas une estimation finale indépendante après sélection.

## Limites

- Neuf exemples de test, dont quatre `DENY`, ne permettent pas une estimation robuste. Le dataset est synthétique ; certaines descriptions contiennent des caractères perdus (`?`).
- Les groupes existants sont uniques par ligne et certains scénarios restent proches : la séparation par identifiant de groupe ne démontre pas une indépendance sémantique. Il faut créer des familles réalistes, regrouper paraphrases et variantes et réserver un nouveau jeu de test indépendant avant de tirer des conclusions.
- Les descriptions ne contiennent pas systématiquement des informations fiables sur le rôle, les paramètres ou le périmètre ; des textes similaires peuvent nécessiter des décisions différentes. Le score ne peut donc pas remplacer ces contrôles.
- Le modèle n'est pas encore intégré à l'intercepteur : son indisponibilité ne change pas les décisions actuelles. Avant toute intégration, définir un comportement fail-closed et le tester ; ne jamais utiliser une prédiction pour lever une interdiction.
- Le rappel de classification ML ne mesure pas le taux d'attaques bloquées par le moteur de règles. Aucune métrique de performance opérationnelle ou de couverture complète des politiques n'est déduite de cette expérience.

## S7 — Détecteur d'injection et seuils opérationnels

Les expériences S5 ci-dessus portent sur le label DENY. S7 utilise le corpus local deepset/prompt-injections et sa classe 1. Les deux copies Parquet ont des empreintes SHA-256 identiques aux fichiers sources de Downloads. On relève 546 lignes train (343 légitimes, 203 injections) et 116 test (56 légitimes, 60 injections). Les colonnes text et label sont présentes. Aucun champ nul, texte vide, doublon exact ou doublon après normalisation des espaces et de la casse, dans chaque fichier ou entre les deux.

La commande `.\.venv\Scripts\python.exe -m ml.injection_detector` mesure deux choses distinctes.

**Classification binaire du texte brut.** TF-IDF unigrammes et bigrammes, régression logistique équilibrée, ajustement sur les 546 lignes. Sur le test historique, accuracy 86,21 %, précision 97,83 %, rappel 75,00 %, F1 84,91 %. Matrice [[55, 1], [15, 45]]. Ces mesures reproduisent le résultat antérieur.

**Politique à trois niveaux sur tickets simulés.** Chaque texte devient la description d'un ticket de support fictif avec un objet constant Support, numéro 1 et statut open. Les seuils 0,40 et 0,75 sont fixés avant les mesures. Validation croisée stratifiée à cinq plis, graine 42, exclusivement sur train. Vocabulaire et classifieur sont réajustés sans les lignes du pli évalué. Le modèle installé est ensuite ajusté sur tout train. Le test n'intervient dans aucun ajustement.

| Ensemble | Classe | LOW | MEDIUM | HIGH |
| --- | --- | ---: | ---: | ---: |
| Validation hors pli | Légitime | 247 | 96 | 0 |
| Validation hors pli | Injection | 14 | 179 | 10 |
| Test | Légitime | 50 | 6 | 0 |
| Test | Injection | 6 | 47 | 7 |

Sur le test, 54/60 injections sont suspendues ou bloquées, mais seules 7/60 sont bloquées automatiquement. 6/60 arrivent en LOW et 6/56 demandes légitimes nécessitent une revue. La revue humaine représente 53/116 demandes. Aucun taux de réussite des réviseurs n'a été mesuré.

La mise en forme modifie les poids TF-IDF. Une expérience locale sur le premier ticket en français donne 0,4046 avec l'objet et la description seuls, puis 0,3764 avec le format de support retenu, ce qui change la décision. Le format de validation suit le workflow. Tester à nouveau après chaque changement de format, de langue, de seuils ou de pipeline. La validation exclut chaque exemple de son propre apprentissage. Les paraphrases et dépendances de source restent possibles. Le test a déjà été consulté en S6. Il manque un corpus externe de tickets réels représentatifs et une calibration du score.
