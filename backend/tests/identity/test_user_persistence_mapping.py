import pytest

from app.identity.adapters.outbound.persistence.mappers import (
    record_to_user,
    user_to_record,
)
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.domain.users import Role, User


def test_user_survives_round_trip_through_record():
    user = User(id="user-1", role=Role.MANAGER, department="finance")

    assert record_to_user(user_to_record(user)) == user


def test_role_is_stored_as_enum_value_text():
    user = User(id="user-1", role=Role.SUPER_ADMIN, department="it")

    assert user_to_record(user).role == "super_admin"


def test_unknown_stored_role_is_rejected():
    record = UserRecord(id="user-1", role="owner", department="it")

    with pytest.raises(ValueError):
        record_to_user(record)


def test_users_table_requires_every_column():
    table = UserRecord.__table__

    assert table.name == "users"
    assert [column.name for column in table.primary_key] == ["id"]
    assert all(not column.nullable for column in table.columns)
