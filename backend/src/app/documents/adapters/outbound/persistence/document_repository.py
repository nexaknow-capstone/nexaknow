import string
from uuid import UUID

from datetime import datetime

from sqlalchemy import ColumnElement, and_, delete, exists, func, or_, select
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.persistence.mappers import (
    document_to_record,
    record_to_document,
    record_to_request,
    request_to_record,
)
from app.documents.adapters.outbound.persistence.models import (
    DeletionRequestRecord,
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.domain.deletion import DeletionRequest, PurgeState, RequestStatus
from app.documents.domain.access_policy import (
    DEPARTMENT_WHITESPACE,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import Document, DocumentStatus


# implements the DocumentRepository port with SQLAlchemy; it never commits,
# so the caller controls the transaction
class SqlAlchemyDocumentRepository:
    def __init__(self, session: Session):
        self._session = session

    def get(self, document_id: UUID) -> Document | None:
        record = self._session.get(DocumentRecord, document_id)
        return record_to_document(record) if record else None

    # SELECT ... FOR UPDATE: a second reviewer waits for the first one's
    # commit and then reads the reviewed status
    def get_for_update(self, document_id: UUID) -> Document | None:
        record = self._session.get(DocumentRecord, document_id, with_for_update=True)
        return record_to_document(record) if record else None

    def get_for_update_skip_locked(self, document_id: UUID) -> Document | None:
        record = self._session.scalars(
            select(DocumentRecord)
            .where(DocumentRecord.id == document_id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        ).first()
        return record_to_document(record) if record else None

    def delete(self, document_id: UUID) -> None:
        self._session.execute(delete(DocumentRecord).where(DocumentRecord.id == document_id))
        self._session.expunge_all()

    def list_deleted(self) -> list[Document]:
        query = (
            select(DocumentRecord)
            .where(DocumentRecord.deleted_at.is_not(None))
            .order_by(DocumentRecord.deleted_at.desc())
        )
        return [record_to_document(r) for r in self._session.scalars(query)]

    def list_purge_due(self, now: datetime, interrupted_before: datetime) -> list[UUID]:
        record = DocumentRecord
        due = and_(
            record.deleted_at.is_not(None),
            or_(
                and_(
                    record.purge_state == PurgeState.SCHEDULED.value,
                    or_(record.purge_after <= now, record.purge_requested_at.is_not(None)),
                ),
                record.purge_state == PurgeState.FAILED.value,
                and_(
                    record.purge_state == PurgeState.IN_PROGRESS.value,
                    record.last_purge_attempt_at <= interrupted_before,
                ),
            ),
        )
        query = select(record.id).where(due).order_by(record.purge_after)
        return list(self._session.scalars(query))

    # inserts or updates the document; its rule rows are replaced to match
    def save(self, document: Document) -> None:
        self._session.merge(document_to_record(document))

    # the SQL form of domain is_listed_for, so restricted documents never
    # leave the database
    def list_for(self, principal: Principal) -> list[Document]:
        # soft-deleted documents are never listed, for any role (0020)
        query = (
            select(DocumentRecord)
            .where(DocumentRecord.deleted_at.is_(None))
            .order_by(DocumentRecord.uploaded_at.desc())
        )
        if principal.role is not ActorRole.SUPER_ADMIN:
            query = query.where(_listed_for(principal))
        return [record_to_document(r) for r in self._session.scalars(query)]


def _listed_for(principal: Principal) -> ColumnElement[bool]:
    # approved documents: can_view, where an applicable deny always wins
    visible = and_(
        DocumentRecord.status == DocumentStatus.APPROVED.value,
        _has_applicable_rule(principal, RuleEffect.ALLOW),
        ~_has_applicable_rule(principal, RuleEffect.DENY),
    )
    if principal.role is ActorRole.MANAGER:
        # any other status: only the Manager who uploaded the document
        visible = or_(
            visible,
            and_(
                DocumentRecord.status != DocumentStatus.APPROVED.value,
                DocumentRecord.uploaded_by == principal.user_id,
            ),
        )
    return visible


# the SQL form of access_policy.canonical_department, step for step: trim
# the same ASCII whitespace, then lowercase only A-Z. PostgreSQL's own
# trim() and lower() differ from Python's, so they are not used; a stored
# rule written "Finance" still matches, as it does in the domain
def _canonical_department(column: ColumnElement[str]) -> ColumnElement[str]:
    return func.translate(
        func.btrim(column, DEPARTMENT_WHITESPACE), string.ascii_uppercase, string.ascii_lowercase
    )


# the SQL form of AccessRule.applies_to: a rule of this effect naming the
# caller's role, department or user id
def _has_applicable_rule(principal: Principal, effect: RuleEffect) -> ColumnElement[bool]:
    rule = DocumentAccessRuleRecord
    return exists().where(
        rule.document_id == DocumentRecord.id,
        rule.effect == effect.value,
        or_(
            and_(rule.subject_type == SubjectType.ROLE.value,
                 rule.subject_value == principal.role.value),
            and_(rule.subject_type == SubjectType.DEPARTMENT.value,
                 _canonical_department(rule.subject_value) == principal.department),
            and_(rule.subject_type == SubjectType.USER.value,
                 rule.subject_value == principal.user_id),
        ),
    )


# implements DeletionRequestRepository with SQLAlchemy; never commits
class SqlAlchemyDeletionRequestRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, request: DeletionRequest) -> None:
        self._session.add(request_to_record(request))
        self._session.flush()

    def save(self, request: DeletionRequest) -> None:
        self._session.merge(request_to_record(request))
        self._session.flush()

    def get_for_update(self, request_id: UUID) -> DeletionRequest | None:
        record = self._session.get(DeletionRequestRecord, request_id, with_for_update=True)
        return record_to_request(record) if record else None

    def pending_for(self, document_id: UUID) -> DeletionRequest | None:
        record = self._session.scalars(
            select(DeletionRequestRecord).where(
                DeletionRequestRecord.document_id == document_id,
                DeletionRequestRecord.status == RequestStatus.PENDING.value,
            )
        ).first()
        return record_to_request(record) if record else None

    def list_pending(self) -> list[DeletionRequest]:
        query = (
            select(DeletionRequestRecord)
            .where(DeletionRequestRecord.status == RequestStatus.PENDING.value)
            .order_by(DeletionRequestRecord.requested_at)
        )
        return [record_to_request(r) for r in self._session.scalars(query)]

    def list_by_requester(self, user_id: str) -> list[DeletionRequest]:
        query = (
            select(DeletionRequestRecord)
            .where(DeletionRequestRecord.requested_by == user_id)
            .order_by(DeletionRequestRecord.requested_at.desc())
        )
        return [record_to_request(r) for r in self._session.scalars(query)]
