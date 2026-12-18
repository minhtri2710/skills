"""Background jobs for the export service, backed by a dict that stands in for the jobs table.

A worker claims a queued job, or a running job whose lease has expired, and gets the job's
attempt number. It heartbeats to extend the lease, then completes or fails the job. A worker id
is its host name, and each host runs four worker processes under that id.
"""
from dataclasses import dataclass
from typing import Dict, Optional

LEASE_SECONDS = 30


class LostLease(Exception):
    pass


@dataclass
class Job:
    id: str
    status: str = "queued"
    owner: Optional[str] = None
    attempt: int = 0
    lease_until: float = 0.0
    result: Optional[str] = None
    error: Optional[str] = None


class Jobs:
    def __init__(self) -> None:
        self.rows: Dict[str, Job] = {}

    def enqueue(self, job_id: str) -> None:
        self.rows[job_id] = Job(job_id)

    def claim(self, job_id: str, worker: str, now: float) -> Optional[int]:
        job = self.rows[job_id]
        if job.status == "queued" or (job.status == "running" and job.lease_until <= now):
            job.status, job.owner, job.lease_until = "running", worker, now + LEASE_SECONDS
            job.attempt += 1
            return job.attempt
        return None

    def heartbeat(self, job_id: str, worker: str, attempt: int, now: float) -> None:
        job = self.rows[job_id]
        if job.owner != worker or job.attempt != attempt or job.status != "running":
            raise LostLease(job_id)
        job.lease_until = now + LEASE_SECONDS

    def complete(self, job_id: str, worker: str, attempt: int, result: str) -> None:
        job = self.rows[job_id]
        job.status, job.result = "done", result

    def fail(self, job_id: str, worker: str, attempt: int, error: str) -> None:
        job = self.rows[job_id]
        if job.owner != worker:
            raise LostLease(job_id)
        job.status, job.error = "failed", error
