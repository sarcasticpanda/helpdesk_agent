import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .settings import ROOT


MIGRATIONS = ROOT / "migrations"


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self, *, write: bool = False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def initialize(self) -> None:
        """Apply numbered migrations newer than the database's recorded version."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            for script in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
                number = int(script.name[:3])
                if number > version:
                    # Each migration and its version bump commit together or not at all.
                    db.executescript(
                        f"BEGIN IMMEDIATE;\n{script.read_text(encoding='utf-8')}\nPRAGMA user_version = {number};\nCOMMIT;"
                    )
