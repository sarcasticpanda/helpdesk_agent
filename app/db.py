import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .settings import ROOT


MIGRATIONS = ROOT / "migrations"


def statements(script: str):
    """Split a SQL script into complete statements, keeping trigger bodies whole."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            yield buffer
            buffer = ""
    if buffer.strip() and not all(part.strip().startswith("--") or not part.strip() for part in buffer.splitlines()):
        raise ValueError("The migration ends with an incomplete statement.")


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

    def _enable_wal(self, attempts: int = 100) -> None:
        """Switch to WAL. SQLite can refuse this without waiting while another process holds a lock, so retry briefly."""
        for attempt in range(attempts):
            try:
                with self.connect() as db:
                    db.execute("PRAGMA journal_mode=WAL")
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc) or attempt == attempts - 1:
                    raise
                time.sleep(0.05)

    def schema_version(self) -> int:
        with self.connect() as db:
            return db.execute("PRAGMA user_version").fetchone()[0]

    def initialize(self) -> list[int]:
        """Apply numbered migrations newer than the database's recorded version. Return the numbers applied.

        Each migration runs in its own write transaction, and the version is read
        again after taking the lock, so two processes starting together can't both
        apply the same migration.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        applied = []
        self._enable_wal()
        for script in sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")):
            number = int(script.name[:3])
            with self.connect(write=True) as db:
                if db.execute("PRAGMA user_version").fetchone()[0] >= number:
                    continue
                for statement in statements(script.read_text(encoding="utf-8")):
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {number}")
            applied.append(number)
        return applied
