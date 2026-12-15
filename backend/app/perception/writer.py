"""Writing measurements to sensor_history in batches, on a thread of its own.

Producer / consumer: paho's thread only PUTS each measurement in a queue (instant),
and this writer thread TAKES them out and inserts them, one transaction for up to
100 rows or 1 second, whichever comes first. So:
  * paho never waits for the database (a slow insert cannot make it miss messages);
  * 7 sensors every 5 s cost one commit per second instead of 7 small ones.
If the database is unreachable, the batch is kept and retried; the queue has a maximum
size, so memory stays bounded even during a long outage.
"""

import logging
import queue
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass

from sqlalchemy import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import SensorHistory
from app.perception.messages import ParsedMeasurement

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]


@dataclass
class WriterStats:
    """Counters shown every minute by the service."""

    stored: int = 0
    dropped_queue_full: int = 0
    failed_attempts: int = 0


class HistoryWriter:
    """Queue + background thread that inserts measurements into sensor_history."""

    def __init__(
        self,
        session_factory: SessionFactory,
        batch_size: int = 100,
        flush_interval_s: float = 1.0,
        max_queue: int = 10_000,
    ) -> None:
        self._session_factory = session_factory
        self._batch_size = batch_size
        self._flush_interval_s = flush_interval_s
        self._queue: queue.Queue[ParsedMeasurement] = queue.Queue(maxsize=max_queue)
        self._pending: list[ParsedMeasurement] = []  # taken from the queue, not yet committed
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()  # protects the stats, written by two threads
        self._stats = WriterStats()

    # --- Producer side (paho's thread) -----------------------------------------

    def submit(self, measurement: ParsedMeasurement) -> bool:
        """Hand a measurement over. Never blocks; returns False if the queue is full."""
        try:
            self._queue.put_nowait(measurement)
            return True
        except queue.Full:
            with self._lock:
                self._stats.dropped_queue_full += 1
            return False

    # --- Consumer side (writer thread) -----------------------------------------

    def flush_once(self) -> int:
        """Take up to one batch from the queue and insert it. Returns the rows stored now.

        On a database error the batch stays in `_pending` and is retried next time.
        """
        while len(self._pending) < self._batch_size:
            try:
                self._pending.append(self._queue.get_nowait())
            except queue.Empty:
                break
        if not self._pending:
            return 0

        rows = [asdict(measurement) for measurement in self._pending]
        try:
            with self._session_factory() as session:
                # One INSERT with many rows, one transaction for the whole batch.
                session.execute(insert(SensorHistory), rows)
                session.commit()
        except SQLAlchemyError:
            with self._lock:
                self._stats.failed_attempts += 1
            logger.exception("Écriture de %d mesures impossible : nouvel essai dans %.0f s",
                             len(rows), self._flush_interval_s)
            return 0

        stored = len(self._pending)
        self._pending.clear()
        with self._lock:
            self._stats.stored += stored
        return stored

    def _run(self) -> None:
        while not self._stop.is_set():
            # Write as long as full batches are waiting, then sleep until the next round.
            while self.flush_once() == self._batch_size:
                pass
            self._stop.wait(self._flush_interval_s)

    # --- Life cycle --------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="history-writer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread, then write what is left (Ctrl+C must not lose the last second)."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        while self.flush_once() > 0:
            pass
        if self._pending or not self._queue.empty():
            logger.error("%d mesures non écrites à l'arrêt (base indisponible)",
                         len(self._pending) + self._queue.qsize())

    def stats(self) -> WriterStats:
        with self._lock:
            return WriterStats(**asdict(self._stats))
