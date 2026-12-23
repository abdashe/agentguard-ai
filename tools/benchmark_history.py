"""Comparaison locale des requêtes S10 et S11, exclusivement en mémoire."""
from contextlib import closing
from statistics import median
from timeit import repeat

from app.store import Store


def measure():
    with closing(Store(":memory:")) as db:
        db._db.executemany(
            "INSERT INTO security_events VALUES(?, '2026-01-01', ?, ?, 'read_ticket', "
            "0.1, 'LOW', 'ALLOW', 'Test', 'simulation')",
            ((str(i), i, f"user{i % 200}") for i in range(20000)))

        def previous():
            return db.rows("""SELECT * FROM security_events WHERE (?='admin' OR user_id=?)
                AND (? IS NULL OR ticket_id=?) AND (? IS NULL OR decision=?)
                ORDER BY rowid DESC LIMIT ? OFFSET ?""",
                ("support", "user7", None, None, None, None, 50, 0))

        def current():
            return db.decision_page("user7", None, None, 50, 0)

        assert previous() == current() and len(current()) == 50
        for label, query in (("S10", previous), ("S11", current)):
            ms = median(repeat(query, number=20, repeat=7)) * 1000 / 20
            print(f"{label}   {ms:.3f} ms par page de 50 décisions")


if __name__ == "__main__":
    measure()
