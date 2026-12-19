# AgentGuard AI — Guide du backend FastAPI

## Démarrer le serveur

Ouvrez PowerShell à la racine du projet. L’environnement `.venv` contient les dépendances nécessaires.

```powershell
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Exécutez la première commande uniquement pour créer le premier administrateur. Choisissez un identifiant de 3 à 32 caractères commençant par une lettre minuscule. Les caractères suivants peuvent être des lettres minuscules, des chiffres, un tiret ou un trait de soulignement. Saisissez un mot de passe de 12 caractères minimum, puis confirmez-le. La saisie reste invisible. Si un compte existe déjà, la commande laisse les comptes existants intacts.

Pour les démarrages suivants, exécutez uniquement la commande Uvicorn. Arrêtez le serveur lancé dans le terminal avec Ctrl+C.

- [Swagger UI](http://127.0.0.1:8000/docs) permet de tester les opérations.
- [État du service](http://127.0.0.1:8000/health) vérifie SQLite et le détecteur ML. Ce contrôle ne sollicite pas Ollama.
- [Schéma OpenAPI](http://127.0.0.1:8000/openapi.json) décrit les routes et les paramètres.

La base par défaut est `data/agentguard.sqlite3`. Pour utiliser un autre emplacement, définissez `$env:AGENTGUARD_DB` dans le même terminal avant les deux commandes. Utilisez une base distincte de celles des démonstrations. L’API ne crée aucun compte de démonstration.

## Tester un parcours dans Swagger

Les routes suivantes utilisent le préfixe `/api/v1`. Ouvrez une opération, cliquez sur **Try it out**, renseignez les champs et cliquez sur **Execute**.

1. Exécutez `POST /auth/login` avec les champs `username` et `password` de l’administrateur. Copiez uniquement la valeur de `access_token` dans **Authorize**, sans ajouter le mot Bearer. Gardez le jeton confidentiel et ne le placez jamais dans une URL.
2. Créez un compte avec `POST /users`. Choisissez un identifiant, le rôle `support` et un mot de passe distinct. Ouvrez Swagger dans une fenêtre privée pour vous connecter avec ce compte tout en gardant la session administrateur dans la première fenêtre.
3. Avec le compte support, créez un ticket fictif via `POST /tickets`.

```json
{"subject":"Probleme de connexion","description":"Je ne peux pas acceder a mon compte."}
```

4. Relevez l’identifiant du ticket. Exécutez `POST /tickets/{tid}/agent` avec `{"request":"Lis le ticket 1 pour analyser le probleme."}` en adaptant le numéro. Omettez `review_id` pour la première demande. Ollama doit écouter sur `127.0.0.1:11434` avec le modèle `qwen2.5:0.5b`.
5. Pour demander un changement de statut sans Ollama, utilisez `POST /tickets/{tid}/status-requests` avec `{"status":"resolved"}`. Les valeurs possibles sont `open`, `in_progress`, `resolved` et `closed`. La modification directe du statut par PATCH est interdite.
6. Si la décision vaut `REQUIRE_APPROVAL`, relevez `approval_id`. Dans la fenêtre administrateur, consultez `GET /approvals?state=PENDING`, le ticket et le champ `proposal.tool`. Utilisez `POST /approvals/{rid}/decision` avec `{"approve":true}` pour approuver ou `{"approve":false}` pour refuser.
7. Après approbation de `review_ticket`, reprenez la demande avec le compte initial, la même route et le même contenu. Ajoutez le champ `review_id` contenant l’UUID de la revue. Après approbation de `update_status`, la modification est déjà effectuée dans la même transaction. Vérifiez le résultat avec `GET /tickets/{tid}`.
8. Terminez la session sur le serveur avec `POST /auth/logout`. Le bouton **Logout** de Swagger efface seulement le jeton côté navigateur.

## Rôles et permissions

| Rôle | Droits |
| --- | --- |
| viewer | Consulter les tickets attribués. L’agent peut uniquement les lire. |
| support | Créer un ticket, lire et modifier l’objet et la description des tickets autorisés, demander un brouillon sans envoi et proposer un changement de statut. |
| admin | Gérer les comptes, créer, consulter et modifier les tickets, attribuer les accès, approuver ou refuser les demandes, consulter les alertes, les journaux et les statistiques. L’administrateur ne peut ni lancer l’agent ni approuver sa propre demande. |

## Référence des routes

| Route | Utilisation |
| --- | --- |
| POST /auth/login, GET /auth/me, POST /auth/logout | Ouvrir une session, consulter son rôle et ses permissions, fermer la session. |
| POST /auth/password | Fournir current_password et new_password. Toutes les sessions du compte sont révoquées. |
| GET /roles, GET ou POST /users, PATCH /users/{name} | Consulter les rôles, lister ou créer des comptes, modifier role ou active. Une modification révoque les sessions du compte. |
| GET ou POST /tickets, GET ou PATCH /tickets/{tid} | Lister, créer, consulter ou modifier les tickets. Aucune route de suppression. |
| GET /tickets/{tid}/access, PUT ou DELETE /tickets/{tid}/access/{name} | Consulter, attribuer ou retirer un accès. Le compte support reçoit automatiquement l’accès aux tickets qu’il crée. L’administrateur attribue les tickets qu’il crée. |
| POST /tickets/{tid}/agent, POST /tickets/{tid}/status-requests | Demander une proposition à l’agent ou soumettre une demande manuelle. Les deux parcours passent par le détecteur et l’intercepteur. |
| GET /approvals, GET /approvals/{rid}, POST /approvals/{rid}/decision | Consulter les demandes et enregistrer une décision administrative. Une revue expire au bout de 15 minutes. |
| GET /decisions, GET /decisions/{event_id} | Consulter son historique ou, pour un administrateur, celui de tous les utilisateurs. Filtres ticket_id et decision. |
| GET /alerts, POST /alerts/{alert_id}/acknowledge | Filtrer avec open_only=true et acquitter une alerte sans la supprimer. |
| GET /logs | Consulter le journal des connexions, comptes, accès, tickets et opérations administratives. Les décisions du modèle figurent dans /decisions. |
| GET /stats | Consulter les totaux de tickets, événements, alertes, approbations en attente, décisions et niveaux de risque. |

Les listes principales acceptent limit de 1 à 100 et offset à partir de 0. Une demande peut produire plusieurs événements. Le compteur de décisions porte sur les événements. Le champ risk_levels compte uniquement les événements analyze_ticket avec un niveau renseigné. Une demande manuelle passant directement à update_status ne figure pas dans ce compteur.

## Interpréter les réponses

- Le code 401 indique un échec de connexion ou une session invalide. Le jeton expire après une heure. Cinq échecs consécutifs entraînent une attente de cinq minutes.
- Le code 403 indique un rôle insuffisant. Le code 404 couvre aussi les tickets hors périmètre. Le code 409 signale une demande déjà traitée ou un identifiant pris. Le code 422 indique des champs invalides. Le code 503 signale une indisponibilité de SQLite ou du journal.
- Une réponse HTTP 200 ne garantit pas l’exécution. Consultez decision, reason et result. LOW autorise la transmission à Ollama, MEDIUM exige une revue et HIGH bloque le traitement avec une alerte. UNKNOWN exige une revue et une nouvelle analyse lorsque le détecteur redevient disponible.
- Après une modification du ticket ou un retrait des permissions, une ancienne approbation ne suffit plus. L’absence de proposition valide de l’agent entraîne DENY.

## Limites

Utilisez uniquement des tickets fictifs sur un serveur local unique avec une connexion SQLite partagée. Conservez l’écoute sur localhost. Cette version ne fournit ni TLS, ni authentification multifacteur, ni récupération automatique de mot de passe, ni chiffrement de la base. Les journaux applicatifs excluent les mots de passe, les jetons et le texte complet des tickets. Il faut protéger les fichiers du poste.

Les mots de passe sont vérifiés avec PBKDF2-HMAC-SHA256, un sel aléatoire et 600 000 itérations selon le [guide OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#pbkdf2). La base conserve uniquement l’empreinte SHA-256 du jeton. Les permissions proviennent de SQLite. Le client ne peut pas imposer son rôle ou son identité dans une demande adressée à l’agent. Les brouillons ne sont jamais envoyés automatiquement. Les limites du détecteur S7 restent applicables.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_backend.py
```

Les tests du backend utilisent une base SQLite temporaire et une simulation d’Ollama. Ils laissent les comptes locaux intacts.
