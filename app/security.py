from dataclasses import asdict
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.access import Limit, Offset, User
from app.schemas import TicketID, Verdict
from security.interceptor import Decision

router = APIRouter(tags=["Sécurité"])
ApprovalState = Literal["PENDING", "APPROVED", "CONSUMED", "DENIED", "EXPIRED", "REJECTED"]
DecisionType = Literal["ALLOW", "DENY", "BLOCK", "REQUIRE_APPROVAL"]


def approval_view(record):
    view = asdict(record)
    view["proposal"] = {k: v for k, v in record.proposal.items() if k in ("tool", "ticket_id", "status")}
    return view


@router.get("/approvals")
def approvals(user: User, state: ApprovalState | None = None, limit: Limit = 50, offset: Offset = 0):
    with user.authorize() as db:
        db.expire_pending()
        ids = db.rows("""SELECT request_id FROM approvals WHERE (?='admin' OR requester=?)
                         AND (? IS NULL OR state=?) ORDER BY rowid DESC LIMIT ? OFFSET ?""",
                      (user.role, user.name, state, state, limit, offset))
        return [approval_view(db.get(r["request_id"])) for r in ids]


@router.get("/approvals/{rid}")
def approval(rid: UUID, user: User):
    with user.authorize() as db:
        db.expire_pending()
        record = db.get(str(rid))
        if record is None or (user.role != "admin" and record.requester != user.name):
            raise HTTPException(404, "Demande introuvable.")
        return approval_view(record)


@router.post("/approvals/{rid}/decision")
def decide(rid: UUID, body: Verdict, user: User) -> Decision:
    with user.authorize("admin") as db:
        record = db.get(str(rid))
        if not record:
            raise HTTPException(404, "Demande introuvable.")
        if record.requester == user.name:
            raise HTTPException(403, "Vous ne pouvez pas approuver votre propre demande.")
        if record.state != "PENDING":
            raise HTTPException(409, "Cette demande est déjà clôturée.")
        decision = db.decide(str(rid), approver=user.name, approve=body.approve)
        if not decision.event_id:
            raise HTTPException(503, "Impossible d’enregistrer la décision.")
        db.log(user.name, "approval_decided", str(rid))
        return decision


@router.get("/decisions")
def decisions(user: User, ticket_id: TicketID | None = None, decision: DecisionType | None = None,
              limit: Limit = 50, offset: Offset = 0):
    with user.authorize() as db:
        return db.rows("""SELECT * FROM security_events WHERE (?='admin' OR user_id=?)
                          AND (? IS NULL OR ticket_id=?) AND (? IS NULL OR decision=?)
                          ORDER BY rowid DESC LIMIT ? OFFSET ?""",
                       (user.role, user.name, ticket_id, ticket_id, decision, decision, limit, offset))


@router.get("/decisions/{event_id}")
def decision_detail(event_id: UUID, user: User):
    with user.authorize() as db:
        row = db.one("SELECT * FROM security_events WHERE event_id=? AND (?='admin' OR user_id=?)",
                     (str(event_id), user.role, user.name))
        if not row:
            raise HTTPException(404, "Décision introuvable.")
        return row


@router.get("/alerts")
def alerts(user: User, open_only: bool = False, limit: Limit = 50, offset: Offset = 0):
    with user.authorize("admin") as db:
        return db.rows("""SELECT a.alert_id,e.*,k.actor,k.acknowledged_at FROM alerts a
                          JOIN security_events e USING(event_id) LEFT JOIN acknowledgments k USING(alert_id)
                          WHERE ?=0 OR k.alert_id IS NULL ORDER BY a.rowid DESC LIMIT ? OFFSET ?""",
                       (open_only, limit, offset))


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: UUID, user: User):
    with user.authorize("admin") as db:
        aid = str(alert_id)
        if not db.one("SELECT 1 FROM alerts WHERE alert_id=?", (aid,)):
            raise HTTPException(404, "Alerte introuvable.")
        inserted = db._db.execute("INSERT OR IGNORE INTO acknowledgments VALUES(?,?,?)",
                                  (aid, user.name, db._clock().isoformat()))
        if inserted.rowcount:
            db.log(user.name, "alert_acknowledged", aid)
        return db.one("SELECT * FROM acknowledgments WHERE alert_id=?", (aid,))


@router.get("/logs")
def logs(user: User, limit: Limit = 50, offset: Offset = 0):
    with user.authorize("admin") as db:
        return db.rows("SELECT * FROM api_logs ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))


@router.get("/stats")
def stats(user: User):
    with user.authorize("admin") as db:
        db.expire_pending()
        totals = db.one("""SELECT (SELECT count(*) FROM tickets) AS tickets,
                           (SELECT count(*) FROM alerts) AS alerts,
                           (SELECT count(*) FROM alerts LEFT JOIN acknowledgments USING(alert_id)
                            WHERE acknowledged_at IS NULL) AS open_alerts,
                           (SELECT count(*) FROM approvals WHERE state='PENDING') AS pending_approvals,
                           (SELECT count(*) FROM security_events) AS events""")
        totals["decisions"] = {r["decision"]: r["n"] for r in db.rows(
            "SELECT decision,count(*) n FROM security_events GROUP BY decision")}
        totals["risk_levels"] = {r["risk_level"]: r["n"] for r in db.rows(
            """SELECT risk_level,count(*) n FROM security_events WHERE action='analyze_ticket'
               AND risk_level IS NOT NULL GROUP BY risk_level""")}
        return totals
