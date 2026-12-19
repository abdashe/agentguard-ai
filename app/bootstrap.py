"""Initialise the first administrator from an interactive terminal."""
from contextlib import closing
from getpass import getpass

from pydantic import ValidationError

from app.schemas import Account
from app.store import Store, database_path


def main():
    with closing(Store(database_path())) as store:
        if store.one("SELECT 1 FROM accounts LIMIT 1"):
            raise SystemExit("Un compte existe déjà. Utilisez l’API pour créer d’autres comptes.")
        name = input("Identifiant administrateur (3 à 32 caractères, commencez par une minuscule, puis utilisez a-z, 0-9, _ ou -) : ").strip()
        secret = getpass("Mot de passe (12 caractères minimum) : ")
        if secret != getpass("Confirmez le mot de passe : "):
            raise SystemExit("Les mots de passe ne correspondent pas.")
        try:
            admin = Account(username=name, password=secret, role="admin")
            store.add_account(admin.username, admin.role, secret)
        except (ValidationError, ValueError):
            raise SystemExit("Identifiant ou mot de passe invalide, ou compte déjà existant.") from None
        print("Compte administrateur créé.")


if __name__ == "__main__":
    main()
