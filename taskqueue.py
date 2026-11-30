"""Persistent FFmpeg task queue (SQLite in WAL mode).

Survives restarts: tasks that were queued stay queued; a task that was running when the Studio stopped is
re-queued once (attempt 2) and only then marked failed. Single consumer (the render worker thread), any
number of producers. Stdlib only.
"""
import sqlite3
import threading
import time
from pathlib import Path

MAX_ATTEMPTS = 2


class TaskQueue:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._cv = threading.Condition()
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, mode TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
                created REAL NOT NULL, started REAL, finished REAL, error TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS tasks_state ON tasks(state, id)")

    def _db(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.execute("PRAGMA busy_timeout=30000")
        return db

    # ------------------------------------------------------------ producers
    def put(self, item):
        project, mode = item
        with self._cv:
            with self._db() as db:
                db.execute("INSERT INTO tasks(project, mode, created) VALUES (?,?,?)", (Path(project).name, mode, time.time()))
            self._cv.notify()

    def qsize(self):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM tasks WHERE state='queued'").fetchone()[0]

    def pending_for(self, project):
        with self._db() as db:
            return [r[0] for r in db.execute("SELECT mode FROM tasks WHERE project=? AND state IN ('queued','running') ORDER BY id", (Path(project).name,))]

    def cancel_queued(self, project):
        with self._db() as db:
            name = Path(project).name
            modes = [r[0] for r in db.execute("SELECT mode FROM tasks WHERE project=? AND state='queued'", (name,))]
            db.execute("UPDATE tasks SET state='failed', finished=?, error='cancelado' WHERE project=? AND state='queued'",
                       (time.time(), name))
            return modes

    # ------------------------------------------------------------ consumer
    def get(self, timeout=None):
        """Block until a task is available; mark it running. Returns (id, project, mode)."""
        deadline = None if timeout is None else time.time() + timeout
        with self._cv:
            while True:
                with self._db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    row = db.execute("SELECT id, project, mode FROM tasks WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
                    if row:
                        db.execute("UPDATE tasks SET state='running', attempts=attempts+1, started=? WHERE id=?", (time.time(), row[0]))
                        db.execute("COMMIT")
                        return row
                    db.execute("COMMIT")
                wait = 5 if deadline is None else max(0, min(5, deadline - time.time()))
                if deadline is not None and wait == 0: return None
                self._cv.wait(wait)

    def done(self, tid):
        with self._db() as db:
            db.execute("UPDATE tasks SET state='done', finished=? WHERE id=?", (time.time(), tid))

    def failed(self, tid, error):
        with self._db() as db:
            db.execute("UPDATE tasks SET state='failed', finished=?, error=? WHERE id=?", (time.time(), str(error)[-1000:], tid))

    # ------------------------------------------------------------ recovery
    def recover(self):
        """Called once at startup. Returns (requeued, failed) lists of (project, mode)."""
        requeued, failed = [], []
        with self._db() as db:
            for tid, project, mode, attempts in db.execute(
                    "SELECT id, project, mode, attempts FROM tasks WHERE state='running'").fetchall():
                if attempts < MAX_ATTEMPTS:
                    db.execute("UPDATE tasks SET state='queued' WHERE id=?", (tid,)); requeued.append((project, mode))
                else:
                    db.execute("UPDATE tasks SET state='failed', finished=?, error='interrompido repetidamente' WHERE id=?",
                               (time.time(), tid)); failed.append((project, mode))
            # Keep the table small: forget finished tasks older than 30 days.
            db.execute("DELETE FROM tasks WHERE state IN ('done','failed') AND finished < ?", (time.time() - 30 * 86400,))
        return requeued, failed
