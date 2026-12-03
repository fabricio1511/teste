"""SQLite local com revisoes imutaveis e concorrencia otimista."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid
from .dominio import Movement


def checksum(movement):
    return hashlib.sha256(json.dumps(movement, sort_keys=True, ensure_ascii=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class Conflict(ValueError):
    pass


class Library:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
                INSERT OR IGNORE INTO schema_migrations VALUES(1);
                CREATE TABLE IF NOT EXISTS movements(id TEXT PRIMARY KEY, revision INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS revisions(
                    movement_id TEXT NOT NULL REFERENCES movements(id), revision INTEGER NOT NULL,
                    data TEXT NOT NULL, checksum TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    PRIMARY KEY(movement_id,revision));
            """)
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def list(self):
        with self.connect() as db:
            rows = db.execute("SELECT r.* FROM revisions r JOIN movements m ON r.movement_id=m.id AND r.revision=m.revision ORDER BY r.created_at DESC LIMIT 500").fetchall()
            return [self._row(row) for row in rows]

    @staticmethod
    def _row(row):
        if row is None:
            raise KeyError("Movimento/revisao nao encontrado.")
        return {"id": row["movement_id"], "revision": row["revision"],
                "created_at": row["created_at"], "checksum": row["checksum"],
                "physical_approved": False, "movement": json.loads(row["data"])}

    def get(self, id, revision=None):
        with self.connect() as db:
            if revision is None:
                row = db.execute("SELECT r.* FROM revisions r JOIN movements m ON m.id=r.movement_id AND m.revision=r.revision WHERE m.id=?", (id,)).fetchone()
            else:
                row = db.execute("SELECT * FROM revisions WHERE movement_id=? AND revision=?", (id, revision)).fetchone()
            return self._row(row)

    def history(self, id):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM revisions WHERE movement_id=? ORDER BY revision DESC", (id,)).fetchall()
            if not rows:
                raise KeyError(id)
            return [self._row(row) for row in rows]

    def save(self, movement: Movement, id=None, expected=None):
        data = movement.model_dump()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if id is None:
                id, revision = str(uuid.uuid4()), 1
                db.execute("INSERT INTO movements VALUES(?,?)", (id, revision))
            else:
                row = db.execute("SELECT revision FROM movements WHERE id=?", (id,)).fetchone()
                if row is None:
                    raise KeyError(id)
                if expected != row["revision"]:
                    raise Conflict("Outra aba salvou uma revisao. Recarregue antes de editar.")
                revision = expected + 1
                db.execute("UPDATE movements SET revision=? WHERE id=?", (revision, id))
            db.execute("INSERT INTO revisions(movement_id,revision,data,checksum) VALUES(?,?,?,?)",
                       (id, revision, json.dumps(data, ensure_ascii=True, allow_nan=False), checksum(data)))
        return self.get(id, revision)

    def backup(self, target):
        with self.connect() as db:
            output = sqlite3.connect(target)
            try:
                db.backup(output)
            finally:
                output.close()

    def replace_expression(self, id, targets, initial, expected_checksum):
        """Substitui a pose ativa, sem criar revisoes; sequencias mantem historico."""
        if not id.startswith('historico-v56-'):
            raise ValueError('Somente expressoes prontas podem ser substituidas.')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT r.* FROM revisions r JOIN movements m ON m.id=r.movement_id AND m.revision=r.revision WHERE m.id=?',(id,)).fetchone()
            record=self._row(row)
            if record['checksum']!=expected_checksum:
                raise Conflict('Expressao mudou em outra aba; recarregue antes de salvar.')
            data=record['movement']
            frames=[{'time_ms':0,'targets':initial},{'time_ms':1000,'targets':targets}]
            if id=='historico-v56-piscar':
                frames +=[{'time_ms':1080,'targets':targets},{'time_ms':2080,'targets':initial}]
            data['keyframes']=frames
            db.execute("UPDATE revisions SET data=?,checksum=?,created_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE movement_id=? AND revision=?",
                       (json.dumps(data,ensure_ascii=True),checksum(data),id,record['revision']))
        return self.get(id)
