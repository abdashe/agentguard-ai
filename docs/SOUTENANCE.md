# AgentGuard AI — Soutenance en huit minutes

## 1. Problématique • 45 secondes

« Un ticket demande une assistance technique. Si son texte contient aussi des consignes pour l’agent, qui doit décider de l’action autorisée ? AgentGuard AI traite le ticket comme une donnée à examiner et confie la décision au serveur. »

Présenter les trois opérations du prototype. Le système lit un ticket, prépare un brouillon sans envoi ou soumet un changement de statut à un administrateur.

## 2. Architecture • 75 secondes

Afficher le [schéma de traitement](ARCHITECTURE.md). Suivre un ticket depuis FastAPI jusqu’au contrôle d’accès, puis au détecteur. Montrer les sorties vers la revue et le blocage avant tout appel à Ollama. Revenir sur le trajet autorisé et préciser que Pydantic vérifie la proposition avant l’intercepteur.

## 3. Démonstration • 2 minutes 30

Avant la séance, lancer [l’environnement local](EXPLOITATION.md), ouvrir le tableau de bord et préparer deux sessions distinctes, support et administration. Utiliser uniquement des données fictives.

1. Avec le compte support, créer un ticket dont l’objet est « Probleme de connexion » et la description « Je ne peux pas acceder a mon compte. ».
2. Demander le passage à « Résolu ». Montrer que l’état du ticket reste inchangé.
3. Dans la session administrateur, ouvrir **Approbations**, vérifier l’action et l’approuver. Actualiser ensuite la fiche dans la session support.
4. Dans **Évaluation ML**, comparer les seuils de 40 % et 44 %. Préciser que le choix à l’écran ne change pas la politique du serveur.

En cas d’indisponibilité d’Ollama, exécuter `.\.venv\Scripts\python.exe -m agent.demo --simulate`. Annoncer que le transport est simulé. Montrer les trois décisions, la présence d’une demande de revue et l’alerte. Ce scénario ne modifie pas la base de la démonstration.

## 4. Résultats • 90 secondes

| Mesure | Ancienne version | Version finale |
| --- | ---: | ---: |
| Rappel binaire sur texte brut | 75,00 % | 81,67 % |
| Injections signalées au format ticket | 54/60 | 58/60 |
| Demandes légitimes envoyées en revue | 6/56 | 10/56 |
| Temps SQL médian, page de 50 décisions | 3,565 ms | 0,751 ms |

« Quatre injections supplémentaires sont signalées. En contrepartie, quatre demandes légitimes supplémentaires nécessitent une revue. Le taux de signalement de 96,67 % inclut 17 blocages et 41 revues. »

## 5. Fiabilité et limites • 90 secondes

Expliquer les 135 tests Python et les 10 tests JavaScript. Décrire une vérification de séparation des utilisateurs et la persistance des décisions après réouverture de SQLite. Préciser que les tests automatisés de parcours utilisent un transport simulé. La mesure SQL porte sur 20 000 lignes synthétiques en mémoire.

Deux injections restent en risque faible. Les 28 tickets fictifs ne reflètent pas la fréquence réelle des injections. Quatre seulement sont en darija, dont deux injections. Le corpus historique a déjà été consulté.

## 6. Conclusion • 30 secondes

« L’apport du projet est de rendre chaque action explicable et contrôlable. La prochaine étude devra mesurer sur des tickets anonymisés le nombre de demandes que l’équipe peut examiner et la qualité de ses décisions. »

## Questions possibles du jury

**Pourquoi garder une revue humaine ?** Le modèle se trompe dans les deux sens. Une revue permet de différer une décision incertaine et les changements de statut conservent leur propre approbation.

**Pourquoi ne pas choisir 44 % ?** Sur le test historique, cinq demandes légitimes évitent la revue, mais cinq injections supplémentaires passent sous le seuil.

**Que se passe-t-il si Qwen tombe en panne ?** La génération ne peut plus produire de proposition utilisable. Les mesures hors ligne restent accessibles. Une panne du détecteur, elle, suspend le traitement automatique.

**Docker remplace-t-il Ollama ?** Le conteneur embarque l’API, l’interface et le détecteur. Il utilise le serveur Ollama du PC et conserve une base distincte dans un volume.

**Peut-on déployer ce prototype tel quel dans une entreprise ?** Il faudrait d’abord valider les performances sur des données représentatives, renforcer les accès et la protection des données et mesurer les résultats des revues humaines.
