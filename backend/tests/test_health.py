import logging

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_reports_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# only the restricted answer diagnostics (docs/decisions/0032) print INFO;
# every other application logger keeps Python's defaults
def test_only_the_answer_diagnostics_logger_prints_info():
    diagnostics = logging.getLogger("app.ai.diagnostics")

    assert diagnostics.level == logging.INFO
    assert len(diagnostics.handlers) == 1
    for other in ("app", "app.knowledge.infrastructure.indexing_runner", "app.documents.infrastructure.purge_worker"):
        assert logging.getLogger(other).handlers == []
        assert logging.getLogger(other).level == logging.NOTSET


