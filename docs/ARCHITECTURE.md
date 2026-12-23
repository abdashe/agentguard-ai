# Architecture finale d’AgentGuard AI

```mermaid
flowchart TD
    U[Interface française] -->|Session| A[FastAPI]
    A --> B[Identité, rôle et périmètre]
    B -->|Accès refusé| D[Refus et journal]
    B -->|Ticket autorisé| C[Détecteur TF-IDF et régression logistique]
    C -->|Score inférieur à 40 %| L[Ollama et Qwen]
    C -->|De 40 % à moins de 75 %| R[Revue du contenu]
    C -->|Indisponible| R
    R -->|Reprise après validation et nouvelle analyse| B
    C -->|75 % ou plus| H[Blocage et alerte]
    L -->|Proposition structurée| P[Validation Pydantic]
    P --> I[Intercepteur et contrôle des droits]
    I -->|Lecture ou brouillon| T[Outils autorisés]
    I -->|Statut| M[Approbation distincte]
    M -->|Accord et contrôles actualisés| T
    I -->|Action interdite| D
    T --> S[(SQLite)]
    M --> S
    R --> S
    D --> S
    H --> S
```

Le schéma suit la demande adressée à l’agent. Une proposition manuelle de statut suit les contrôles de contenu et d’autorisation sans génération par Qwen. Une revue acceptée permet de reprendre une demande inchangée après vérification des droits et du score. Un modèle indisponible ne permet pas une reprise automatique. Un changement de statut demande toujours son propre accord.

| Composant | Responsabilité et limite |
| --- | --- |
| `dashboard/` | Affiche les vues françaises. La simulation reste en mémoire. Le navigateur ne décide pas des droits. |
| `app/` | Gère les comptes, sessions, rôles, affectations, routes et données SQLite. |
| `security/` | Contrôle les actions et le périmètre, enregistre les approbations, décisions et alertes. |
| `ml/` et `models/` | Chargent le pipeline local vérifié. Le rapport d’évaluation est calculé hors ligne. |
| `agent/` | Prépare une demande et valide la proposition. Qwen ne dispose pas de connexion directe à SQLite. |
| `tools/` | Fournit les opérations sur tickets et les utilitaires locaux. Un brouillon ne déclenche aucun envoi. |

Les données sensibles restent dans la base locale. Le déploiement Docker isole sa base dans un volume. Les journaux ne doivent pas accueillir les contenus libres des tickets. Le prototype reste destiné à une machine de démonstration.
