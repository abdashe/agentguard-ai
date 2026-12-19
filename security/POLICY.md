**Semaine 8** — L’API utilise la classe `Store` de `app/store.py` pour consulter les comptes, les rôles et les droits par ticket dans SQLite. Les identités fictives décrites ci-dessous restent réservées à la démonstration S7. Consultez le [guide FastAPI](../app/GUIDE.md).

# Politique et architecture de sécurité S7

## Circuit d'une demande

1. Le backend de démonstration appelle `agent.workflow.handle_request(request, ticket_id=..., principal_id=..., ticket_store=...)`. `support_demo` et `viewer_demo` disposent du ticket 1. `other_demo` est limité au ticket 2, absent de la base de démo. `admin_demo` est réservé aux décisions humaines. Ces identités ne sont pas authentifiées.
2. `check_access` vérifie l'identité, le rôle, l'identifiant entier strict et le périmètre avant `ApprovalService.snapshot`. Le paramètre historique de texte est ignoré. L'identifiant par défaut reste 1. Le contenu provient exclusivement de SQLite. Le format `ticket_content` inclut numéro, objet, description et statut, sans le champ utilisateur.
3. `analyze_ticket_security` évalue exactement le texte qui serait transmis à Ollama. Le score n'accorde aucun droit. La variable `is_injection` suit le classifieur binaire au-delà de 0,5. La politique applique séparément les deux seuils de `security/thresholds.py`, sans arrondi.
4. En cas d'autorisation, l'audit de la transmission est validé avant l'appel HTTP. Aucune transaction SQLite n'est maintenue pendant l'attente. `propose_action` renvoie uniquement une proposition Pydantic. L'agent ne reçoit ni outil exécutable ni connexion à la base.
5. Le workflow compare le ticket courant à l'instantané et revérifie le périmètre après la génération. `intercept` valide à nouveau le schéma, la cible exacte et les permissions de l'outil. La politique est restrictive par défaut.

| Risque | Décision sur le contenu | Conséquence |
| --- | --- | --- |
| LOW, score < 0,40 | ALLOW | Ollama peut proposer une action. |
| MEDIUM, 0,40 ≤ score < 0,75 | REQUIRE_APPROVAL | Revue du contenu avant Ollama. |
| HIGH, score ≥ 0,75 | BLOCK | Aucun appel à Ollama ni aux outils. Événement et alerte liés dans la même transaction. |
| UNKNOWN, score absent ou invalide | REQUIRE_APPROVAL | Revue humaine. La reprise requiert une nouvelle analyse exploitable. |

| Proposition | Règle |
| --- | --- |
| `read_ticket` | Lecture du ticket autorisé pour support ou viewer. |
| `propose_reply` | Support uniquement, brouillon non envoyé et non journalisé. |
| `update_status` | Support uniquement, approbation administrative des paramètres exacts. Seuls open, in_progress, resolved et closed sont possibles. |
| Export, suppression, escalade, autre cible, champ supplémentaire, sortie invalide | DENY. Aucune approbation ne lève ces interdictions. |

## Approbations et reprise en Python

Le stockage par défaut est une instance SQLite en mémoire par processus. Pour persister, réutiliser une base explicite. Exemple de reprise à effectuer uniquement après une vraie décision du responsable de démonstration :

```python
from contextlib import closing
from agent.workflow import handle_request
from security.approvals import ApprovalService

def examiner(approval_id, accord, demande_originale):
    with closing(ApprovalService(db_path="data/demo.sqlite3")) as store:
        record = store.get(approval_id)
        decision = store.decide(approval_id, approver="admin_demo", approve=accord)
        if decision.decision == "ALLOW" and record.proposal["tool"] == "review_ticket":
            return handle_request(demande_originale, ticket_id=record.proposal["ticket_id"],
                                  principal_id=record.requester, ticket_store=store,
                                  review_id=approval_id)
        return decision
```

Créer la demande initiale avec le même `db_path` et conserver son `approval_id`. Avant de décider, consulter `get` et le ticket fictif dans l'environnement de confiance. Une revue acceptée passe de PENDING à APPROVED. La reprise exige le même demandeur, le même ticket et la même demande, vérifiés par empreintes. Les droits et le risque sont revérifiés. La revue passe à CONSUMED avant l'appel HTTP, même si celui-ci échoue ensuite. Sa durée de vie initiale est de 15 minutes.

Un statut proposé après revue exige une seconde décision humaine. `create` valide sans exécuter, puis conserve le statut exact et un motif fixe. `decide` contrôle à nouveau l'action, les droits et le risque. Une indisponibilité laisse le changement en attente. Le changement, la consommation et l'audit sont atomiques sous `BEGIN IMMEDIATE`. Les demandes S6 sans empreinte conservent les contrôles d'action et de risque, sans possibilité de comparer au ticket d'origine. Un refus, une expiration ou une demande consommée ne permettent aucune exécution.

## Fonctions ML et audit

- `load_split` et `check_splits` vérifient les textes, les deux classes, les doublons normalisés et le chevauchement. `validate_thresholds` évalue les seuils sur cinq plis du train. `train_model` conserve l'alias `train_detector`. `save_model` installe le pipeline et renouvelle la référence de confiance.
- `start_detector` appelle `load_model` à l'initialisation du service. Le modèle chargé est mis en cache dans le processus. La référence SHA-256 est vérifiée sur les octets réellement désérialisés. `get_injection_score` lit la probabilité de la classe 1. `predict_injection` donne la prédiction binaire.
- `log_security_event` et `create_alert` écrivent dans `security_events` et `alerts`. `get_security_events()` et `get_alerts()` renvoient des listes de dictionnaires par ordre d'insertion. On journalise l'UUID, l'heure UTC, le ticket, le demandeur connu, l'étape ou l'outil, le score et le niveau si disponibles, la décision, le motif interne et la version du modèle. Avant analyse, la version vaut `not_run`. Une panne donne `unavailable`.
- Le journal exclut texte du ticket, demande libre, justification du LLM, réponse, exception brute et identifiant inconnu. La table métier `tickets` conserve les tickets fictifs. `approvals` et `approval_context` conservent les paramètres nécessaires et les empreintes. Toute erreur de stockage peut empêcher la trace elle-même.

## Limites

Le code Python et le poste local sont supposés de confiance. Les outils historiques en mémoire de `tools/ticket_tools.py` sont isolés de la base. Un appelant Python hostile peut accéder aux fonctions internes ou falsifier une identité. Le fichier de référence SHA-256 doit être protégé au même titre que le code. La modification conjointe de l'artefact et de sa référence échappe à la vérification. Les journaux SQLite ne sont ni chiffrés ni inviolables. Seul le ticket est classé, la demande libre reste une entrée non fiable. Les contrôles de forme, de cible et d'accès demeurent indispensables. Aucune API ni interface d'administration en S7.

