"""Entry point: `python -m app.perception` (from the backend/ folder).

Starts the perception service and runs until Ctrl+C (SIGINT) or SIGTERM, then stops
cleanly: the last measurements are written before exiting.
"""

import logging
import signal
import sys
import threading

from app.config import get_settings
from app.db import SessionLocal
from app.perception.service import PerceptionService
from app.perception.window import LogWindowConsumer


def main() -> int:
    """Run the service; returns the process exit code."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    settings = get_settings()
    if not settings.mqtt_password:
        logging.error("MQTT_BACKEND_PASSWORD manque dans .env (voir .env.example).")
        return 1

    service = PerceptionService(settings, SessionLocal, LogWindowConsumer())
    stopped = threading.Event()
    # Ctrl+C and `kill` both just raise a flag; the main thread does the clean stop.
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())

    try:
        service.start()
    except OSError as error:
        logging.error("Broker MQTT injoignable sur %s:%s (%s) : docker compose up -d ?",
                      settings.mqtt_host, settings.mqtt_port, error)
        return 1

    logging.info("Perception démarrée : fenêtre de signal toutes les 30 s. Ctrl+C pour arrêter.")
    stopped.wait()
    logging.info("Arrêt de la perception…")
    service.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
