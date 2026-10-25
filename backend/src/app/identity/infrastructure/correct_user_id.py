"""Operator command: correct a stored user id to the real Clerk user id.

Dry run by default: every check runs inside a transaction that is rolled
back, so nothing is written. Add --apply to commit the change and its two
audit events.

Usage (from backend/, with DATABASE_URL set):
    python -m app.identity.infrastructure.correct_user_id \\
        --actor <super_admin_clerk_id> \\
        --old-json '"<exact current id, spaces included>"' \\
        --new <real_clerk_user_id> \\
        --expect-role <super_admin|manager|employee> \\
        --expect-department <department> \\
        [--apply]

--old-json takes a JSON string literal, so leading or trailing spaces in
the current id are explicit and survive the shell.
"""
import argparse
import json
import sys
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.application.ports import AuditLog
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.correct_user_id import (
    UserIdCorrectionRefused,
    correct_user_id,
)
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.domain.users import InvalidUserId, Role, User
from app.shared.infrastructure.config import get_database_url
from app.shared.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)


# one transaction: committed only with apply=True and only if every step
# succeeds; any exception leaves the session without a commit, which rolls
# back the id change and both audit events. A refused actor's denial is
# committed on its own when applying, as the API does
def run_correction(
    session_factory: sessionmaker[Session],
    actor_id: str,
    old_id: str,
    new_id: str,
    expected_role: Role,
    expected_department: str,
    apply: bool,
    audit_log: Callable[[Session], AuditLog] = SqlAlchemyAuditLog,
) -> User:
    with session_factory() as session:
        try:
            user = correct_user_id(
                SqlAlchemyUserRepository(session),
                audit_log(session),
                actor_id,
                old_id,
                new_id,
                expected_role,
                expected_department,
            )
        except UserManagementDenied:
            if apply:
                session.commit()
            raise
        if apply:
            session.commit()
        else:
            session.rollback()
    return user


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.identity.infrastructure.correct_user_id",
        description="Correct a stored user id to the real Clerk user id.",
    )
    parser.add_argument("--actor", required=True)
    parser.add_argument("--old-json", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--expect-role", required=True, choices=[r.value for r in Role])
    parser.add_argument("--expect-department", required=True)
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        old_id = json.loads(args.old_json)
    except json.JSONDecodeError:
        old_id = None
    if not isinstance(old_id, str):
        print('--old-json must be a JSON string, for example \'" user_abc"\'')
        return 2

    mode = "APPLY" if args.apply else "DRY RUN (nothing will be written)"
    print(f"{mode}: {old_id!r} -> {args.new!r} "
          f"(expected {args.expect_role}/{args.expect_department})")
    engine = create_database_engine(get_database_url())
    try:
        user = run_correction(
            create_session_factory(engine),
            args.actor,
            old_id,
            args.new,
            Role(args.expect_role),
            args.expect_department,
            args.apply,
        )
    except UserManagementDenied:
        print("Refused: the actor is not a provisioned Super Admin")
        return 1
    except UserNotFound:
        print("Refused: no user has exactly that old id")
        return 1
    except (InvalidUserId, UserIdCorrectionRefused) as refusal:
        print(f"Refused: {refusal}")
        return 1
    except IntegrityError:
        print("Refused: the new id already belongs to a user")
        return 1
    finally:
        engine.dispose()

    verb = "Corrected" if args.apply else "Would correct"
    print(f"{verb}: {old_id!r} -> {user.id!r} ({user.role.value}/{user.department}, "
          f"job title {user.job_title!r})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
