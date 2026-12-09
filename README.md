# Portefeuille electronique

Application FastAPI simulant un portefeuille sans argent reel.

## Fonctionnalites

- Inscription et connexion par identifiant/mot de passe (hash PBKDF2).
- Comptes courants avec decouvert et comptes epargne avec taux d'interet.
- Depot, retrait et virements avec taux de change API puis secours JSON.
- Base SQLite pour clients, comptes, transactions et sessions.
- Journalisation dans `data/app.log`.
- Releve HTML avec Jinja2.
- Authentification par jeton Bearer : chaque client n'accede qu'a ses comptes.
- Extension E1 : historique filtre par periode et export CSV.

## Installation

```powers
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
```

## Lancement

```powers
py -m uvicorn app.main:app --reload
```

Documentation interactive : http://127.0.0.1:8000/docs

## Exemple d'utilisation

1. Inscrire un client : `POST /register`
2. Se connecter : `POST /login`
3. Ajouter le jeton recu dans le champ Authorization : `Bearer VOTRE_JETON`
4. Ouvrir un compte : `POST /accounts`
5. Deposer : `POST /accounts/{id}/deposit`
6. Retirer : `POST /accounts/{id}/withdraw`
7. Virer : `POST /accounts/{source_id}/transfer`
8. Consulter le releve : `GET /accounts/{id}/statement`
9. Exporter : `GET /accounts/{id}/transactions/export?start=2026-01-01&end=2026-12-31`

## Base de donnees

L'application cree automatiquement `data/wallet.db` au demarrage. Le schema est dans `app/database.py`.

## Tests

```powers
py -m pytest -q
```
