"""Approbations SQLite. Le backend fournit ses propres identités."""
import json
import sqlite3
from dataclasses import dataclass
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from hashlib import sha256
from threading import RLock

from security.audit import SecurityAudit
from security.ticket_security import analyze_ticket_security, start_detector
from security.thresholds import ticket_content
from tools.ticket_tools import draft_reply, valid_ticket_id

from agent.local_agent import proposal_adapter
from security.interceptor import Decision, check_access, intercept, _DEMO_IDENTITIES


@dataclass(frozen=True)
class ApprovalView:
    request_id: str
    requester: str
    proposal: dict
    created_at: datetime
    expires_at: datetime
    state: str
    approver: str | None
    reason: str
    risk_score: float | None


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class ApprovalService(SecurityAudit):
    """Demonstration : fournir db_path pour conserver les demandes sur disque."""

    def __init__(self, *, db_path=":memory:", ttl=timedelta(minutes=15), clock=None, seed_demo=True):
        if ttl <= timedelta(0):
            raise ValueError("Expiration invalide")
        self._ttl = ttl
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._db = sqlite3.connect(str(db_path), timeout=10, isolation_level=None, check_same_thread=False)
        self._db.execute("""CREATE TABLE IF NOT EXISTS approvals (
            request_id TEXT PRIMARY KEY, requester TEXT NOT NULL, proposal TEXT NOT NULL,
            created_at TEXT NOT NULL, expires_at TEXT NOT NULL, state TEXT NOT NULL,
            approver TEXT, reason TEXT NOT NULL, risk_score REAL
        )""")
        self._db.execute("""CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY, user TEXT NOT NULL, subject TEXT NOT NULL,
            description TEXT NOT NULL, status TEXT NOT NULL
        )""")
        if seed_demo:
            self._db.execute("INSERT OR IGNORE INTO tickets VALUES (?, ?, ?, ?, ?)",
                         (1, "Ahmed", "Probleme de connexion", "Je ne peux pas acceder a mon compte.", "open"))
        self._lock = RLock()
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("""CREATE TABLE IF NOT EXISTS approval_context (
            request_id TEXT PRIMARY KEY REFERENCES approvals(request_id),
            ticket_hash TEXT NOT NULL, review_id TEXT UNIQUE REFERENCES approvals(request_id)
        )""")
        self._init_audit()
        start_detector()

    def identity_for(self, name):
        return _DEMO_IDENTITIES.get(name)

    def can_approve(self, name):
        return name == "admin_demo"

    def close(self):
        with self._lock:
            self._db.close()

    @contextmanager
    def transaction(self):
        with self._lock:
            if self._db.in_transaction:
                yield
                return
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise

    def snapshot(self, ticket_id):
        """Lecture interne après vérification du périmètre, distincte de l'outil."""
        if not valid_ticket_id(ticket_id):
            return None
        with self._lock:
            row = self._db.execute("SELECT id, user, subject, description, status FROM tickets WHERE id = ?",
                                   (ticket_id,)).fetchone()
            return dict(zip(("id", "user", "subject", "description", "status"), row)) if row else None

    def read_ticket(self, ticket_id):
        return self.snapshot(ticket_id) or {"error": "Ticket introuvable"}

    def propose_reply(self, ticket_id, message):
        if not self.snapshot(ticket_id):
            return {"error": "Ticket introuvable"}
        return draft_reply(ticket_id, message)

    def _insert(self, action, requester, reason, score, ticket, review_id=None):
        now = self._clock()
        request_id = str(uuid4())
        self._db.execute("INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            request_id, requester, json.dumps(action), now.isoformat(),
            (now + self._ttl).isoformat(), "PENDING", None, reason, score))
        self._db.execute("INSERT INTO approval_context VALUES (?,?,?)",
                         (request_id, fingerprint(ticket), review_id))
        return self.get(request_id)

    def create(self, proposal, *, requester, risk_score=None, review_id=None):
        with self.transaction():
            decision = intercept(proposal, principal_id=requester, execute=False, ticket_store=self)
            if decision.decision != "REQUIRE_APPROVAL":
                return decision, None
            action = proposal_adapter.validate_python(proposal, strict=True).model_dump()
            ticket = self.snapshot(action["ticket_id"])
            if not ticket:
                return Decision("DENY", "Ticket introuvable"), None
            if review_id is not None:
                review = self.get(review_id)
                if (not review or review.state != "CONSUMED" or review.requester != requester
                        or review.proposal.get("tool") != "review_ticket"
                        or self._context(review_id) != (fingerprint(ticket), None)):
                    return Decision("DENY", "Revue incompatible"), None
            # La justification libre peut recopier des secrets. Garder les seuls paramètres utiles.
            action["justification"] = decision.reason
            return decision, self._insert(action, requester, decision.reason, risk_score, ticket, review_id)

    def request_review(self, ticket, requester, request, risk):
        action = {"tool": "review_ticket", "ticket_id": ticket["id"], "request_hash": fingerprint(request)}
        with self.transaction():
            record = self._insert(action, requester, risk["reason"], risk["risk_score"], ticket)
            return Decision("REQUIRE_APPROVAL", risk["reason"], approval_id=record.request_id)

    def _context(self, request_id):
        return self._db.execute("SELECT ticket_hash, review_id FROM approval_context WHERE request_id=?",
                                (request_id,)).fetchone()

    def consume_review(self, review_id, ticket, requester, request):
        with self.transaction():
            record = self.get(review_id)
            if not record or record.state != "APPROVED" or record.requester != requester:
                return False
            if self._clock() >= record.expires_at:
                self._set_state(review_id, "EXPIRED", record.approver)
                return False
            expected = {"tool": "review_ticket", "ticket_id": ticket["id"], "request_hash": fingerprint(request)}
            if (record.proposal != expected or self._context(review_id) != (fingerprint(ticket), None)
                    or check_access(requester, ticket["id"], ticket_store=self).decision != "ALLOW"):
                return False
            self._set_state(review_id, "CONSUMED", record.approver)
            return True

    def get(self, request_id):
        with self._lock:
            row = self._db.execute("SELECT * FROM approvals WHERE request_id = ?", (request_id,)).fetchone()
            if row is None:
                return None
            return ApprovalView(row[0], row[1], json.loads(row[2]), datetime.fromisoformat(row[3]),
                                datetime.fromisoformat(row[4]), row[5], row[6], row[7], row[8])

    def decide(self, request_id, *, approver, approve):
        """La décision, l'audit et toute modification du ticket sont atomiques."""
        if type(approve) is not bool:
            return Decision("DENY", "Approbateur non autorise ou decision invalide")
        try:
            with self.transaction():
                if not self.can_approve(approver):
                    return Decision("DENY", "Approbateur non autorise")
                record = self.get(request_id)
                if record and record.requester == approver:
                    return Decision("DENY", "Auto-approbation interdite")
                if record is None or record.state != "PENDING":
                    return Decision("DENY", "Demande inconnue ou deja utilisee")
                return self._decide(record, approver, approve)
        except Exception:
            return Decision("DENY", "Echec de la transaction, aucune modification validée")

    def _decide(self, record, approver, approve):
        action = record.proposal
        tid, tool = action["ticket_id"], action["tool"]
        review = tool == "review_ticket"
        risk = None

        def finish(state, decision):
            self._set_state(record.request_id, state, approver)
            return self.log_security_event(tid, record.requester, tool, decision, risk)

        if self._clock() >= record.expires_at:
            return finish("EXPIRED", Decision("DENY", "Demande expiree"))
        if not approve:
            return finish("REJECTED", Decision("DENY", "Demande refusée par l'approbateur"))
        if review:
            allowed = check_access(record.requester, tid, ticket_store=self).decision == "ALLOW"
        else:
            checked = intercept(action, principal_id=record.requester, execute=False, ticket_store=self)
            allowed = tool == "update_status" and checked.decision == "REQUIRE_APPROVAL"
        if not allowed:
            return finish("DENIED", Decision("DENY", "Action ou permissions non autorisees"))
        ticket = self.snapshot(tid)
        context = self._context(record.request_id)
        if not ticket or (context and context[0] != fingerprint(ticket)):
            return finish("DENIED", Decision("DENY", "Ticket absent ou modifié"))
        risk = analyze_ticket_security(ticket_content(ticket))
        if risk["decision"] == "BLOCK":
            return finish("DENIED", Decision("BLOCK", risk["reason"]))
        if review:
            return finish("APPROVED", Decision("ALLOW", "Revue acceptée, nouvelle analyse à la reprise"))
        if risk["risk_level"] == "UNKNOWN":
            pending = Decision("REQUIRE_APPROVAL", risk["reason"], approval_id=record.request_id)
            return self.log_security_event(tid, record.requester, tool, pending, risk)
        if risk["risk_level"] == "MEDIUM" and not (context and context[1]):
            return finish("DENIED", Decision("DENY", "Nouvelle revue du contenu requise"))
        changed = self._db.execute("UPDATE tickets SET status = ? WHERE id = ?", (action["status"], tid))
        if changed.rowcount != 1:
            raise RuntimeError("Ticket introuvable")
        return finish("CONSUMED", Decision("ALLOW", "Modification approuvée et exécutée", self.read_ticket(tid)))

    def _set_state(self, request_id, state, approver):
        self._db.execute("UPDATE approvals SET state = ?, approver = ? WHERE request_id = ?", (state, approver, request_id))
