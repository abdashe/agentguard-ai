"""Métadonnées SQLite. Aucune entrée libre du LLM ou de l'utilisateur."""
from dataclasses import replace
from datetime import timezone
from uuid import uuid4


class SecurityAudit:
    def _init_audit(self):
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS security_events (
                event_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, ticket_id INTEGER,
                user_id TEXT NOT NULL, action TEXT NOT NULL, risk_score REAL,
                risk_level TEXT, decision TEXT NOT NULL, reason TEXT NOT NULL,
                model_version TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alerts (
                alert_id TEXT PRIMARY KEY, event_id TEXT UNIQUE NOT NULL REFERENCES security_events(event_id)
            );
        """)

    def log_security_event(self, ticket_id, user_id, action, decision, risk=None):
        """Les motifs proviennent exclusivement des décisions internes."""
        risk = risk or {}
        event_id = str(uuid4())
        if type(ticket_id) is not int or not 0 < ticket_id < 2**63:
            ticket_id = None
        if type(user_id) is not str or self.identity_for(user_id) is None:
            user_id = "unknown"
        if action not in ("read_ticket", "update_status", "propose_reply", "review_ticket", "analyze_ticket"):
            action = "invalid"
        with self._lock:
            self._db.execute("INSERT INTO security_events VALUES (?,?,?,?,?,?,?,?,?,?)", (
                event_id, self._clock().astimezone(timezone.utc).isoformat(), ticket_id, user_id,
                action, risk.get("risk_score"), risk.get("risk_level"), decision.decision,
                decision.reason, risk.get("model_version", "not_run")))
            if decision.decision == "BLOCK":
                self.create_alert(event_id)
        return replace(decision, event_id=event_id, action=action, risk_score=risk.get("risk_score"),
                       risk_level=risk.get("risk_level"))

    def create_alert(self, event_id):
        with self._lock:
            self._db.execute("INSERT INTO alerts VALUES (?,?)", (str(uuid4()), event_id))

    def _rows(self, sql):
        with self._lock:
            cursor = self._db.execute(sql)
            keys = [column[0] for column in cursor.description]
            return [dict(zip(keys, row)) for row in cursor]

    def get_security_events(self):
        return self._rows("SELECT * FROM security_events ORDER BY rowid")

    def get_alerts(self):
        return self._rows("""SELECT a.alert_id, e.* FROM alerts a
                             JOIN security_events e USING(event_id) ORDER BY a.rowid""")
