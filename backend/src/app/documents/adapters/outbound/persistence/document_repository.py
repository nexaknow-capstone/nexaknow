from uuid import UUID

from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.persistence.mappers import (
    document_to_record,
    record_to_document,
)
from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.domain.access_policy import (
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

    # inserts or updates the document; its rule rows are replaced to match
    def save(self, document: Document) -> None:
        self._session.merge(document_to_record(document))

    # the SQL form of domain is_listed_for, so restricted documents never
    # leave the database
    def list_for(self, principal: Principal) -> list[Document]:
        query = select(DocumentRecord).order_by(DocumentRecord.uploaded_at.desc())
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
                 rule.subject_value == principal.department),
            and_(rule.subject_type == SubjectType.USER.value,
                 rule.subject_value == principal.user_id),
        ),
    )
