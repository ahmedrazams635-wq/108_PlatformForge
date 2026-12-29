"""Provisioning worker: `python -m app.worker`."""

import logging
import signal
import threading

from app.core.config import get_settings
from app.core.db import session_factory
from app.core.logging import configure_logging
from app.services.executors import build_executor
from app.services.integrations import Vault
from app.services.provisioning import run_once


def main() -> None:
    configure_logging()
    settings = get_settings()
    executor = build_executor(settings)
    vault = Vault(settings)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    log = logging.getLogger("platformforge.worker")
    log.info("worker started with %s executor", executor.mode)
    while not stop.is_set():
        try:
            with session_factory()() as db:
                busy = run_once(db, executor, settings, vault)
        except Exception:
            log.exception("worker loop error")
            busy = False
        if not busy:
            stop.wait(2)


if __name__ == "__main__":
    main()
