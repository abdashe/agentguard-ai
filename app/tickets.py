from fastapi import APIRouter, HTTPException, Request

from agent.workflow import handle_request, request_status
from app.access import Limit, Offset, User
from app.schemas import AgentRequest, EditTicket, StatusRequest, Ticket, TicketID, Username
from security.interceptor import Decision

router = APIRouter(prefix="/tickets", tags=["Tickets"])


@router.get("")
def tickets(user: User, limit: Limit = 50, offset: Offset = 0):
    with user.authorize() as db:
        return db.rows("""SELECT id,user,subject,status FROM tickets
                          WHERE ?='admin' OR id IN (SELECT ticket_id FROM ticket_access WHERE username=?)
                          ORDER BY id DESC LIMIT ? OFFSET ?""", (user.role, user.name, limit, offset))


@router.post("", status_code=201)
def create_ticket(body: Ticket, user: User):
    with user.authorize("support", "admin") as db:
        tid = db._db.execute("INSERT INTO tickets(user,subject,description,status) VALUES(?,?,?,'open')",
                             (user.name, body.subject, body.description)).lastrowid
        if user.role == "support":
            db._db.execute("INSERT INTO ticket_access VALUES(?,?)", (user.name, tid))
        db.log(user.name, "ticket_created", tid)
        return db.snapshot(tid)


@router.get("/{tid}")
def get_ticket(tid: TicketID, user: User):
    with user.authorize() as db:
        ticket = user.ticket(tid)
        db.log(user.name, "ticket_read", tid)
        return ticket


@router.patch("/{tid}")
def edit_ticket(tid: TicketID, body: EditTicket, user: User):
    with user.authorize("support", "admin") as db:
        current = user.ticket(tid)
        changes = body.model_dump(exclude_none=True)
        if not changes:
            raise HTTPException(422, "Indiquez l’objet ou la description du ticket.")
        new = current | changes
        db._db.execute("UPDATE tickets SET subject=?,description=? WHERE id=?", (new["subject"], new["description"], tid))
        db.log(user.name, "ticket_edited", tid)
        return db.snapshot(tid)


@router.get("/{tid}/access")
def access(tid: TicketID, user: User):
    with user.authorize("admin") as db:
        user.ticket(tid)
        return db.rows("SELECT username FROM ticket_access WHERE ticket_id=? ORDER BY username", (tid,))


@router.put("/{tid}/access/{name}", status_code=204)
def grant(tid: TicketID, name: Username, user: User):
    with user.authorize("admin") as db:
        user.ticket(tid)
        if not db.one("SELECT 1 FROM accounts WHERE username=? AND active=1 AND role!='admin'", (name,)):
            raise HTTPException(404, "Aucun compte actif de rôle support ou viewer ne correspond à cet identifiant.")
        db._db.execute("INSERT OR IGNORE INTO ticket_access VALUES(?,?)", (name, tid))
        db.log(user.name, "access_granted", f"{tid}/{name}")


@router.delete("/{tid}/access/{name}", status_code=204)
def revoke(tid: TicketID, name: Username, user: User):
    with user.authorize("admin") as db:
        user.ticket(tid)
        db._db.execute("DELETE FROM ticket_access WHERE username=? AND ticket_id=?", (name, tid))
        db.log(user.name, "access_revoked", f"{tid}/{name}")


def checked(decision):
    if not decision.event_id:
        raise HTTPException(503, "Impossible d’enregistrer la décision.")
    return decision


@router.post("/{tid}/agent")
def agent(tid: TicketID, body: AgentRequest, user: User, request: Request) -> Decision:
    with user.authorize("support", "viewer"):
        user.ticket(tid)
    return checked(handle_request(body.request, principal_id=user.name, ticket_id=tid,
                                  ticket_store=user.store, client=request.app.state.ollama,
                                  review_id=str(body.review_id) if body.review_id else None))


@router.post("/{tid}/status-requests")
def change_status(tid: TicketID, body: StatusRequest, user: User) -> Decision:
    with user.authorize("support") as db:
        user.ticket(tid)
        return checked(request_status(db, user.name, tid, body.status, str(body.review_id) if body.review_id else None))
