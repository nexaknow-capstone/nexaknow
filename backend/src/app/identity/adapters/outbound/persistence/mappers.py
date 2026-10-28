from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.domain.users import Role, User


def user_to_record(user: User) -> UserRecord:
    return UserRecord(
        id=user.id,
        role=user.role.value,
        department=user.department,
        job_title=user.job_title,
        disabled_at=user.disabled_at,
    )


# Role(...) raises ValueError for an unknown stored role, and User validates
# the job title, so invalid data never becomes a domain User
def record_to_user(record: UserRecord) -> User:
    return User(
        id=record.id,
        role=Role(record.role),
        department=record.department,
        job_title=record.job_title,
        disabled_at=record.disabled_at,
    )
