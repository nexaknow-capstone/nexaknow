import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.documents.infrastructure.config import DocumentConfigurationError, get_purge_run_time
from app.documents.infrastructure.dependencies import build_document_storage, build_purge_ledger
from app.documents.infrastructure.purge_runner import run_due_purges

logger = logging.getLogger(__name__)

# a fixed key for pg_try_advisory_lock: only one backend process acts as
# the purge scheduler at a time (docs/decisions/0020)
ADVISORY_LOCK_KEY = 20200020


# the next daily run at hour:minute UTC, strictly after now
def next_run_after(now: datetime, hour: int, minute: int) -> datetime:
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


def run_once(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    with engine.connect() as connection:
        locked = connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": ADVISORY_LOCK_KEY}
        ).scalar()
        if not locked:
            logger.info("another process is running purges; skipping this run")
            return
        try:
            outcomes = run_due_purges(
                session_factory, build_document_storage(), build_purge_ledger()
            )
            logger.info("purge run finished: %d due", len(outcomes))
        except DocumentConfigurationError as error:
            logger.error("purge run skipped: %s", error)
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": ADVISORY_LOCK_KEY})


# runs inside the backend (no cron, no separate server): once at startup to
# catch up overdue or interrupted purges, then daily at the configured UTC
# time. Database work runs in a thread so requests are never blocked
async def purge_worker(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    hour, minute = get_purge_run_time()
    while True:
        try:
            await asyncio.to_thread(run_once, engine, session_factory)
        except Exception:  # noqa: BLE001 - one bad run must not stop the worker
            logger.exception("purge run failed")
        now = datetime.now(UTC)
        await asyncio.sleep((next_run_after(now, hour, minute) - now).total_seconds())
