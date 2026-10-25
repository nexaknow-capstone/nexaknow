import logging
from collections.abc import Callable
from typing import Any

from app.identity.application.ports import Contact

logger = logging.getLogger(__name__)

# Clerk's user list accepts at most 500 ids per call; NexaKnow has a
# handful of users, so one page is enough for the MVP
MAX_IDS_PER_CALL = 500


# implements the ContactDirectory port with Clerk's Backend API, through
# the SDK already used for authentication (docs/decisions/0021). Read-only:
# it asks for names and primary emails and nothing else. Any Clerk failure
# is logged without details that could hold the secret and returns {}, so
# the Users screen still works with ids only
class ClerkContactDirectory:
    def __init__(self, list_users: Callable[[list[str]], list[Any]]):
        self._list_users = list_users

    def contacts_for(self, user_ids: list[str]) -> dict[str, Contact]:
        if not user_ids:
            return {}
        try:
            clerk_users = self._list_users(user_ids[:MAX_IDS_PER_CALL])
        except Exception as error:  # noqa: BLE001 - names are optional display data
            logger.warning("Clerk contact lookup failed: %s", type(error).__name__)
            return {}
        return {user.id: _contact(user) for user in clerk_users if getattr(user, "id", None)}


def _contact(user: Any) -> Contact:
    name = " ".join(part for part in (user.first_name, user.last_name) if part) or None
    email = next(
        (
            address.email_address
            for address in (user.email_addresses or [])
            if address.id == user.primary_email_address_id
        ),
        None,
    )
    return Contact(name=name or user.username or None, email=email)


# the real Clerk call; kept separate so tests can pass a stand-in
def clerk_user_lister(secret_key: str) -> Callable[[list[str]], list[Any]]:
    from clerk_backend_api import Clerk

    def list_users(user_ids: list[str]) -> list[Any]:
        with Clerk(bearer_auth=secret_key) as clerk:
            return clerk.users.list(
                request={"user_id": user_ids, "limit": len(user_ids)}
            ) or []

    return list_users


# no secret configured: names are simply unknown
class NoContactDirectory:
    def contacts_for(self, user_ids: list[str]) -> dict[str, Contact]:
        return {}
