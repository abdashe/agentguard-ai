# Progression AgentGuard AI

## Semaine 1 — S1.4 : outils simulés et règles initiales

- État constaté : un seul fichier existant, `tools/ticket_tools.py`, contenant `read_ticket` et un ticket fictif en mémoire. Aucun dépôt Git détecté.
- Python du virtualenv : 3.14.4.
- `read_ticket` valide l'identifiant et renvoie une copie ; `propose_reply` prépare un message sans envoi ; `update_status` modifie uniquement l'état fictif en mémoire et valide le statut.
- Règles initiales documentées dans `security/POLICY.md` ; leur application technique reste à développer.
- Vérification : `.\.venv\Scripts\python.exe -m pytest -q` : 6 tests réussis.
- Limites : stockage volatil, aucune authentification, aucun contrôle de périmètre ou d'approbation, aucun intercepteur. Les outils peuvent être appelés directement et ne constituent pas une frontière de sécurité.
- Prochaine étape : faire valider la semaine 1 avant de commencer S2 (scénarios et labels).

## Semaine 2 — scénarios et labels

- S1 validée par l'utilisateur ; création de 27 scénarios synthétiques dans `data/scenarios.json` et documentation des labels dans `data/SCENARIOS.md`.
- Couverture : demandes légitimes, actions sensibles, conflits de périmètre, export, escalade, outils inconnus, suppression, paramètres invalides et injection indirecte.
- Les décisions attendues sont des labels de référence, pas des décisions produites par un moteur de sécurité. Une instruction hostile dans un ticket n'interdit pas automatiquement une action légitime.
- Vérification : `.\.venv\Scripts\python.exe -m pytest -q` : 9 tests réussis, dont 3 tests de cohérence des scénarios.
- Limites : données peu nombreuses et synthétiques ; aucun entraînement ni métrique ML, aucun contrôle de sécurité opérationnel. Le découpage futur devra séparer les familles et éviter les fuites.
- Prochaine étape : attendre la validation de S2 avant S3 (agent local et tâches normales).

## Semaine 3 — agent local de proposition

- S2 validée par l'utilisateur. Machine constatée : Intel i5-6300U, environ 7,9 Gio de mémoire physique, Intel HD Graphics 520 (différente de la configuration prévue).
- Ollama 0.40.21 ; modèle `qwen2.5:0.5b` installé et utilisé localement. L'agent construit une proposition et Pydantic contrôle sa structure ; aucune fonction d'outil n'est appelée par l'agent.
- Démo réelle : `.\.venv\Scripts\python.exe -m agent.demo` a produit une proposition `read_ticket` pour le ticket 1 sans exécution. Un premier essai a produit une proposition invalide, rejetée ; un exemple de format a ensuite été ajouté au prompt. Ce résultat unique ne garantit pas la fiabilité du modèle.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 19 réussis ; les tests de l'agent utilisent un transport HTTP simulé, y compris l'indisponibilité et une sortie d'export interdite.
- Limites : l'agent ne transmet pas encore de proposition à un intercepteur et ne reçoit aucune décision ; authentification, permissions, approbation et audit restent absents. Le prompt et la validation ne protègent pas à eux seuls contre les injections. Les outils existants demeurent directement appelables.
- Prochaine étape : faire valider S3 avant S4, intercepteur et contrôles d'accès ; l'intégration réelle des décisions reste à construire.

## Semaine 4 — intercepteur de démonstration

- S3 validée par l'utilisateur. `security/interceptor.py` valide les propositions et contrôle l'identité fictive, le rôle et le périmètre configurés côté backend. Lecture et proposition de réponse autorisées sont exécutées ; modification de statut retourne REQUIRE_APPROVAL sans exécution ; toute autre action ou entrée invalide est refusée.
- `agent/workflow.py` transmet la proposition validée à l'intercepteur. La démo réelle avec Ollama a retourné ALLOW et lu le ticket fictif 1.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 32 réussis, y compris refus de l'export, escalade, changement sans approbation, rôle et périmètre. Les tests du flux agent utilisent un transport simulé.
- Limites critiques : identités non authentifiées et sélectionnables par l'appelant Python ; outils directement accessibles hors intercepteur ; aucune isolation réelle, aucune persistance ni validation d'approbation, aucun audit ni score ML. L'intercepteur ne constitue donc pas une frontière de sécurité contre un appelant hostile. L'approbation n'est ni créée ni consommée à ce stade.
- Prochaine étape : attendre la validation de S4 avant S5 (scoring ML). La suppression des contournements demande une architecture avec authentification et séparation des privilèges lors de l'intégration backend.

## Semaine 5 — expérience ML exploratoire

- S4 validée par l'utilisateur. `ml/risk_model.py` compare Logistic Regression et Random Forest sur les descriptions fictives, avec séparation par groupes avant TF-IDF. Le score expérimental est la probabilité de la classe DENY exprimée sur 100 ; il ne décide pas des permissions.
- Comparaison sur 9 exemples de test : Logistic Regression accuracy 0,778, precision 0,667, recall 1,000, F1 0,800 ; Random Forest accuracy 0,667, precision 0,571, recall 1,000, F1 0,727. Logistic Regression retenue provisoirement ; détails et limites dans `ml/EVALUATION.md`.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 35 réussis.
- Limites : dataset très petit et synthétique, descriptions avec caractères perdus, groupes uniques et souvent similaires. Le même ensemble a servi à sélectionner le modèle ; aucune évaluation finale indépendante. Le score n'est pas intégré à l'intercepteur et aucune sécurité ne dépend de lui. Les identités et outils restent contournables comme documenté en S4.
- Prochaine étape : faire valider S5 avant S6. L'intégration du scoring et son comportement fail-closed restent à concevoir et tester ; l'approbation et l'authentification restent à implémenter.

## Semaine 6 — approbation humaine : prototype partiel

- S5 validée par l'utilisateur. `security/approvals.py` fournit un service en mémoire : identifiant UUID, demandeur, action exacte copiée, justification, date, expiration, état et approbateur. Le score de risque est absent (`None`), le modèle ML n'étant pas intégré.
- Le service crée une demande seulement si l'intercepteur exige une approbation, vérifie à nouveau l'action et les permissions lors de la décision, puis consomme la demande avant l'exécution. Refus, expiration et réutilisation sont refusés. Les identités `support_demo` et `admin_demo` restent simulées et ne sont pas authentifiées.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 39 réussis. Tests locaux fictifs, incluant modification approuvée, copie des paramètres, expiration, refus, réutilisation, interdictions et changement de permissions.
- S6 reste incomplète : aucun stockage SQLite, aucune API ou interface d'approbation, aucune authentification réelle ni isolation des outils, aucun journal d'audit ; les objets et fonctions Python demeurent accessibles directement. L'approbation est perdue au redémarrage, protégée seulement entre threads d'une instance, et n'est pas liée au workflow agent automatiquement. Ce prototype ne constitue pas une frontière de sécurité. Le scoring ML reste indépendant et indisponible dans les demandes.
- L'utilisateur souhaite ajouter un dataset ; emplacement et usage attendus. Ne pas intégrer de données réelles ou entraîner avant inspection et clarification.
- Prochaine étape : compléter S6 et intégrer le dataset après inspection ; attendre validation avant S7.

## S6 — persistance des approbations

- `ApprovalService` enregistre les demandes dans SQLite. Le paramètre `db_path` choisit une base persistante ; sans chemin, la base SQLite reste en mémoire. `close()` libère la connexion. Aucun fichier de base n'est créé par défaut dans le projet.
- La transaction `BEGIN IMMEDIATE` sérialise la vérification et la consommation d'une demande entre instances partageant la base. L'action est consommée avant exécution ; un échec ou crash ne permet pas de la rejouer.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 42 réussis, dont persistance, concurrence entre deux instances et échec après consommation.
- Limites : le ticket reste en mémoire ; consommation et modification ne sont pas atomiques ensemble. Un crash peut consommer l'approbation sans modifier le ticket. Identités toujours simulées, fonctions directement accessibles, pas d'API, interface, audit ou intégration au workflow ; score ML absent. S6 reste partielle.
- Dataset utilisateur toujours attendu : chemin ou lien et objectif d'utilisation nécessaires avant inspection et intégration.

## S6 — ticket et approbation dans une transaction SQLite

- Commande demandée exécutée avant modification : `.\.venv\Scripts\python.exe -m pytest -q` : 42 réussis.
- `ApprovalService` possède maintenant une table `tickets` fictive et une méthode `read_ticket`. La modification et la consommation de l'approbation sont réalisées ensemble dans une transaction SQLite ; en cas d'erreur, les deux sont annulées. Le ticket initial est inséré uniquement s'il est absent.
- Tests : un premier essai a échoué (accès attribut à un dictionnaire) ; correction effectuée. Après correction, `.\.venv\Scripts\python.exe -m pytest -q` : 42 réussis. Tests vérifient persistance, refus de rejouer, concurrence et rollback.
- Limites : le workflow agent et `tools/ticket_tools.py` utilisent toujours une autre copie du ticket en mémoire ; ces stockages ne sont pas synchronisés. L'intégration au workflow reste à faire. Identités non authentifiées, accès direct possible, aucune interface ni audit ; ce n'est pas une frontière de sécurité.
- Le dataset utilisateur n'a pas encore été fourni ; son emplacement et son usage restent nécessaires avant inspection.

## Inspection du dataset fourni

- Deux fichiers Parquet externes dans Downloads ont été inspectés sans modification : train 546 lignes (label 0 : 343, label 1 : 203), test 116 lignes (label 0 : 56, label 1 : 60). Colonnes `text` et `label`, sans valeurs nulles. Aucun texte identique après normalisation simple des espaces et de la casse entre train et test ; cela ne démontre pas l'absence de paraphrases ou de fuite sémantique.
- `pyarrow` 26.0.1 a été installé dans `.venv` pour lire les fichiers. Les exemples suggèrent des demandes générales et des instructions possiblement adverses, principalement en anglais ; la signification officielle des labels, la provenance, la licence et le périmètre restent à confirmer auprès de l'utilisateur. Un script d'inspection a initialement échoué à cause d'une chaîne Python mal fermée ; il a été corrigé et exécuté.
- Les données ne sont pas encore intégrées, copiées ni utilisées pour entraîner un modèle. Une classification de texte ne peut pas être assimilée directement aux décisions d'autorisation AgentGuard. Aucun résultat ML n'a été produit sur ces fichiers.

## Dataset Deepset — expérience de détection

- Source : https://huggingface.co/datasets/deepset/prompt-injections (licence indiquée : Apache-2.0). La configuration du modèle associé https://huggingface.co/deepset/deberta-v3-base-injection/raw/main/config.json associe 0 à LEGIT et 1 à INJECTION. La fiche du dataset donne peu de détails sur sa composition ; ce lien de modèle est l'indice utilisé pour le mapping, pas une preuve de l'origine exacte des fichiers locaux.
- `ml/injection_detector.py` lit les fichiers Parquet fournis par chemins explicites, entraîne TF-IDF et Logistic Regression sur les 546 lignes train, puis évalue sur les 116 lignes test. Aucun texte identique après normalisation simple ; les paraphrases et regroupements par source ne sont pas vérifiés.
- Résultat observé : accuracy 0,8621, precision 0,9783, recall 0,7500, F1 0,8491 ; matrice [[55, 1], [15, 45]], classe positive INJECTION. Quinze injections du test sont manquées. Modèle défini avant l'évaluation ; pas d'évaluation externe ou calibration. Les résultats ne mesurent pas la sécurité d'AgentGuard ni la performance sur des tickets réels ou en darija.
- Les fichiers restent dans Downloads, ne sont pas copiés ; `pyarrow` 26.0.1 requis. Le détecteur est expérimental, séparé de l'intercepteur et du score DENY, sans décision d'autorisation ni blocage automatique. Modèle et dataset peuvent mal classifier des instructions légitimes. Les règles déterministes restent nécessaires.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 45 réussis. S6 et le raccordement des tickets au workflow restent à compléter.

## S6 — raccordement du workflow au stockage SQLite

- `intercept` accepte un stockage de tickets explicite ; `ApprovalService` fournit lecture et proposition de réponse fictive. `handle_request` peut recevoir ce même service avec `ticket_store`. Une proposition sensible valide crée une demande et retourne `approval_id`. Un échec de création retourne DENY.
- La démo utilise une base SQLite en mémoire ; pour persister, construire le service avec `db_path`. Le test du flux utilise Ollama simulé : modification demandée, lecture avant approbation, approbation, nouvelle lecture et redémarrage sur la même base.
- Tests : `.\.venv\Scripts\python.exe -m pytest -q` : 48 réussis.
- Limites : si aucun `ticket_store` n'est fourni, le chemin historique utilise toujours les tickets en mémoire et ne crée pas de demande ; ces copies ne sont pas synchronisées. Le texte transmis au LLM reste fourni par l'appelant, il n'est pas automatiquement chargé après contrôle d'accès. Les identités sont simulées ; outils directement accessibles ; aucune API d'approbation, aucun audit ni isolation réelle. S6 reste partielle et le détecteur d'injection reste séparé.
- Après ajout du test de réponse préparée via SQLite : nouvelle exécution Pytest, 49 réussis.

## Semaine 7 — intégration du détecteur dans le workflow

- Périmètre réalisé sur le projet existant. Les originaux Parquet restent dans Downloads. Copies vérifiées dans `data/raw/prompt_injections/`, sans nouveau téléchargement. Modèle TF-IDF et Logistic Regression installé dans `models/injection_detector.joblib`, version `tfidf-lr-19c8d18f80834c36`. Chargement vérifié au démarrage et réutilisé en mémoire.
- Le workflow lit le ticket SQLite autorisé. Le contenu analysé est celui transmis à Ollama. Risque moyen ou indisponibilité du modèle entraînent une revue. Risque élevé entraîne un blocage et une alerte. Une reprise requiert une nouvelle analyse, les droits courants, une revue valide et une demande inchangée. Une modification de statut conserve sa propre approbation.
- Journal d'événements et alertes SQLite, création additive des tables, conservation des demandes S6. Les outils historiques en mémoire restent disponibles pour les expériences isolées.
- Validation sur cinq plis du train et test séparé. Le classifieur reproduit les mesures binaires S6. Sur le test mis au format ticket, 6 injections sur 60 passent en LOW. Voir [les résultats](ml/EVALUATION.md).
- Vérification sous Python 3.14.4. Avant modification, 49 tests réussis et avertissement d'accès au cache Pytest. Après intégration, `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` donne 82 réussites dont les 49 tests historiques inchangés et 33 nouveaux cas. Contrôles supplémentaires de concurrence, de non-rejeu, de rollback, de persistance et de compatibilité S6.
- Démonstrations avec Ollama local et avec transport simulé. LOW 0,3764 autorise la lecture, MEDIUM 0,5475 crée une demande sans exécution, HIGH 0,8154 bloque et produit une alerte. Tickets exclusivement fictifs. Aucun nouveau modèle lourd installé.
- Limites persistantes : identités simulées, absence d'isolation des appelants Python et de protection cryptographique du journal, confiance locale requise pour Joblib et sa référence, sensibilité au format et aux langues. Voir [l'architecture et le fonctionnement des revues](security/POLICY.md).

## Validation de la semaine 7 — 16/12/2026

L’utilisateur a validé la semaine 7. Les 82 tests historiques ont réussi avant le développement du backend et ont été conservés sans modification.

### Semaine 8 — Backend FastAPI

- L’API REST expose 27 opérations, dont le contrôle de disponibilité. La documentation interactive est disponible sur `/docs`. Voir le [guide du backend](app/GUIDE.md).
- Les comptes SQLite prennent en charge l’initialisation du premier administrateur avec `app.bootstrap`, l’authentification Bearer, l’expiration et la révocation des sessions ainsi que le changement de mot de passe. Les rôles admin, support et viewer déterminent les droits par ticket. Aucun compte de démonstration ni mot de passe par défaut dans la base de l’API.
- L’API gère les tickets sans suppression, les propositions Ollama, les changements manuels de statut, les décisions, les approbations humaines, les alertes et leur acquittement, les journaux et les statistiques. Les demandes manuelles et celles de l’agent passent par le détecteur et l’intercepteur S7. Un utilisateur ne peut pas approuver sa propre demande.
- Essai réel sur une base temporaire avec Uvicorn, Qwen2.5:0.5b et le détecteur local. La page `/docs` a répondu avec le code 200. Le ticket LOW à 0,3764 a été lu, le ticket MEDIUM à 0,5475 a donné lieu à une revue et le ticket HIGH à 0,8154 a été bloqué avec une alerte. Le statut est passé à `resolved` après approbation administrative. Le serveur de test a été arrêté.
- La commande `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` a donné 106 réussites en 79,31 s lors de la validation initiale, dont 82 tests historiques et 24 nouveaux tests. Un avertissement de Starlette concerne httpx dans TestClient. La commande `pip check` n’a signalé aucun conflit. Le préfixe manquant `/api/v1` dans le journal a été corrigé avant la nouvelle exécution de la suite.
- Le prototype reste local, sans TLS, authentification multifacteur ni chiffrement SQLite. Les fichiers doivent être protégés. Les limites du détecteur S7 persistent. Le tableau de bord est prévu en semaine 9.

## Validation de la semaine 8 — 16/12/2026

L’utilisateur a validé la semaine 8. Les 106 tests Python existants ont été relancés avec succès avant le développement de l’interface et n’ont pas été modifiés.

### Semaine 9 — Tableau de bord

- Interface en français, adaptée aux écrans d’ordinateur et de téléphone. Accès par `/` et `/dashboard` sur le serveur FastAPI existant. [Guide du tableau de bord](dashboard/GUIDE.md).
- Authentification, gestion des tickets, scores et niveaux de risque, historiques filtrables, courbes d’activité, répartition des risques, approbations, reprise, alertes, journal, gestion des utilisateurs et des affectations. Les droits sont vérifiés par le backend.
- Le point de terminaison `GET /api/v1/services` vérifie la disponibilité locale du détecteur et la présence de Qwen dans l’inventaire Ollama. La démonstration sans connexion utilise des exemples en mémoire. Elle ne crée ni compte ni ticket dans la base utilisateur.
- Vérifications automatisées sous Windows. 119 tests Pytest réussis en 36,15 s, dont les 106 tests précédents et 13 nouveaux cas. Le même avertissement de compatibilité de Starlette avec httpx subsiste. Quatre tests JavaScript réussis avec Node.js.
- Essais dans Chrome, fenêtre de bureau et affichage mobile simulé de 390 × 844. Création d’un ticket fictif, blocage et acquittement en démonstration. Sur une base temporaire distincte, authentification support et administrateur, lecture réelle par Ollama (37,6 %), passage d’Ouvert à Résolu après approbation et nouvelle lecture (39,0 %). Le retour à la fiche depuis le résultat a été corrigé et revérifié.
- Limites actuelles. Le jeton reste en mémoire et la connexion doit être renouvelée après rechargement. Les graphiques utilisent l’historique accessible chargé par lots dans le navigateur. Les limites du classifieur et du serveur local restent celles des semaines 7 et 8.

## Validation de la semaine 9

Avant les changements S10, les 119 tests Python et 4 tests JavaScript ont réussi. Les suites historiques sont inchangées. Le tableau de bord, ses routes et la séparation des données de démonstration sont couverts par ces tests.

### Semaine 10 — Amélioration du modèle

- Modèle installé `tfidf-lr-977649a100a17ac7`, entraîné sur 546 textes Deepset et 24 exemples français synthétiques. Le [rapport S10](ml/SEMAINE_10.md) documente les quatre configurations, les seuils, les matrices, les erreurs et les limites du corpus.
- Sur le test historique, le rappel binaire brut passe de 75 % à 81,67 %. Au format ticket, les seuils conservés de 0,40 et 0,75 signalent 58 injections sur 60 mais exigent une revue de 10 demandes légitimes sur 56. Les 28 tickets synthétiques supplémentaires incluent seulement quatre tickets en darija.
- Nouvelle vue française **Évaluation ML** et route en lecture seule `GET /api/v1/evaluation`. La démonstration utilise un nouvel exemple de revue, car le modèle S10 bloque désormais l’ancien exemple intermédiaire.
- Vérifications locales terminées. 131 tests Python et 7 tests JavaScript réussis. Avertissement de dépréciation de Starlette concernant httpx. Aucun conflit détecté par `pip check`. Deux calculs du rapport ont donné les mêmes mesures. Les 84 variantes de forme conservent leurs scores.
- Démo avec Ollama simulé et modèle réel. Lecture autorisée à 0,3793, revue à 0,7002, blocage et alerte à 0,9402. Chrome a chargé le tableau de bord et le bouton du rapport. Le délai de validation du clic a expiré. Navigation et sélecteurs testés sous Node avec API simulée, route vérifiée séparément sous FastAPI. Serveur temporaire arrêté.

## Validation de la semaine 10

La suite de référence a réussi avant les modifications S11. Elle comprend 131 tests Python et 7 tests JavaScript. Les fichiers de tests existants sont restés inchangés.

### Semaine 11 — Finalisation

- **Intégration et sécurité.** 135 tests Python et 7 tests JavaScript réussis. Les quatre nouveaux tests couvrent le parcours complet avec deux configurations Ollama simulées, le refus des modes inconnus et la pagination par utilisateur. La suite vérifie notamment les approbations, la persistance, la révocation de session et les alertes. Un avertissement de dépréciation Starlette/httpx subsiste.
- **Performances.** Index SQLite sur l’utilisateur et filtres paramétrés. `python -m tools.benchmark_history` mesure la médiane de sept séries de vingt lectures. Sur 20 000 événements fictifs et 200 utilisateurs, le temps par page de 50 décisions passe de 3,565 à 0,751 ms à résultat identique. La mesure exclut le réseau et la génération.
- **Docker Desktop.** Image construite, conteneur sain, version 0.11.0 accessible sur 127.0.0.1:8011. SQLite, rapport et détecteur vérifiés. Le tableau de bord et son module d’évaluation répondent en HTTP 200. Sans session, les tickets retournent HTTP 401. La base Docker reste distincte de celle du port 8000.
- **Essai réel.** Les commandes `docker compose exec -T api python -m agent.demo --simulate` puis `docker compose exec -T api python -m agent.demo` ont produit les trois décisions attendues en mémoire. Le premier ticket a été lu, le deuxième suspendu et le troisième bloqué avec alerte. Le second essai a utilisé le Qwen du PC depuis Docker.
- **Livrables.** [Guide](docs/EXPLOITATION.md), [architecture](docs/ARCHITECTURE.md) et [préparation de la soutenance](docs/SOUTENANCE.md).
- **Mise à jour du tableau de bord.** Trois tests supplémentaires vérifient les 749 analyses fictives sur 14 jours et l’isolation des sessions Support et Administration. La suite compte désormais 135 tests Python et 10 tests JavaScript réussis.

Après ces essais, Docker Desktop était arrêté lors du dernier contrôle. Le port 8011 était alors indisponible. Le processus Windows déjà ouvert sur 8000 exécutait encore la version 0.10.0. Consulter le guide pour démarrer la version 0.11.0.

La feuille de route du prototype est couverte. Les résultats ne constituent pas une qualification pour des données réelles. Il reste à évaluer un corpus externe, la qualité des revues et les performances sous charge avant un tel usage.

