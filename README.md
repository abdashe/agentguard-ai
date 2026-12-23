# AgentGuard AI

## Semaine 11 — Finalisation

[Lancement Windows et Docker Desktop](docs/EXPLOITATION.md) • [Architecture finale](docs/ARCHITECTURE.md) • [Soutenance](docs/SOUTENANCE.md)

Windows utilise le port 8000. Docker Desktop publie le port 8011 avec une base distincte. Le détecteur fonctionne localement et le modèle Qwen reste sur le PC.

La vue [Analyses fictives](dashboard/GUIDE.md#analyses-fictives) présente 749 exemples sur 14 jours, en lecture seule, sans modifier l’historique SQLite. Le [bilan des vérifications](PROGRESS.md) recense les 145 tests et les essais Docker.

## Semaine 10 — Évaluation du détecteur

Ouvrez **Sécurité → Évaluation ML** dans le tableau de bord, avec ou sans compte. Comparez les matrices de confusion de deux générations du détecteur sur le test Deepset et sur 28 tickets fictifs. Les sélecteurs modifient uniquement l’affichage.

Le rappel binaire sur texte brut passe de 75 % à 81,67 %. Sur les 60 injections du test au format ticket, 41 nécessitent une revue et 17 sont bloquées. Consultez [les résultats et les limites de la semaine 10](ml/SEMAINE_10.md).

```powershell
# Recalculer les mesures sans modifier le modèle
.\.venv\Scripts\python.exe -m ml.benchmark
# Vérifier le projet
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
node --test tests/dashboard.test.mjs tests/evaluation.test.mjs
```

## Semaine 9 — Tableau de bord

[Ouvrir le tableau de bord](http://127.0.0.1:8000/dashboard) · [Guide de l’interface](dashboard/GUIDE.md)

La page initiale présente une simulation locale clairement identifiée. Sélectionnez **Se connecter** pour accéder aux données SQLite avec votre compte. L’interface française regroupe les tickets, les scores, les courbes d’activité, les décisions, les approbations et les états d’Ollama et du détecteur. Les administrateurs disposent également des alertes, du journal et de la gestion des utilisateurs.

## Démarrage de l’API et du tableau de bord

L’API utilise les comptes SQLite, les permissions par ticket, le détecteur d’injection, l’intercepteur et les approbations humaines. Le [guide du backend](app/GUIDE.md) détaille les routes et le parcours de validation dans Swagger.

```powershell
# À la première utilisation uniquement, créer le compte administrateur
.\.venv\Scripts\python.exe -m app.bootstrap
# Démarrer le serveur local
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Pour tester directement l’API, ouvrez [Swagger UI](http://127.0.0.1:8000/docs), exécutez `POST /api/v1/auth/login` et collez la valeur de `access_token` dans **Authorize**. Aucun mot de passe par défaut n’est configuré. Les versions des dépendances figurent dans [requirements.txt](requirements.txt).

## Démonstration historique S7

Prototype académique local sous Windows, semaine 7. Le workflow vérifie le périmètre, lit le ticket dans SQLite et analyse son contenu avant de contacter Ollama. Les changements de statut exigent une approbation distincte. Les identités restent fictives. Réserver ce prototype aux données de démonstration.

## Exécution PowerShell

Depuis la racine du projet, avec le virtualenv Python 3.14 existant et les seuils par défaut, lancer les commandes suivantes.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m agent.demo --simulate
ollama list
.\.venv\Scripts\python.exe -m agent.demo
```

La simulation remplace uniquement le transport HTTP. Les deux démonstrations utilisent le pipeline Joblib local et trois bases SQLite isolées en mémoire, une par exemple fictif. Chaque exemple affiche le ticket, le score, la décision, l'outil proposé et exécuté le cas échéant, les alertes et les identifiants d'événements. Le code de sortie vaut 0 si les décisions successives sont ALLOW, REQUIRE_APPROVAL et BLOCK.

La démo réelle attend Ollama sur `127.0.0.1:11434` avec `qwen2.5:0.5b` déjà installé. Si le serveur est arrêté, lancer `ollama serve` dans un terminal séparé. Une réponse invalide de Qwen peut entraîner DENY. Le test avec `-p no:cacheprovider` évite l'écriture dans le cache Pytest local.

## Modèle et seuils

Le modèle est fourni dans `models/injection_detector.joblib`. La vérification utilise `ml/trusted_model.sha256`. Préserver séparément les droits d'écriture sur le code, la référence de confiance et le modèle. Éviter tout fichier Joblib de provenance inconnue. Versions vérifiées dans le virtualenv existant : Python 3.14.4, scikit-learn 1.9.1, Joblib 1.6.0, PyArrow 26.0.1. Le projet utilise aussi httpx, Pydantic et Pytest.

```powershell
# Reproduire les mesures sans modifier le modèle installé
.\.venv\Scripts\python.exe -m ml.injection_detector
# Facultatif, après vérification des Parquet et de data/support_train.csv
.\.venv\Scripts\python.exe -m ml.injection_detector --save
# Actualiser le rapport après remplacement du modèle
.\.venv\Scripts\python.exe -m ml.benchmark --export
```

Les fichiers `train.parquet` et `test.parquet` sont dans `data/raw/prompt_injections/`. Les options historiques `--train` et `--test` restent utilisables pour évaluer d'autres chemins. La sauvegarde est réservée aux fichiers par défaut. Relancer le processus après remplacement du modèle. Aucun entraînement n'a lieu pendant le traitement des demandes.

Les variables d'environnement sont lues au démarrage. Exemple avec les valeurs par défaut :

```powershell
$env:AGENTGUARD_MEDIUM = '0.40'
$env:AGENTGUARD_HIGH = '0.75'
.\.venv\Scripts\python.exe -m ml.injection_detector
```

Les seuils sont provisoires. Sur les 60 injections du test présentées comme des tickets, deux passent en LOW. Dix des 56 demandes légitimes passent en revue. Le score seul ne suffit pas à sécuriser l'agent.

## Références du projet

- [Architecture, fonctions et reprise d'une revue](security/POLICY.md)
- [Mesures de validation, test et limites](ml/EVALUATION.md)
- [Avancement et feuille de route](PROGRESS.md)
- [Les 27 scénarios historiques](data/SCENARIOS.md)

L'expérience S5 reste disponible avec `.\.venv\Scripts\python.exe -m ml.risk_model`. Son score DENY sur 100 est indépendant du détecteur d'injection S7.

