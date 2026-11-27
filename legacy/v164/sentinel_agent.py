"""Inicializador mínimo para a Sentinela Local no login do Windows."""
from __future__ import annotations

import signal

from actions.local_sentinel import request_stop, run_background_agent


def _stop(_signum, _frame) -> None:
    request_stop()


def main() -> int:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    return run_background_agent()


if __name__ == "__main__":
    raise SystemExit(main())
