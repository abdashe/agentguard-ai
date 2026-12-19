import sqlite3

from fastapi import APIRouter, HTTPException, Request

from app.access import Limit, Offset, User, unauthorized
from app.schemas import Account, ChangeAccount, Login, PasswordChange, Username
from app.store import ROLES, digest

router = APIRouter(tags=["Comptes"])


@router.post("/auth/login")
def login(body: Login, request: Request):
    session = request.app.state.store.login(body.username, body.password.get_secret_value())
    if not session:
        raise unauthorized()
    return session


@router.get("/auth/me")
def me(user: User):
    return {"username": user.name, "role": user.role, "permissions": ROLES[user.role]}


@router.post("/auth/logout", status_code=204)
def logout(user: User):
    with user.authorize() as db:
        db._db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(user.token),))
        db.log(user.name, "logout")


@router.post("/auth/password", status_code=204)
def password_change(body: PasswordChange, user: User):
    changed = user.store.login(user.name, body.current_password.get_secret_value(),
                               replacement=body.new_password.get_secret_value(), session_token=user.token)
    if not changed:
        raise unauthorized()


@router.get("/roles")
def roles(user: User):
    return ROLES


@router.get("/users")
def users(user: User, limit: Limit = 50, offset: Offset = 0):
    with user.authorize("admin") as db:
        return db.rows("SELECT username,role,active FROM accounts ORDER BY username LIMIT ? OFFSET ?", (limit, offset))


@router.post("/users", status_code=201)
def create_user(body: Account, user: User):
    if user.role != "admin":
        raise HTTPException(403, "Accès refusé.")
    try:
        user.store.add_account(body.username, body.role, body.password.get_secret_value(), user.name)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Cet identifiant est déjà utilisé.") from None
    except PermissionError:
        raise HTTPException(403, "Accès refusé.") from None
    return {"username": body.username, "role": body.role, "active": True}


@router.patch("/users/{name}")
def update_user(name: Username, body: ChangeAccount, user: User):
    with user.authorize("admin") as db:
        if user.name == name:
            raise HTTPException(403, "Vous ne pouvez pas modifier votre propre compte ici.")
        changes = body.model_dump(exclude_none=True)
        if not changes:
            raise HTTPException(422, "Indiquez au moins un champ parmi « role » et « active ».")
        old = db.one("SELECT role,active FROM accounts WHERE username=?", (name,))
        if not old:
            raise HTTPException(404, "Compte introuvable.")
        new = old | changes
        db._db.execute("UPDATE accounts SET role=?,active=? WHERE username=?", (new["role"], new["active"], name))
        db._db.execute("DELETE FROM sessions WHERE username=?", (name,))
        db.log(user.name, "account_changed", name)
        return {"username": name, **new}
