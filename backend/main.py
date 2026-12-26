"""Starts the backend: `python backend/main.py`."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.web import Services

HOST = "127.0.0.1"
SIGNALS = ("SIGTERM", "SIGINT")


def use_app_folder() -> None:
    """Python puts this file's folder first, where `settings` or `live` could hide an installed package."""
    here = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0] or ".").resolve() == here:
        del sys.path[0]
    if str(here.parent) not in sys.path:
        sys.path.insert(0, str(here.parent))


async def serve(services: Services, port: int) -> str:
    """Runs until a signal comes and returns its name."""
    import asyncio
    import signal

    from aiohttp import web

    from backend.web import make_app

    loop = asyncio.get_running_loop()
    stopped: asyncio.Future[str] = loop.create_future()

    def stop(name: str) -> None:
        if not stopped.done():
            services.stop_reason = name
            stopped.set_result(name)

    for name in SIGNALS:
        loop.add_signal_handler(getattr(signal, name), stop, name)
    runner = web.AppRunner(make_app(services), access_log=None, handle_signals=False, shutdown_timeout=5.0)
    try:
        await runner.setup()
        await web.TCPSite(runner, HOST, port).start()
        return await stopped
    except Exception as exc:
        services.stop_reason = type(exc).__name__
        raise
    finally:
        await runner.cleanup()
        for name in SIGNALS:
            loop.remove_signal_handler(getattr(signal, name))


def main() -> int:
    use_app_folder()
    # Before any other import: a warning while a module is compiled can name a full path.
    from backend import privacy

    privacy.start_logging()

    import logging

    log = logging.getLogger("kiro-voice")
    code, reason = 1, "crash"
    try:
        code, reason = _run(log)
    except Exception as exc:
        log.error("lifecycle: crash: %s: %s", type(exc).__name__, str(exc)[:200])
    finally:
        log.info("lifecycle: exit code=%d (%s)", code, reason)
    return code


def _run(log) -> tuple[int, str]:
    import asyncio
    import os

    from backend import privacy
    from backend.settings import Settings
    from backend.web import Services, read_port

    settings = Settings()
    scrubber = privacy.Scrubber(privacy.saved_secrets(settings.all_keys))
    privacy.start_logging(scrubber)

    port = read_port(os.environ.get("PORT", ""))
    missing = [name for name, there in (("PORT", port), ("KIROCREW_PROXY_SECRET", os.environ.get("KIROCREW_PROXY_SECRET")))
               if not there]
    if missing:
        log.error("lifecycle: cannot start, missing or unusable: %s", ", ".join(missing))
        return 2, "not started"

    async def start() -> str:
        return await serve(Services(settings=settings, scrubber=scrubber, port=port), port)

    return 0, asyncio.run(start())


if __name__ == "__main__":
    sys.exit(main())
