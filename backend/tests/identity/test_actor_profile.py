import pytest

from app.identity.application.actor_profile import ActorProfile, get_actor_profile
from app.identity.application.get_current_user import UserNotProvisioned
from app.identity.domain.users import Role, User

MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")


# protects the cross-module contract: other modules get plain values from
# PostgreSQL, never Identity's domain objects
def test_profile_carries_role_and_department_as_plain_values(fake_users):
    profile = get_actor_profile(fake_users(MANAGER), "user_manager")

    assert profile == ActorProfile("user_manager", "manager", "finance")
    assert type(profile.role) is str


def test_unprovisioned_user_has_no_profile(fake_users):
    with pytest.raises(UserNotProvisioned):
        get_actor_profile(fake_users(MANAGER), "user_unknown")
