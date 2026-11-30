import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.adapters.inbound.api import router as ai_router
from app.audit.adapters.inbound.api import router as audit_router
from app.documents.adapters.inbound.api import router as documents_router
from app.documents.adapters.inbound.lifecycle_api import router as document_lifecycle_router
from app.documents.infrastructure.config import purge_worker_enabled
from app.documents.infrastructure.purge_worker import purge_worker
from app.knowledge.adapters.inbound.api import router as knowledge_router
from app.knowledge.infrastructure.config import indexing_enabled
from app.knowledge.infrastructure.indexing_runner import indexing_worker
from app.identity.adapters.inbound.api import router as identity_router
from app.shared.infrastructure.config import get_database_url
from app.shared.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)


# runs once: creates the database engine at startup and closes its
# connections at shutdown
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = create_database_engine(get_database_url())
    app.state.session_factory = create_session_factory(engine)
    # the purge worker (docs/decisions/0020) runs only when explicitly
    # enabled; tests and production keep it off until the restore drill
    workers = []
    if purge_worker_enabled():
        workers.append(asyncio.create_task(purge_worker(engine, app.state.session_factory)))
    # the knowledge indexer (docs/decisions/0022), also off unless enabled
    if indexing_enabled():
        workers.append(asyncio.create_task(indexing_worker(app.state.session_factory)))
    yield
    for worker in workers:
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
    engine.dispose()


# the Copilot's restricted answer diagnostics (docs/decisions/0032) are the
# only INFO lines printed; every other log keeps its current behaviour
_diagnostics = logging.getLogger("app.ai.diagnostics")
if not _diagnostics.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    _diagnostics.addHandler(_handler)
_diagnostics.setLevel(logging.INFO)

app = FastAPI(title="Secure Enterprise AI Copilot", lifespan=lifespan)
app.include_router(identity_router)
app.include_router(documents_router)
app.include_router(document_lifecycle_router)
app.include_router(knowledge_router)
app.include_router(ai_router)
app.include_router(audit_router)


# lets people and tooling confirm the backend is running;
# returns no system details
@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
