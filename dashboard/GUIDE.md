# Tableau de bord AgentGuard AI

Le tableau de bord fonctionne sur le même serveur que l’API FastAPI. Tous les fichiers de l’interface, y compris les icônes et les graphiques SVG, sont servis localement. Aucune installation JavaScript n’est nécessaire pour l’utiliser.

## Évaluation ML

Ouvrez **Sécurité → Évaluation ML**, même en mode démo. Les chiffres proviennent du rapport hors ligne `ml/evaluation.json`. Aucune description de ticket utilisateur ne participe au calcul.

1. Sélectionnez le test Deepset au format ticket ou le support fictif en français, anglais et darija.
2. Comparez la référence (40 % / 75 %) et la variante (44 % / 75 %). La matrice regroupe les revues et les blocages comme signalements. La section **Répartition des décisions** les distingue.
3. Sélectionnez la classification binaire au seuil strict de 50 %. La comparaison des classifieurs en bas de page conserve les mêmes mesures de validation croisée.

Ces choix ne modifient ni les seuils du serveur ni les approbations en cours. Un avertissement apparaît si le modèle installé ou ses seuils diffèrent de la référence du rapport.

## Accéder à l’interface

Si le serveur est déjà lancé, ouvrez [le tableau de bord](http://127.0.0.1:8000/dashboard). Sinon, depuis le répertoire du projet, démarrez-le dans PowerShell et gardez le terminal ouvert.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Sur une installation vierge uniquement, créez le premier administrateur avec `.\.venv\Scripts\python.exe -m app.bootstrap`. Consultez le [guide du backend](../app/GUIDE.md) pour les paramètres, les rôles et les délais d’expiration.

### Démonstration et connexion

La page publique s’ouvre en **mode démo**. Les tickets, les décisions et les courbes y sont fictifs. Seuls les états des services correspondent aux vérifications du serveur local. Vous pouvez créer un ticket fictif, choisir un scénario de risque, traiter une demande simulée et acquitter une alerte. Le scénario détermine le résultat. Ces actions restent dans la mémoire de la page et disparaissent au rechargement. N’utilisez que des informations fictives.

Cliquez sur **Se connecter** et saisissez les identifiants créés pour l’API. Les données de démonstration sont alors remplacées par les informations autorisées dans SQLite. Un compte neuf peut afficher des graphiques vides. Le navigateur garde le jeton et les demandes à reprendre uniquement en mémoire. Après rechargement, reconnectez-vous. Pour révoquer la session sur le serveur, ouvrez votre compte et choisissez **Se déconnecter** avant de fermer la page.

## Analyses fictives

Dans **Navigation → Analyses fictives**, consultez les 749 exemples des 14 derniers jours en lecture seule, même après connexion. Les graphiques et le tableau paginé utilisent le générateur local de démonstration. Les dates sont recalculées à l’ouverture. Ces exemples ne proviennent pas d’un import de données et ne créent ni événements SQLite, ni tickets, ni alertes. Cliquez sur **Tableau de bord** pour retrouver les compteurs de votre session.

## Premier parcours avec deux comptes

1. **Administrateur** — Dans **Utilisateurs**, créez un compte de rôle **Support**. Un compte administrateur peut consulter et attribuer les tickets, gérer les utilisateurs, traiter les approbations et acquitter les alertes. Il ne peut pas soumettre une demande à l’agent ni approuver sa propre demande.
2. **Support** — Connectez-vous dans une autre fenêtre. Cliquez sur **Nouveau ticket**, renseignez un objet et une description fictifs, puis cliquez sur **Créer le ticket**. Le support dispose automatiquement des droits sur les tickets qu’il crée. Si l’administrateur a créé le ticket, il doit d’abord ouvrir **Gérer les accès** et attribuer le ticket au support.
3. **Analyse** — Dans la fiche du ticket, choisissez **Interroger l’agent**. Le serveur contrôle l’accès et analyse le contenu. Une demande autorisée peut être transmise à Ollama. Une réponse proposée reste un brouillon. Un risque élevé bloque la transmission et génère une alerte. Un risque moyen ou un détecteur indisponible entraîne une revue du contenu.
4. **Revue** — Dans **Approbations**, l’administrateur consulte le ticket, l’action et le score avant de choisir **Approuver** ou **Refuser**. Le demandeur peut ensuite reprendre une revue acceptée depuis **Approbations**. Si la demande initiale n’est plus en mémoire, choisissez le même type d’action et saisissez exactement les mêmes paramètres. Le serveur vérifie à nouveau les droits, l’état du ticket et le risque.
5. **Statut** — Le support peut demander un changement de statut directement depuis le ticket. Une revue du contenu et une approbation de changement de statut sont deux décisions distinctes. Seule la seconde applique le changement en base. Le lecteur peut consulter les tickets attribués et demander une lecture à l’agent.
6. **Contrôle** — Consultez **Décisions** pour vérifier le résultat de chaque étape. L’administrateur peut ouvrir une alerte, consulter le motif puis l’acquitter. Le journal d’audit enregistre les opérations administratives et les accès.

## Lire les indicateurs

- Les cartes et graphiques portent sur les analyses de contenu des 7, 14 ou 30 derniers jours calendaires, aujourd’hui inclus, selon l’heure locale du navigateur. Les décisions sur les outils sont consultables séparément dans l’historique. Une reprise qui réanalyse un ticket compte comme une nouvelle analyse.
- **À valider** compte les analyses ayant exigé une revue pendant la période. **En attente** indique les demandes encore ouvertes, y compris les changements de statut. Les deux nombres peuvent différer.
- Le score de risque représente la sortie du classifieur, exprimée en pourcentage. Le niveau de risque est celui que le serveur a enregistré à la date de l’analyse. Un ticket modifié conserve son dernier résultat historique jusqu’à une nouvelle analyse. Un tiret indique l’absence de score. Un faible score ne garantit pas l’innocuité du texte.
- Survolez le graphique d’activité ou utilisez la touche Tab pour lire les valeurs par jour. Cliquez sur une ligne pour consulter les détails. Les listes proposent une recherche, des filtres selon la rubrique et des pages de douze lignes.
- Les états des services sont actualisés chaque minute avec `GET /api/v1/services`. L’application consulte l’inventaire local d’Ollama, sans envoyer de texte, et vérifie le chargement du détecteur. **En ligne** indique que Qwen est répertorié et que le détecteur est chargé pour le service correspondant. Cette vérification ne garantit pas la réussite de la prochaine génération.
- Le tableau de bord, les approbations et les alertes se mettent à jour toutes les trente secondes lorsque la page connectée est visible, sans dialogue ni recherche en cours. La commande d’actualisation reste disponible dans la barre supérieure.

## Limites et vérifications

Cette version locale charge par lots les données accessibles au compte pour calculer les indicateurs et les filtres dans le navigateur. Le coût augmente avec le volume de l’historique. Conservez l’accès sur localhost et réservez le prototype aux tickets fictifs.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
node --test tests/dashboard.test.mjs
```

La seconde commande utilise Node.js pour tester les calculs des graphiques et l’isolation des données fictives. Node.js n’est pas requis pour afficher le tableau de bord.
