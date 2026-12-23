"""SQLite identity, ticket scope and sessions for the API only."""
import hashlib
import hmac
import os
import secrets
from datetime import timedelta
from pathlib import Path

from security.approvals import ApprovalService

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "agentguard.sqlite3"
SESSION_SECONDS = 3600
ROLES = {
    "viewer": ["tickets:read", "agent:read"],
    "support": ["tickets:read", "tickets:write", "agent:read", "agent:draft", "status:request"],
    "admin": ["users:manage", "tickets:read_all", "tickets:write", "tickets:assign", "approvals:decide",
              "audit:read", "alerts:manage", "stats:read"],
}


def database_path():
    return os.environ.get("AGENTGUARD_DB", str(DEFAULT_DB))


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Store(ApprovalService):
    def __init__(self, db_path, **kwargs):
        super().__init__(db_path=db_path, seed_demo=False, **kwargs)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                username TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('admin','support','viewer')),
                active INTEGER NOT NULL DEFAULT 1, salt BLOB NOT NULL, verifier BLOB NOT NULL,
                failures INTEGER NOT NULL DEFAULT 0, retry_after TEXT
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES accounts(username),
                expires TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ticket_access (
                username TEXT NOT NULL REFERENCES accounts(username), ticket_id INTEGER NOT NULL REFERENCES tickets(id),
                PRIMARY KEY(username,ticket_id)
            );
            CREATE TABLE IF NOT EXISTS acknowledgments (
                alert_id TEXT PRIMARY KEY REFERENCES alerts(alert_id), actor TEXT NOT NULL, acknowledged_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS api_logs (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, actor TEXT NOT NULL,
                operation TEXT NOT NULL, target TEXT
            );
            CREATE INDEX IF NOT EXISTS events_by_ticket ON security_events(ticket_id);
            CREATE INDEX IF NOT EXISTS events_by_user ON security_events(user_id);
            CREATE INDEX IF NOT EXISTS approvals_by_requester ON approvals(requester,state);
        """)

    def decision_page(self, owner, ticket_id, decision, limit, offset):
        """Les clauses constantes permettent à SQLite d'utiliser les index."""
        filters = []
        params = []
        for clause, value in (("user_id=?", owner), ("ticket_id=?", ticket_id), ("decision=?", decision)):
            if value is not None:
                filters.append(clause)
                params.append(value)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        return self.rows("SELECT * FROM security_events" + where +
                         " ORDER BY rowid DESC LIMIT ? OFFSET ?", [*params, limit, offset])

    def rows(self, sql, args=()):
        with self._lock:
            cursor = self._db.execute(sql, args)
            fields = [c[0] for c in cursor.description]
            return [dict(zip(fields, row)) for row in cursor]

    def one(self, sql, args=()):
        rows = self.rows(sql, args)
        return rows[0] if rows else None

    def log(self, actor, operation, target=None):
        # Only internal labels and validated identifiers, never HTTP payloads.
        self._db.execute("INSERT INTO api_logs(created_at,actor,operation,target) VALUES(?,?,?,?)",
                         (self._clock().isoformat(), actor, operation, target))

    def log_denial(self, name, path_template):
        with self.transaction():
            self.log(name, "access_denied", path_template)

    def add_account(self, username, role, password, actor=None):
        salt = secrets.token_bytes(16)
        verifier = derive(password, salt)
        with self.transaction():
            if actor is not None and not self.can_approve(actor):
                raise PermissionError
            if actor is None and self.one("SELECT 1 FROM accounts LIMIT 1"):
                raise ValueError("La base contient déjà des comptes.")
            self._db.execute("INSERT INTO accounts(username,role,salt,verifier) VALUES(?,?,?,?)",
                             (username, role, salt, verifier))
            self.log(actor or username, "user_created", username)

    def identity_for(self, name):
        with self._lock:
            account = self.one("SELECT role FROM accounts WHERE username=? AND active=1", (name,))
            if account:
                account["tickets"] = {r[0] for r in self._db.execute(
                    "SELECT ticket_id FROM ticket_access WHERE username=?", (name,))}
            return account

    def can_approve(self, name):
        return bool(self.one("SELECT 1 FROM accounts WHERE username=? AND active=1 AND role='admin'", (name,)))

    def login(self, name, password, *, replacement=None, session_token=None):
        account = self.one("SELECT * FROM accounts WHERE username=?", (name,))
        now = self._clock()
        if account and (account["retry_after"] or "") > now.isoformat():
            return None
        candidate = derive(password, account["salt"] if account else bytes(16))
        if replacement is not None:
            salt = secrets.token_bytes(16)
            verifier = derive(replacement, salt)
        with self.transaction():
            if replacement is not None:
                current = self.session(session_token)
                if not current or current["username"] != name:
                    return None
            row = self.one("SELECT * FROM accounts WHERE username=?", (name,))
            if not row or not row["active"] or (row["retry_after"] or "") > now.isoformat():
                self.log("unknown", "login_failed")
                return None
            if not hmac.compare_digest(candidate, row["verifier"]):
                attempts = row["failures"] + 1
                retry = (now + timedelta(minutes=5)).isoformat() if attempts >= 5 else None
                self._db.execute("UPDATE accounts SET failures=?,retry_after=? WHERE username=?",
                                 (0 if retry else attempts, retry, name))
                self.log(name, "login_failed")
                return None
            self._db.execute("UPDATE accounts SET failures=0,retry_after=NULL WHERE username=?", (name,))
            if replacement is not None:
                self._db.execute("UPDATE accounts SET salt=?, verifier=? WHERE username=?", (salt, verifier, name))
                self._db.execute("DELETE FROM sessions WHERE username=?", (name,))
                self.log(name, "password_changed")
                return True
            self._db.execute("DELETE FROM sessions WHERE expires<=?", (now.isoformat(),))
            token = secrets.token_urlsafe(32)
            expires = (now + timedelta(seconds=SESSION_SECONDS)).isoformat()
            self._db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), name, expires))
            self.log(name, "login")
            return {"access_token": token, "token_type": "bearer", "expires_in": SESSION_SECONDS}

    def session(self, token):
        return self.one("""SELECT username,role FROM sessions JOIN accounts USING(username)
                           WHERE token_hash=? AND expires>? AND active=1""",
                        (digest(token), self._clock().isoformat()))

    def expire_pending(self):
        self._db.execute("""UPDATE approvals SET state='EXPIRED'
                            WHERE state IN ('PENDING','APPROVED') AND expires_at<=?""",
                         (self._clock().isoformat(),))
