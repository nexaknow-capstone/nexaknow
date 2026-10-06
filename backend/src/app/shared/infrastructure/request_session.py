from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session


# FastAPI dependency: one session per request, always closed afterwards;
# the session factory is created once at startup in main.py
def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session
