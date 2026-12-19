from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.store import Store


def unauthorized():
    return HTTPException(401, "Identifiants incorrects ou session expirée.", headers={"WWW-Authenticate": "Bearer"})


@dataclass(frozen=True)
class Principal:
    store: Store
    token: str
    name: str
    role: str

    @contextmanager
    def authorize(self, *roles):
        with self.store.transaction():
            if self.store.session(self.token) != {"username": self.name, "role": self.role}:
                raise unauthorized()
            if roles and self.role not in roles:
                raise HTTPException(403, "Accès refusé.")
            yield self.store

    def ticket(self, tid):
        if self.role != "admin" and not self.store.one(
                "SELECT 1 FROM ticket_access WHERE username=? AND ticket_id=?", (self.name, tid)):
            raise HTTPException(404, "Ticket introuvable.")
        ticket = self.store.snapshot(tid)
        if not ticket:
            raise HTTPException(404, "Ticket introuvable.")
        return ticket


def authenticate(request: Request, bearer: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    store = request.app.state.store
    session = store.session(bearer.credentials) if bearer else None
    if not session:
        raise unauthorized()
    request.state.actor = session["username"]
    return Principal(store, bearer.credentials, session["username"], session["role"])


User = Annotated[Principal, Depends(authenticate)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10_000_000)]
