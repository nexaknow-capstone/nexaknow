import os
from pathlib import Path

from dotenv import load_dotenv

REQUIRED_DATABASE_SCHEME = "postgresql+psycopg://"

# the local .env lives at the repository root, five levels above this file
# (backend/src/app/shared/infrastructure/config.py)
REPOSITORY_ENV_FILE = Path(__file__).resolve().parents[5] / ".env"


class DatabaseConfigurationError(Exception):
    pass


# loads local development settings from a .env file, if it exists.
# Variables already set in the environment always win, so real server
# configuration is never replaced by the file; values are never printed
def load_environment(env_file: Path = REPOSITORY_ENV_FILE) -> None:
    load_dotenv(env_file, override=False)


load_environment()


# reads the connection URL from the server environment; credentials are
# never hard-coded, and error messages never include the URL because it
# contains the database password
def get_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise DatabaseConfigurationError("DATABASE_URL is not set")
    if not url.startswith(REQUIRED_DATABASE_SCHEME):
        raise DatabaseConfigurationError(
            f"DATABASE_URL must start with {REQUIRED_DATABASE_SCHEME}"
        )
    return url
