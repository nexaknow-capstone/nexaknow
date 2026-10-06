from pathlib import Path

import pytest

from app.shared.infrastructure.config import (
    REPOSITORY_ENV_FILE,
    DatabaseConfigurationError,
    get_database_url,
    load_environment,
)
from app.shared.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)

VALID_URL = "postgresql+psycopg://app_user:secret-password@db.internal:5432/nexaknow"


def test_database_url_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", VALID_URL)

    assert get_database_url() == VALID_URL


def test_missing_database_url_is_rejected(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(DatabaseConfigurationError):
        get_database_url()


def test_url_with_another_driver_is_rejected_without_exposing_it(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app_user:secret-password@db/x")

    with pytest.raises(DatabaseConfigurationError) as error:
        get_database_url()

    assert "secret-password" not in str(error.value)


def test_engine_uses_postgresql_with_psycopg_without_connecting():
    engine = create_database_engine(VALID_URL)

    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"


def test_sessions_are_bound_to_the_engine():
    engine = create_database_engine(VALID_URL)
    session_factory = create_session_factory(engine)

    with session_factory() as session:
        assert session.get_bind() is engine


# removes DATABASE_URL for one test; setting it first makes pytest restore
# the original state afterwards, even if load_environment sets it again
def unset_database_url(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "placeholder")
    monkeypatch.delenv("DATABASE_URL")


def test_env_file_location_is_the_repository_root():
    backend_dir = Path(__file__).resolve().parents[2]

    assert REPOSITORY_ENV_FILE == backend_dir.parent / ".env"


def test_database_url_is_loaded_from_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(f"DATABASE_URL={VALID_URL}\n")
    unset_database_url(monkeypatch)

    load_environment(env_file)

    assert get_database_url() == VALID_URL


def test_real_environment_variable_wins_over_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql+psycopg://from-file/db\n")
    monkeypatch.setenv("DATABASE_URL", VALID_URL)

    load_environment(env_file)

    assert get_database_url() == VALID_URL


def test_missing_env_file_is_ignored(monkeypatch, tmp_path):
    unset_database_url(monkeypatch)

    load_environment(tmp_path / "does-not-exist.env")

    with pytest.raises(DatabaseConfigurationError):
        get_database_url()
