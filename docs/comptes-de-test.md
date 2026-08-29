# Comptes de test

Deux utilisateurs sont créés automatiquement au démarrage de Keycloak. Ils existent pour le
**développement local uniquement** — voir l'avertissement en fin de document.

| Identifiant | Mot de passe | Rôle | Nom affiché | Courriel |
|---|---|---|---|---|
| `doctor` | `Doctor@1234` | `Doctor` | Jean Médecin | doctor@deepbridge.ht |
| `admin` | `Admin@1234` | `Admin` | Admin DeepBridge | admin@deepbridge.ht |

Ces comptes sont **applicatifs** : ils servent à se connecter au frontend. La console
d'administration de Keycloak, elle, utilise `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD`
définis dans `infra/.env` — ce n'est pas le même compte, et le compte `admin` ci-dessus n'y
donne pas accès.

## D'où ils viennent

De [`infra/keycloak/realm-export.json`](../infra/keycloak/realm-export.json), monté dans le
conteneur sous `/opt/keycloak/data/import` et importé par `start-dev --import-realm`. Rien à
créer à la main : les comptes, les rôles `Admin` / `Doctor` et le client public
`deepbridge-frontend` sont dans ce fichier.

`registrationAllowed` vaut `false` : personne ne peut créer de compte depuis l'écran de
connexion. Pour en ajouter un, passer par la console d'administration ou modifier le realm.

## Se connecter

```bash
docker compose -f infra/docker-compose.yml up -d keycloak api postgres
cd frontend && npm run dev            # http://localhost:3000
```

Le client n'accepte que les redirections vers `http://localhost:3000/*` (et
`https://localhost/*`). Servir le frontend sur un autre port — `3077`, par exemple — fait
échouer la connexion avec `Invalid redirect_uri` : il faut alors ajouter le port aux
`redirectUris` et `webOrigins` du realm.

`KeycloakProvider` utilise `onLoad: "login-required"` : toute page redirige vers l'écran de
connexion Keycloak. Si Keycloak est **injoignable**, l'erreur est attrapée et l'application
s'affiche quand même, sans utilisateur — c'est ce qui permet de travailler contre le
[serveur de fixtures](frontend-fixtures.md) sans lancer Keycloak.

## Ce que le rôle change — aujourd'hui, presque rien

À vérifier avant de construire quoi que ce soit dessus :

| Endroit | Contrôle effectif |
|---|---|
| API .NET | `RequireAuthorization()` sur `/analysis` et `/patients` — **authentification seule**. Aucun endpoint n'exige `Admin` ou `Doctor`. |
| Frontend | `UserMenu.tsx` : `user.roles.includes("Admin")` change **l'étiquette affichée** sous le nom (« Admin » ou « Médecin »). Rien d'autre. |

Autrement dit, `doctor` et `admin` ont **exactement les mêmes droits** dans l'état actuel du
code. Les rôles sont transportés jusqu'au backend (`Program.cs` mappe
`realm_access.roles` vers `ClaimTypes.Role`), mais personne ne les lit encore pour décider.
Se connecter en `admin` ne teste donc aucun cloisonnement — il n'y en a pas.

## Durées de session

| Réglage | Valeur | Effet visible |
|---|---|---|
| `accessTokenLifespan` | 28 800 s (8 h) | durée de vie d'un jeton d'accès |
| `ssoSessionIdleTimeout` | 1 800 s (30 min) | **inactivité au-delà de 30 min → déconnexion** |

`KeycloakProvider` rafraîchit le jeton toutes les 60 s et appelle `logout()` si le
rafraîchissement échoue. Un retour sur l'onglet après une longue pause renvoie donc à
l'écran de connexion : c'est le comportement attendu, pas un bug.

## Réinitialiser les comptes

`--import-realm` n'importe **que si le realm n'existe pas encore**. Le service `keycloak`
n'a aucun volume de persistance : sa base H2 vit dans la couche du conteneur. Supprimer le
conteneur suffit donc à repartir du fichier :

```bash
docker compose -f infra/docker-compose.yml rm -sf keycloak
docker compose -f infra/docker-compose.yml up -d keycloak
```

Corollaire : **toute modification faite dans la console d'administration est perdue** à la
recréation du conteneur. Un changement qui doit survivre va dans `realm-export.json`.

## Avertissement — ces mots de passe sont dans le dépôt

`realm-export.json` est **versionné**, mots de passe en clair, `temporary: false`. C'est
acceptable pour un realm de développement dont personne n'attend de confidentialité ; ce
serait une faille en production. Avant tout déploiement hors poste de développement :

- realm distinct, **jamais** celui-ci ;
- mots de passe injectés par variables d'environnement ou par un gestionnaire de secrets,
  hors du dépôt ;
- `temporary: true` pour forcer le changement à la première connexion ;
- `registrationAllowed` maintenu à `false` ;
- ces deux comptes supprimés — pas seulement désactivés.

Considérer aussi que ces identifiants sont dans l'historique Git : les changer ne suffira
pas à les en retirer.
