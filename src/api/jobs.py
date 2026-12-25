"""
Background ingestion jobs
=========================

``POST /ingest`` answers with a job id at once; the files are loaded (OCR
included), embedded and indexed afterwards. Jobs run one at a time on a single
worker thread, so index writes never overlap; queries keep running meanwhile
(the RAG pipeline's index lock lets searches and a write take turns).

Durable job records and optional recovery callbacks support replay after restart.
The queue is bounded and runs in one process; callbacks themselves are never serialized.
"""

import logging
import json
import os
import tempfile
from pathlib import Path
import re
import threading
import uuid
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.rag.knowledge_bases import DEFAULT_KB, valid_name

logger = logging.getLogger(__name__)

FINISHED = ("succeeded", "failed")
# Losing the manifest must never turn a new staged upload into a legacy one.
UPLOAD_PREFIX = "rag-ingest-v2-"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def upload_inventory(job) -> Tuple[List[str], Optional[Dict[str, str]]]:
    """Validate saved names and digests. Legacy uploads have no digest inventory."""
    names = job.get("files")
    if (not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("Invalid upload file inventory")
    directory = job.get("payload_dir")
    if "payload_manifest" not in job and not (isinstance(directory, str) and directory.startswith(UPLOAD_PREFIX)):
        return names, None
    manifest = job.get("payload_manifest")
    if (not directory or not isinstance(manifest, dict) or set(manifest) != {"kb", "sha256"}
            or manifest["kb"] != job["kb"]):
        raise ValueError("Invalid upload manifest")
    digests = manifest["sha256"]
    if (not isinstance(digests, dict) or set(digests) != set(names)
            or not all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in digests.values())):
        raise ValueError("Upload manifest does not match the job")
    return names, digests


class QueueFull(RuntimeError):
    """No more queued or running jobs are accepted."""


class IngestJobs:
    """Queue of indexing jobs run one by one in a background thread."""

    def __init__(self, max_jobs: int = 100, max_pending: int = 16,
                 state_path: Optional[str] = None, expose_errors: bool = True,
                 recover: Optional[Callable] = None):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingest")
        self._jobs: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.max_jobs = max(1, max_jobs)
        self.max_pending = max(1, max_pending)
        self.state_path = Path(state_path) if state_path else None
        self.expose_errors = expose_errors
        replay = []
        if self.state_path and self.state_path.exists():
            records = json.loads(self.state_path.read_text(encoding="utf-8"))
            # Finish checking the queue before a completed job can remove a
            # payload that a different record still expects to replay.
            ids, directories = set(), set()
            if not isinstance(records, list):
                raise ValueError("Invalid ingestion queue")
            for job in records:
                if not isinstance(job, dict) or not isinstance(job.get("job_id"), str):
                    raise ValueError("Invalid ingestion job")
                if job["job_id"] in ids:
                    raise ValueError("Duplicate ingestion job")
                ids.add(job["job_id"])
                if job.get("payload_dir"):
                    key = os.path.normcase(job["payload_dir"])
                    if key in directories:
                        raise ValueError("Duplicate ingestion payload")
                    directories.add(key)
                # Earlier single-collection deployments stored no destination.
                job.setdefault("kb", DEFAULT_KB)
                if not valid_name(job["kb"]):
                    raise ValueError("Invalid knowledge base in ingestion state")
            for job in records:
                if job["status"] not in FINISHED or (
                    job.get("recovering") and job["status"] == "failed"
                ):
                    if recover and job.get("payload_dir"):
                        try:
                            work, cleanup = recover(job)
                            job.update(status="queued", recovering=True, error=None, chunks=None,
                                       started_at=None, finished_at=None)
                            replay.append((job["job_id"], work, cleanup))
                        except Exception:
                            logger.exception("Cannot recover ingestion job")
                            job.update(status="failed", recovering=True,
                                       error="Recovery payload unavailable", finished_at=_now())
                    else:
                        job.update(status="failed", error="Interrupted by restart; resubmit upload",
                                   finished_at=_now(), recovering=bool(recover))
                elif job.get("payload_dir") and recover:
                    # A crash after completion was recorded but before cleanup
                    # must never execute the completed job a second time.
                    try:
                        _, cleanup = recover(job)
                        if cleanup:
                            cleanup()
                    except Exception:
                        logger.debug("Completed job payload already absent or inaccessible")
                    if not job.get("finished_at"):
                        job["finished_at"] = _now()
                self._jobs[job["job_id"]] = job
        self._forget_old_jobs()
        self._persist()
        for job_id, work, cleanup in replay:
            self._executor.submit(self._run, job_id, work, cleanup)

    @property
    def recovery_blocked(self) -> bool:
        with self._lock:
            return any(j.get("recovering") and j["status"] != "succeeded"
                       for j in self._jobs.values())

    def _persist(self):
        """Atomic replacement on the same filesystem; caller holds the lock."""
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.state_path.parent, prefix=".jobs-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(list(self._jobs.values()), handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.state_path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def submit(
        self,
        work: Callable[[], int],
        files: List[str],
        cleanup: Optional[Callable[[], None]] = None,
        payload_dir: Optional[str] = None,
        kb: str = DEFAULT_KB,
        payload_sha256: Optional[Dict[str, str]] = None,
    ) -> Tuple[Dict[str, Any], Future]:
        """
        Queue ``work`` (returns the number of chunks indexed).

        ``cleanup`` runs after the job whatever happens, e.g. to delete the
        uploaded files. Returns the job record and a future for callers that
        want to wait.
        """
        if not valid_name(kb):
            raise ValueError("Invalid ingestion knowledge base")
        job_id = uuid.uuid4().hex
        job = {
            "job_id": job_id,
            "kb": kb,
            "status": "queued",
            "files": list(files),
            "chunks": None,
            "error": None,
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "payload_dir": payload_dir,
            "recovering": False,
        }
        if payload_sha256 is not None:
            if not isinstance(payload_sha256, dict):
                raise ValueError("Invalid upload manifest")
            job["payload_manifest"] = {"kb": kb, "sha256": payload_sha256.copy()}
        if payload_dir or payload_sha256 is not None:
            upload_inventory(job)
        with self._lock:
            pending = sum(j["status"] not in FINISHED or not j.get("finished_at")
                          for j in self._jobs.values())
            if pending >= self.max_pending:
                raise QueueFull("Ingestion queue full")
            self._jobs[job_id] = job
            try:
                self._forget_old_jobs()
                self._persist()
                future = self._executor.submit(self._run, job_id, work, cleanup)
            except Exception:
                self._jobs.pop(job_id, None)
                self._persist()
                raise
            snapshot = self._snapshot(job)
        return snapshot, future

    @staticmethod
    def _snapshot(job):
        """Keep the private replay manifest in the durable record only."""
        snapshot = dict(job)
        snapshot.pop("payload_manifest", None)
        try:
            names, _ = upload_inventory(job)
        except ValueError:
            # A damaged job must remain inspectable without publishing filenames
            # under a potentially incorrect knowledge base or rewriting evidence.
            names = []
        snapshot["files"] = list(names)
        return snapshot

    def _run(self, job_id: str, work: Callable[[], int], cleanup: Optional[Callable[[], None]]) -> Dict[str, Any]:
        # A failed replay must not be overtaken by a newer revision. Otherwise
        # the next restart can apply the old upload last and lose the new one.
        with self._lock:
            job = self._jobs[job_id]
            if job.get("recovering"):
                for prior in self._jobs.values():
                    if prior is job:
                        break
                    if not prior.get("recovering") or prior["status"] == "succeeded":
                        continue
                    # On a destination mismatch, either name may be the
                    # original target. Never let a later write overtake it.
                    manifest = prior.get("payload_manifest")
                    if (prior["kb"] == job["kb"] or
                            isinstance(manifest, dict) and manifest.get("kb") == job["kb"]):
                        job.update(status="failed", error="Earlier ingestion recovery required",
                                   finished_at=_now())
                        self._persist()
                        return self._snapshot(job)
        # Persist the running state before work; on state-storage failure keep
        # the payload intact so startup can recover the last durable record.
        self._update(job_id, status="running", started_at=_now())
        try:
            chunks = work()
            self._update(job_id, status="succeeded", chunks=chunks)
        except Exception as e:
            if self.expose_errors:
                logger.exception(f"Ingest job {job_id} failed")
            else:
                logger.error("Ingest job %s failed (%s)", job_id, type(e).__name__)
            detail = f"{type(e).__name__}: {e}" if self.expose_errors else "Ingestion failed"
            self._update(job_id, status="failed", error=detail)
            # Failed recovery must retain the payload for an operator retry.
            if (self.get(job_id) or {}).get("recovering"):
                self._update(job_id, finished_at=_now())
                return self.get(job_id)
        if cleanup:
            try:
                cleanup()
            except Exception as e:
                logger.warning(f"Ingest job {job_id} cleanup failed: {e}")
        self._update(job_id, finished_at=_now())
        return self.get(job_id)

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(fields)
                self._persist()

    def _forget_old_jobs(self) -> None:
        """Drop the oldest finished records beyond max_jobs (caller holds the lock)."""
        excess = len(self._jobs) - self.max_jobs
        for job_id in [jid for jid, job in self._jobs.items()
                       if job["status"] in FINISHED and job.get("finished_at")
                       and not (job.get("recovering") and job["status"] == "failed")][:max(0, excess)]:
            del self._jobs[job_id]

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot(job) if job else None

    def list(self) -> List[Dict[str, Any]]:
        """Most recent first."""
        with self._lock:
            return [self._snapshot(job) for job in reversed(self._jobs.values())]

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)
