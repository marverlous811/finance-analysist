"""SQLite transactions for the queue, document registry and audit trail."""

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

MIGRATIONS = Path(__file__).with_name("migrations")
TERMINAL = ("SUCCEEDED", "PARTIALLY_SUCCEEDED", "FAILED", "CANCELLED")


class RepoError(RuntimeError):
    """A repository error that can be exposed without database details."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class Repository:
    """Use short transactions and close connections after every operation."""

    def __init__(self, database: Path):
        self.database = database
        database.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            migrations = sorted(MIGRATIONS.glob("[0-9]*.sql"))
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(migrations):
                raise RuntimeError("The worker database requires a newer release")
            for migration in migrations[version:]:
                db.executescript(migration.read_text(encoding="utf-8"))

    @contextmanager
    def _connection(self, *, write: bool = False):
        db = sqlite3.connect(self.database, timeout=0.5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _audit(db, task_id: str | None, event: str, **details) -> None:
        db.execute(
            "INSERT INTO audit_events(task_id,event,details_json,created_at) VALUES(?,?,?,?)",
            (task_id, event, _json(details), time.time()),
        )

    def recover(self, task_id: str | None = None) -> None:
        """Requeue interrupted work within its original attempt budget."""
        with self._connection(write=True) as db:
            rows = db.execute(
                "SELECT id,cancel_requested FROM tasks WHERE status='RUNNING' AND (? IS NULL OR id=?)",
                (task_id, task_id),
            ).fetchall()
            for row in rows:
                current = row["id"]
                now = time.time()
                if row["cancel_requested"]:
                    self._cancel_pending(db, current, now, include_running=True)
                else:
                    db.execute(
                        """UPDATE task_items
                           SET status=CASE WHEN attempt_count < max_attempts THEN 'QUEUED' ELSE 'FAILED' END,
                               error_code='TASK_INTERRUPTED',retryable=1,updated_at=?,next_retry_at=NULL
                           WHERE task_id=? AND status='RUNNING'""",
                        (now, current),
                    )
                self._resolve_task(db, current, row["cancel_requested"], now)
                self._audit(db, current, "recovered")

    def enqueue(
        self, owner: str, requests: list[dict], max_attempts: int, *, batch: bool
    ) -> str:
        payload = _json(requests)
        kind = "BATCH" if batch else "IMPORT"
        keys = [
            request["idempotency_key"]
            for request in requests
            if request.get("idempotency_key")
        ]
        if len(keys) != len(set(keys)):
            raise RepoError("IDEMPOTENCY_CONFLICT")
        with self._connection(write=True) as db:
            existing = self._existing_task(db, owner, keys, payload, kind)
            if existing:
                return existing
            now = time.time()
            task_id = str(uuid4())
            db.execute(
                """INSERT INTO tasks(id,owner,type,status,request_json,max_attempts,created_at,updated_at)
                   VALUES(?,?,?,'QUEUED',?,?,?,?)""",
                (task_id, owner, kind, payload, max_attempts, now, now),
            )
            for position, request in enumerate(requests):
                self._enqueue_item(
                    db, task_id, owner, position, request, max_attempts, now
                )
            self._audit(db, task_id, "queued", item_count=len(requests))
            return task_id

    @staticmethod
    def _existing_task(
        db, owner: str, keys: list[str], payload: str, kind: str
    ) -> str | None:
        if not keys:
            return None
        placeholders = ",".join("?" for _ in keys)
        rows = db.execute(
            f"""SELECT t.id,t.request_json,t.type FROM idempotency_keys AS k
                JOIN tasks AS t ON t.id=k.task_id WHERE k.owner=? AND k.key IN ({placeholders})""",
            (owner, *keys),
        ).fetchall()
        if not rows:
            return None
        if (
            len(rows) != len(keys)
            or len({row["id"] for row in rows}) != 1
            or rows[0]["request_json"] != payload
            or rows[0]["type"] != kind
        ):
            raise RepoError("IDEMPOTENCY_CONFLICT")
        return rows[0]["id"]

    @staticmethod
    def _enqueue_item(db, task_id, owner, position, request, max_attempts, now) -> None:
        item_id = str(uuid4())
        payload = _json(request)
        db.execute(
            """INSERT INTO task_items(id,task_id,position,request_json,status,max_attempts,created_at,updated_at)
               VALUES(?,?,?,?,'QUEUED',?,?,?)""",
            (item_id, task_id, position, payload, max_attempts, now, now),
        )
        if key := request.get("idempotency_key"):
            db.execute(
                """INSERT INTO idempotency_keys(owner,key,request_hash,task_id,item_id) VALUES(?,?,?,?,?)""",
                (
                    owner,
                    key,
                    hashlib.sha256(payload.encode()).hexdigest(),
                    task_id,
                    item_id,
                ),
            )

    def claim(self) -> str | None:
        with self._connection(write=True) as db:
            now = time.time()
            row = db.execute(
                """UPDATE tasks SET status='RUNNING',attempt_count=attempt_count+1,
                          started_at=COALESCE(started_at,?),updated_at=?,next_retry_at=NULL
                   WHERE id=(SELECT id FROM tasks WHERE status='QUEUED'
                             OR (status='RETRY_WAIT' AND next_retry_at<=?)
                             ORDER BY created_at,id LIMIT 1)
                   RETURNING id""",
                (now, now, now),
            ).fetchone()
            if row:
                self._audit(db, row["id"], "claimed")
                return row["id"]
        return None

    def claim_item(self, task_id: str) -> dict | None:
        with self._connection(write=True) as db:
            now = time.time()
            row = db.execute(
                """UPDATE task_items SET status='RUNNING',attempt_count=attempt_count+1,
                          updated_at=?,next_retry_at=NULL,processing_stage='VALIDATING'
                   WHERE id=(SELECT i.id FROM task_items i JOIN tasks t ON t.id=i.task_id
                             WHERE i.task_id=? AND t.status='RUNNING' AND t.cancel_requested=0
                             AND (i.status='QUEUED' OR (i.status='RETRY_WAIT' AND i.next_retry_at<=?))
                             ORDER BY i.position LIMIT 1)
                   RETURNING id,request_json,attempt_count,max_attempts,checkpoint_json""",
                (now, task_id, now),
            ).fetchone()
            if row:
                self._audit(db, task_id, "item_claimed", item_id=row["id"])
                return {
                    "id": row["id"],
                    "request": json.loads(row["request_json"]),
                    "attempt_count": row["attempt_count"],
                    "max_attempts": row["max_attempts"],
                    "checkpoint": json.loads(row["checkpoint_json"] or "null"),
                }
        return None

    def stage(self, item_id: str, stage: str) -> None:
        with self._connection(write=True) as db:
            task_id = db.execute(
                "UPDATE task_items SET processing_stage=?,updated_at=? WHERE id=? RETURNING task_id",
                (stage, time.time(), item_id),
            ).fetchone()[0]
            self._audit(db, task_id, "stage", item_id=item_id, stage=stage)

    def finish_item(
        self,
        item_id: str,
        *,
        document_id: str | None = None,
        result: dict | None = None,
        error_code: str | None = None,
        retryable: bool = False,
        next_retry_at: float | None = None,
    ) -> str:
        with self._connection(write=True) as db:
            item = db.execute(
                """SELECT task_id,i.attempt_count,i.max_attempts,t.cancel_requested
                   FROM task_items i JOIN tasks t ON t.id=i.task_id WHERE i.id=?""",
                (item_id,),
            ).fetchone()
            status = "SUCCEEDED"
            if error_code == "TASK_CANCELLED" or (
                error_code is not None and item["cancel_requested"]
            ):
                status = "CANCELLED"
                error_code = "TASK_CANCELLED"
                retryable = False
            elif error_code is not None:
                status = "FAILED"
                if (
                    retryable
                    and next_retry_at is not None
                    and item["attempt_count"] < item["max_attempts"]
                ):
                    status = "RETRY_WAIT"
            db.execute(
                """UPDATE task_items SET status=?,document_id=?,result_json=?,error_code=?,retryable=?,
                   next_retry_at=?,updated_at=? WHERE id=?""",
                (
                    status,
                    document_id,
                    _json(result) if result is not None else None,
                    error_code,
                    int(retryable),
                    next_retry_at if status == "RETRY_WAIT" else None,
                    time.time(),
                    item_id,
                ),
            )
            self._audit(
                db,
                item["task_id"],
                "item_finished",
                item_id=item_id,
                status=status,
                error_code=error_code,
            )
            return status

    def finish_task(self, task_id: str) -> str:
        with self._connection(write=True) as db:
            row = db.execute(
                "SELECT cancel_requested FROM tasks WHERE id=?", (task_id,)
            ).fetchone()
            return self._resolve_task(db, task_id, row["cancel_requested"], time.time())

    def _resolve_task(self, db, task_id: str, cancelled: bool, now: float) -> str:
        rows = db.execute(
            "SELECT status,next_retry_at FROM task_items WHERE task_id=?", (task_id,)
        ).fetchall()
        states = {row["status"] for row in rows}
        next_at = None
        if cancelled:
            status = "CANCELLED"
        elif states == {"SUCCEEDED"}:
            status = "SUCCEEDED"
        elif "QUEUED" in states:
            status = "QUEUED"
        elif "RETRY_WAIT" in states:
            status = "RETRY_WAIT"
            next_at = min(
                row["next_retry_at"] for row in rows if row["next_retry_at"] is not None
            )
        elif "SUCCEEDED" in states:
            status = "PARTIALLY_SUCCEEDED"
        else:
            status = "FAILED"
        db.execute(
            "UPDATE tasks SET status=?,updated_at=?,completed_at=?,next_retry_at=? WHERE id=?",
            (status, now, now if status in TERMINAL else None, next_at, task_id),
        )
        self._audit(db, task_id, "task_progress", status=status)
        return status

    def cancel(self, owner: str, task_id: str) -> dict:
        with self._connection(write=True) as db:
            task = self._owned(db, owner, task_id)
            if task["status"] not in TERMINAL:
                now = time.time()
                db.execute(
                    "UPDATE tasks SET cancel_requested=1,updated_at=? WHERE id=?",
                    (now, task_id),
                )
                self._cancel_pending(db, task_id, now)
                if task["status"] != "RUNNING":
                    self._resolve_task(db, task_id, True, now)
                self._audit(db, task_id, "cancel_requested")
        return self.status(owner, task_id)

    @staticmethod
    def _cancel_pending(
        db, task_id: str, now: float, *, include_running: bool = False
    ) -> None:
        db.execute(
            """UPDATE task_items SET status='CANCELLED',error_code='TASK_CANCELLED',retryable=0,
               next_retry_at=NULL,updated_at=? WHERE task_id=?
               AND (status IN ('QUEUED','RETRY_WAIT') OR (? AND status='RUNNING'))""",
            (now, task_id, include_running),
        )

    def retry(self, owner: str, task_id: str) -> dict:
        with self._connection(write=True) as db:
            task = self._owned(db, owner, task_id)
            if task["status"] not in (
                "FAILED",
                "PARTIALLY_SUCCEEDED",
                "RETRY_WAIT",
                "CANCELLED",
            ):
                raise RepoError("TASK_NOT_RETRYABLE")
            now = time.time()
            updated = db.execute(
                """UPDATE task_items SET status='QUEUED',attempt_count=0,next_retry_at=NULL,
                          error_code=NULL,retryable=0,updated_at=?
                   WHERE task_id=? AND status IN ('FAILED','RETRY_WAIT') AND retryable=1""",
                (now, task_id),
            )
            if not updated.rowcount:
                raise RepoError("TASK_NOT_RETRYABLE")
            db.execute(
                """UPDATE tasks SET status='QUEUED',cancel_requested=0,completed_at=NULL,
                          next_retry_at=NULL,updated_at=? WHERE id=?""",
                (now, task_id),
            )
            self._audit(db, task_id, "retry_requested")
        return self.status(owner, task_id)

    @staticmethod
    def _owned(db, owner: str, task_id: str):
        row = db.execute(
            "SELECT * FROM tasks WHERE id=? AND owner=?",
            (task_id, owner),
        ).fetchone()
        if row is None:
            raise RepoError("TASK_NOT_FOUND")
        return row

    def status(self, owner: str, task_id: str) -> dict:
        with self._connection() as db:
            task = self._owned(db, owner, task_id)
            rows = db.execute(
                "SELECT status,COUNT(*) AS count FROM task_items WHERE task_id=? GROUP BY status",
                (task_id,),
            ).fetchall()
        result = {
            key: task[key]
            for key in (
                "id",
                "type",
                "status",
                "attempt_count",
                "max_attempts",
                "created_at",
                "started_at",
                "completed_at",
                "next_retry_at",
            )
        }
        result["progress"] = {row["status"]: row["count"] for row in rows}
        return result

    def result(self, owner: str, task_id: str) -> dict:
        with self._connection() as db:
            task = self._owned(db, owner, task_id)
            rows = db.execute(
                """SELECT id,status,processing_stage,attempt_count,error_code,retryable,result_json
                   FROM task_items WHERE task_id=? ORDER BY position""",
                (task_id,),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["retryable"] = bool(item["retryable"])
            item["result"] = json.loads(item.pop("result_json") or "null")
            items.append(item)
        return {"task_id": task_id, "status": task["status"], "items": items}

    def queue_depth(self) -> dict[str, int]:
        with self._connection() as db:
            rows = db.execute(
                """SELECT status,COUNT(*) AS count FROM tasks
                   WHERE status IN ('QUEUED','RETRY_WAIT','RUNNING') GROUP BY status"""
            ).fetchall()
        return {row["status"].lower(): row["count"] for row in rows}

    def cancelled(self, task_id: str) -> bool:
        with self._connection() as db:
            row = db.execute(
                "SELECT cancel_requested FROM tasks WHERE id=?", (task_id,)
            ).fetchone()
            return bool(row and row["cancel_requested"])

    def get_reservation(self, folder_id: str, sha256: str) -> str | None:
        with self._connection() as db:
            row = db.execute(
                "SELECT file_id FROM drive_reservations WHERE folder_id=? AND sha256=?",
                (folder_id, sha256),
            ).fetchone()
            return row["file_id"] if row else None

    def save_reservation(self, folder_id: str, sha256: str, file_id: str) -> None:
        with self._connection(write=True) as db:
            db.execute(
                "INSERT INTO drive_reservations(folder_id,sha256,file_id,created_at) VALUES(?,?,?,?)",
                (folder_id, sha256, file_id, time.time()),
            )

    def upload_session(self, file_id: str) -> str | None:
        with self._connection() as db:
            row = db.execute(
                "SELECT session_url FROM drive_reservations WHERE file_id=?", (file_id,)
            ).fetchone()
            return row["session_url"] if row else None

    def save_upload_session(self, file_id: str, session_url: str | None) -> None:
        with self._connection(write=True) as db:
            db.execute(
                "UPDATE drive_reservations SET session_url=? WHERE file_id=?",
                (session_url, file_id),
            )

    def invalidate_file(self, folder_id: str, sha256: str, file_id: str) -> None:
        """Retire stale metadata and its reservation without changing task outcomes."""
        with self._connection(write=True) as db:
            identity = (folder_id, sha256, file_id)
            db.execute(
                """UPDATE task_items SET document_id=NULL WHERE document_id IN
                   (SELECT id FROM documents WHERE folder_id=? AND sha256=? AND drive_file_id=?)""",
                identity,
            )
            db.execute(
                "DELETE FROM documents WHERE folder_id=? AND sha256=? AND drive_file_id=?",
                identity,
            )
            db.execute(
                "DELETE FROM drive_reservations WHERE folder_id=? AND sha256=? AND file_id=?",
                identity,
            )
            self._audit(db, None, "document_invalidated", drive_file_id=file_id)

    def checkpoint(self, item_id: str, pdf: dict) -> None:
        with self._connection(write=True) as db:
            row = db.execute(
                "SELECT task_id,checkpoint_json FROM task_items WHERE id=?",
                (item_id,),
            ).fetchone()
            if row["checkpoint_json"] is not None:
                if row["checkpoint_json"] != _json(pdf):
                    raise RepoError("SOURCE_CHANGED")
                return
            db.execute(
                "UPDATE task_items SET checkpoint_json=?,updated_at=? WHERE id=?",
                (_json(pdf), time.time(), item_id),
            )
            self._audit(db, row["task_id"], "download_checkpoint", item_id=item_id)

    def find_document(self, folder_id: str, sha256: str) -> dict | None:
        with self._connection() as db:
            row = db.execute(
                "SELECT * FROM documents WHERE folder_id=? AND sha256=?",
                (folder_id, sha256),
            ).fetchone()
            return _document_row(row) if row else None

    def save_document(self, document: dict) -> None:
        values = {
            **document,
            "metadata_json": _json(document["metadata"]),
            "now": time.time(),
        }
        with self._connection(write=True) as db:
            db.execute(
                """INSERT INTO documents(id,source_url,filename,mime_type,size_bytes,sha256,destination,
                   folder_id,drive_file_id,drive_file_url,metadata_json,page_count,created_at,updated_at)
                   VALUES(:id,:source_url,:filename,:mime_type,:size_bytes,:sha256,:destination,
                   :folder_id,:drive_file_id,:drive_file_url,:metadata_json,:page_count,:now,:now)""",
                values,
            )
            self._audit(db, None, "document_saved", document_id=document["id"])

    def documents(
        self, aliases: dict[str, str], filters: dict, limit: int, offset: int
    ) -> list[dict]:
        if not aliases:
            return []
        where, parameters = _scope(aliases)
        if destination := filters.get("destination"):
            if destination not in aliases:
                return []
            where += " AND folder_id=?"
            parameters.append(aliases[destination])
        for key in ("ticker", "year", "period", "document_type"):
            if key in filters:
                where += " AND json_extract(metadata_json,?)=?"
                parameters.extend((f"$.{key}", filters[key]))
        with self._connection() as db:
            rows = db.execute(
                f"SELECT * FROM documents WHERE {where} ORDER BY created_at DESC,id LIMIT ? OFFSET ?",
                [*parameters, limit, offset],
            ).fetchall()
            return [_document_row(row, aliases) for row in rows]

    def document(self, aliases: dict[str, str], document_id: str) -> dict | None:
        if not aliases:
            return None
        where, parameters = _scope(aliases)
        with self._connection() as db:
            row = db.execute(
                f"SELECT * FROM documents WHERE {where} AND id=?",
                [*parameters, document_id],
            ).fetchone()
            return _document_row(row, aliases) if row else None


def _scope(aliases: dict[str, str]) -> tuple[str, list[str]]:
    placeholders = ",".join("?" for _ in aliases)
    return f"folder_id IN ({placeholders})", list(aliases.values())


def _document_row(row: sqlite3.Row, aliases: dict[str, str] | None = None) -> dict:
    document = dict(row)
    document["metadata"] = json.loads(document.pop("metadata_json"))
    if aliases is not None:
        document["destination"] = next(
            alias
            for alias, folder in aliases.items()
            if folder == document["folder_id"]
        )
    return document
