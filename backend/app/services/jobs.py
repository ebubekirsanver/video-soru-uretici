"""Süreç içi iş kuyruğu (Görev 48): uzun üretimler istek açık beklemeden, tek işçiyle sırayla yapılır.

İşler yalnızca bellektedir: sunucu yeniden başlarsa süren ve bekleyen işler kaybolur (bilinen sınır).
Bu dosya işin ne yaptığını bilmez; çalıştıracağı işlevi routers_jobs.py verir.
"""

import logging
import secrets
from collections import deque
from dataclasses import dataclass, field
from threading import Lock, Thread
from typing import Callable, Literal

logger = logging.getLogger(__name__)

JobKind = Literal["summary", "questions"]
KEEP_FINISHED = 200  # bellekte tutulan bitmiş iş sayısı


class JobError(Exception):
    """Kullanıcıya gösterilebilecek hata; `detail` iç ayrıntı içermemelidir."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


@dataclass
class Job:
    kind: JobKind
    video_id: str
    run: Callable[["Job"], str | None] | None  # sonuç kimliğini döndürür
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    status: Literal["queued", "running", "done", "failed"] = "queued"
    result_id: str | None = None
    error: JobError | None = None
    charged: bool = False  # günlük haktan düşüldü mü (yalnızca paylaşım modu)

    @property
    def active(self) -> bool:
        return self.status in ("queued", "running")


class JobRunner:
    def __init__(self):
        self._lock = Lock()
        self._jobs: dict[str, Job] = {}  # ekleme sırasıyla
        self._queue: deque[Job] = deque()
        self._worker: Thread | None = None

    def submit(self, kind: JobKind, video_id: str, run: Callable[[Job], str | None],
               admit: Callable[[list[Job]], None] = lambda active: None) -> Job:
        """İşi sıraya koyar. Aynı video ve tür için süren iş varsa onu döndürür.

        `admit` süren işlerin listesini alır, yeni işi reddetmek için hata fırlatır; süren iş döndürülürken çağrılmaz.
        """
        with self._lock:
            active = [job for job in self._jobs.values() if job.active]
            for job in active:
                if (job.kind, job.video_id) == (kind, video_id):
                    return job
            admit(active)
            job = Job(kind, video_id, run)
            self._store(job)
            self._queue.append(job)
            if self._worker is None:
                # daemon: sunucu kapatılırken süren model çağrısı kapanmayı bekletmesin
                self._worker = Thread(target=self._work, name="is-kuyrugu", daemon=True)
                self._worker.start()
            return job

    def add_done(self, kind: JobKind, video_id: str, result_id: str) -> Job:
        """Model çağrısı gerektirmeyen istek: sıraya girmeden bitmiş iş olarak yazılır."""
        with self._lock:
            job = Job(kind, video_id, None, status="done", result_id=result_id)
            self._store(job)
            return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def active(self, video_id: str) -> list[Job]:
        with self._lock:
            return [job for job in self._jobs.values() if job.active and job.video_id == video_id]

    def _store(self, job: Job) -> None:
        self._jobs[job.id] = job
        finished = [j.id for j in self._jobs.values() if not j.active]
        for job_id in finished[: max(0, len(finished) - KEEP_FINISHED)]:
            del self._jobs[job_id]

    def _work(self) -> None:
        while True:
            with self._lock:
                if not self._queue:
                    self._worker = None  # sıradaki iş yeni iş parçacığı açar
                    return
                job = self._queue.popleft()
                job.status = "running"
            result, error = None, None
            try:
                result = job.run(job)
            except JobError as exc:
                error = exc
            except Exception:  # işçi durmasın; ayrıntı yalnızca sunucu günlüğünde
                logger.exception("İş beklenmeyen bir hatayla durdu (%s, %s)", job.kind, job.video_id)
                error = JobError(500, "Sunucuda beklenmeyen bir hata oluştu.")
            with self._lock:
                job.result_id, job.error, job.run = result, error, None
                job.status = "failed" if error else "done"


runner = JobRunner()
