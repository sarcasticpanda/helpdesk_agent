"""Background jobs: small functions the app runs every few seconds, such as sending queued emails and webhooks.

A job is ``job(database, settings) -> None``. It claims due work, does it, and
records the result, so a restart only delays the work. The loop runs one job at
a time in a worker thread, and an error in one job is logged without stopping
the others. Tests call the job functions directly instead of starting the loop.
"""

import asyncio
import logging
from collections.abc import Callable

from starlette.concurrency import run_in_threadpool

LOGGER = logging.getLogger("helpdesk")
JOBS: list[tuple[str, Callable]] = []
INTERVAL_SECONDS = 3.0


def job(name: str):
    def register(function: Callable) -> Callable:
        if all(existing is not function for _, existing in JOBS):
            JOBS.append((name, function))
        return function
    return register


async def run_jobs(database, settings, interval: float = INTERVAL_SECONDS) -> None:
    while True:
        for name, function in list(JOBS):
            try:
                await run_in_threadpool(function, database, settings)
            except Exception:
                LOGGER.exception("background job failed job=%s", name)
        await asyncio.sleep(interval)
