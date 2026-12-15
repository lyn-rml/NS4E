"""The perception service: MQTT -> sensor_history, and a signal window every 30 s.

Three threads, each with one job:
  * paho's network thread: receives messages, checks them, hands them to the writer
    (never touches the database itself, so it never waits);
  * the writer thread (HistoryWriter): batched INSERTs;
  * the window thread (here): every 30 s, a window per node; at once for a node whose
    event-driven sensor just published (at most once per 5 s).
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import paho.mqtt.client as mqtt
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings
from app.perception.directory import SensorDirectory
from app.perception.messages import InvalidTopicError, parse_payload, parse_topic
from app.perception.window import STEP, WINDOW, WindowConsumer, build_window
from app.perception.writer import HistoryWriter

logger = logging.getLogger(__name__)

DATA_FILTER = "ns4e/+/+/+/+/+/data"  # every measurement, and only measurements (7 levels)
CLIENT_ID = "ns4e-perception"         # unique on the broker: two clients with one id kick each other
STATS_EVERY_S = 60.0
# A window ends slightly in the past, so the writer (1 s batches) has stored its last values.
WRITER_LAG = timedelta(seconds=2)


class PerceptionService:
    """Owns the MQTT client, the writer and the window thread; start() then stop()."""

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Session],
        consumer: WindowConsumer,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._consumer = consumer
        self._directory = SensorDirectory(session_factory)
        self._writer = HistoryWriter(session_factory)
        self._stop = threading.Event()
        self._window_thread: threading.Thread | None = None
        # Nodes whose event-driven sensor just published; filled by paho, emptied by the window thread.
        self._urgent: set[int] = set()
        self._last_window: dict[int, float] = {}  # node -> monotonic time of its last window
        self._lock = threading.Lock()
        self._rejected = 0

        # CallbackAPIVersion.VERSION2: the current paho callback signatures (with reason codes).
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID, clean_session=True
        )
        self._client.username_pw_set(settings.mqtt_user, settings.mqtt_password)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)  # retry 1 s, 2 s, 4 s... up to 30 s
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    # --- Life cycle --------------------------------------------------------------

    def start(self) -> None:
        """Load the sensors, start writing, connect to the broker, start the windows.

        Raises:
            OSError: the broker cannot be reached at all (wrong host/port, Docker not started).
        """
        self._directory.reload()
        self._writer.start()
        self._client.connect(self._settings.mqtt_host, self._settings.mqtt_port, keepalive=30)
        self._client.loop_start()  # paho's network thread; it also reconnects by itself
        self._window_thread = threading.Thread(target=self._run_windows, name="signal-windows", daemon=True)
        self._window_thread.start()

    def stop(self) -> None:
        """Stop receiving first, then write what is left: no measurement lost on Ctrl+C."""
        self._stop.set()
        self._client.disconnect()
        self._client.loop_stop()
        if self._window_thread is not None:
            self._window_thread.join()
        self._writer.stop()
        self._log_stats()

    # --- MQTT callbacks (paho's thread) -------------------------------------------

    def _on_connect(self, client: mqtt.Client, userdata: object, flags: mqtt.ConnectFlags,
                    reason_code: mqtt.ReasonCode, properties: mqtt.Properties | None) -> None:
        if reason_code.is_failure:
            logger.error("Connexion MQTT refusée : %s (comptes MQTT du .env ?)", reason_code)
            return
        # Subscribed in on_connect, so a reconnection (clean session) subscribes again.
        client.subscribe(DATA_FILTER, qos=0)
        logger.info("Connecté au broker %s:%s, abonné à %s",
                    self._settings.mqtt_host, self._settings.mqtt_port, DATA_FILTER)

    def _on_disconnect(self, client: mqtt.Client, userdata: object, flags: mqtt.DisconnectFlags,
                       reason_code: mqtt.ReasonCode, properties: mqtt.Properties | None) -> None:
        if not self._stop.is_set():
            logger.warning("Connexion au broker perdue (%s) : reconnexion automatique", reason_code)

    def _on_message(self, client: mqtt.Client, userdata: object, message: mqtt.MQTTMessage) -> None:
        # An exception escaping a paho callback would stop the network thread: catch everything.
        try:
            self._handle(message.topic, message.payload)
        except Exception:
            logger.exception("Erreur en traitant un message sur %s", message.topic)

    def _handle(self, topic: str, body: bytes) -> None:
        try:
            address = parse_topic(topic)
        except InvalidTopicError as error:
            self._reject(str(error))
            return
        info = self._directory.resolve(address)
        if info is None:
            self._reject(f"topic refusé : {topic}")
            return
        self._writer.submit(parse_payload(info.sensor_id, body))
        if info.behavior == "evenementiel":
            with self._lock:
                self._urgent.add(info.node_id)

    def _reject(self, reason: str) -> None:
        with self._lock:
            self._rejected += 1
        logger.debug("Message ignoré : %s", reason)

    # --- Windows (window thread) ---------------------------------------------------

    def _run_windows(self) -> None:
        next_cycle = time.monotonic() + WINDOW.total_seconds()
        next_stats = time.monotonic() + STATS_EVERY_S
        while not self._stop.wait(1.0):  # wakes every second, or at once on stop
            now = time.monotonic()
            if now >= next_cycle:
                next_cycle += WINDOW.total_seconds()
                self._emit(self._directory.node_ids())
            else:
                self._emit(self._take_urgent(now))
            if now >= next_stats:
                next_stats += STATS_EVERY_S
                self._log_stats()

    def _take_urgent(self, now: float) -> set[int]:
        """Nodes flagged by an event-driven sensor, at most one window per 5 s each."""
        with self._lock:
            ready = {node for node in self._urgent
                     if now - self._last_window.get(node, float("-inf")) >= STEP.total_seconds()}
            self._urgent -= ready
        return ready

    def _emit(self, node_ids: set[int]) -> None:
        end = datetime.now(UTC) - WRITER_LAG
        for node_id in sorted(node_ids):
            try:
                with self._session_factory() as session:
                    window = build_window(session, node_id, end)
                self._consumer.consume(window)
            except SQLAlchemyError:
                logger.exception("Fenêtre du nœud %s impossible à construire", node_id)
                continue
            with self._lock:
                self._last_window[node_id] = time.monotonic()

    def _log_stats(self) -> None:
        stats = self._writer.stats()
        with self._lock:
            rejected = self._rejected
        logger.info("Bilan : %d mesures écrites, %d refusées, %d perdues (file pleine), %d échecs d'écriture",
                    stats.stored, rejected, stats.dropped_queue_full, stats.failed_attempts)
