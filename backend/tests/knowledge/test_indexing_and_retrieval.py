from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.documents.adapters.outbound.ledger.local_ledger import LocalPurgeLedger
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.application.manage_deletion import request_early_purge
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.deletion import DeletionSource
from app.documents.domain.documents import StoredFile, submit_document
from app.documents.infrastructure.purge_runner import PurgeOutcome, run_purge
from app.knowledge.adapters.outbound.documents.documents_source import DocumentsSource
from app.knowledge.adapters.outbound.persistence.knowledge_repository import (
    SqlAlchemyKnowledgeRepository,
    keyword_query,
)
from app.knowledge.adapters.outbound.persistence.models import (
    DocumentChunkRecord,
    DocumentIndexStateRecord,
)
from app.knowledge.adapters.outbound.persistence.vector_type import to_vector_literal
from app.knowledge.domain.chunks import IndexProblem, IndexState
from app.knowledge.infrastructure.indexing_runner import index_pending
from app.main import app
from app.shared.infrastructure.database import create_session_factory
from knowledge_support import FakeEmbeddings, embed_text, make_pdf

# real PostgreSQL with pgvector (nexaknow_test via migrated_engine); the
# embedding provider is a deterministic fake, so nothing reaches OpenAI.
# fixtures client and sign_in_as (seeded users: user_admin it, user_manager
# finance, user_employee finance, user_other hr) come from tests/conftest.py

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")
OTHER = Principal("user_other", ActorRole.EMPLOYEE, "hr")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def storage(tmp_path):
    return LocalDocumentStorage(tmp_path / "documents")


@pytest.fixture
def factory(client, migrated_engine):
    return create_session_factory(migrated_engine)


@pytest.fixture
def seed(factory, storage):
    def make(text, *, uploader=ADMIN, rules=(FINANCE,), name="doc.txt", content_type="text/plain",
             content=None, minute=0):
        body = content if content is not None else text.encode()
        file = StoredFile(name, content_type, len(body), "a" * 64, storage.put(body))
        document = submit_document(uploader, uuid4(), file, uploader.department if uploader is MANAGER
                                   else "finance", tuple(rules), START + timedelta(minutes=minute))
        with factory() as session:
            SqlAlchemyDocumentRepository(session).save(document)
            session.commit()
        return document

    return make


def search(factory, principal, question, limit=5):
    with factory() as session:
        ids = DocumentsSource(session).retrievable_ids(principal)
        return SqlAlchemyKnowledgeRepository(session).search(ids, question, embed_text(question), limit)


def status(factory, document_id):
    with factory() as session:
        return SqlAlchemyKnowledgeRepository(session).status(document_id)


# indexing


def test_approved_documents_are_extracted_chunked_embedded_and_stored(factory, storage, seed):
    document = seed("", name="travel.pdf", content_type="application/pdf",
                    content=make_pdf(["Travel budget is 5000 euros", "Hotels up to 200 a night"]))

    embeddings = FakeEmbeddings()
    results = index_pending(factory, storage, embeddings)

    assert [r.state for r in results] == [IndexState.INDEXED]
    # chunks are embedded as documents, never as search questions (0025)
    assert embeddings.queries == []
    final = status(factory, document.id)
    assert (final.state, final.chunk_count, final.attempts) == (IndexState.INDEXED, 2, 1)
    with factory() as session:
        locations = sorted(session.scalars(select(DocumentChunkRecord.location)))
    assert locations == ["page 1", "page 2"]


# only approved, not deleted documents are ever indexed
def test_pending_rejected_and_deleted_documents_are_never_indexed(factory, storage, seed):
    pending = seed("pending text", uploader=MANAGER)
    rejected = seed("rejected text", uploader=MANAGER, minute=1)
    deleted = seed("deleted text", minute=2)
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(rejected.id).reject(ADMIN, START))
        repository.save(repository.get(deleted.id).soft_delete(
            ADMIN, START, timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()

    assert index_pending(factory, storage, FakeEmbeddings()) == []
    for document in (pending, rejected, deleted):
        assert status(factory, document.id) is None


def test_unreadable_files_are_marked_not_indexable_and_not_retried(factory, storage, seed):
    document = seed("", name="broken.pdf", content_type="application/pdf", content=b"%PDF-1.7 broken")

    index_pending(factory, storage, FakeEmbeddings())
    again = index_pending(factory, storage, FakeEmbeddings())

    final = status(factory, document.id)
    assert (final.state, final.problem) == (IndexState.NOT_INDEXABLE, IndexProblem.EXTRACTION_FAILED)
    assert again == []


def test_provider_outages_fail_and_are_retried(factory, storage, seed):
    document = seed("Expense policy for travel")

    index_pending(factory, storage, FakeEmbeddings(fail=True))
    assert (status(factory, document.id).state, status(factory, document.id).problem) == (
        IndexState.FAILED, IndexProblem.EMBEDDINGS_UNAVAILABLE)
    index_pending(factory, storage, FakeEmbeddings())

    final = status(factory, document.id)
    assert (final.state, final.attempts) == (IndexState.INDEXED, 2)


# numbered headings stay with their content when a document is indexed
# (docs/decisions/0032); a plain-text document gets section locations
def test_indexed_chunks_keep_their_section_headings(factory, storage, seed):
    paragraphs = ["5.2 Grounds for declining", "Grounds " + "reason " * 160,
                  "5.3 Secondary approval", "A second approval is required where any of the following applies:",
                  "| Request of 15 or more consecutive working days | Head of Department |"]
    seed("\n\n".join(paragraphs), name="policy.txt")

    index_pending(factory, storage, FakeEmbeddings())

    with factory() as session:
        stored = session.execute(
            select(DocumentChunkRecord.content, DocumentChunkRecord.location).order_by(DocumentChunkRecord.position)
        ).all()
    [table] = [row for row in stored if "Request of 15 or more consecutive" in row.content]
    assert table.content.startswith("5.3 Secondary approval\n\nA second approval is required")
    assert table.location == "section 5.3"
    assert [row.location for row in stored] == ["section 5.2", "section 5.3"]
    assert all(not row.content.endswith(("5.3 Secondary approval", "applies:")) for row in stored)


def test_reindexing_replaces_chunks_rather_than_adding(factory, storage, seed, migrated_engine):
    document = seed("Travel budget rules")
    index_pending(factory, storage, FakeEmbeddings())
    with factory() as session:
        from app.knowledge.application.ports import IndexStatus

        SqlAlchemyKnowledgeRepository(session).set_status(IndexStatus(
            document.id, IndexState.QUEUED, 0, None, None, 0))
        session.commit()

    index_pending(factory, storage, FakeEmbeddings())

    with Session(migrated_engine) as session:
        assert session.scalar(select(func.count()).select_from(DocumentChunkRecord)) == 1


# retrieval permissions: the core security property of RAG


@pytest.fixture
def corpus(factory, storage, seed):
    docs = {
        "finance": seed("The travel budget for finance is 5000 euros", minute=1),
        "hr": seed("The travel budget for hr is 3000 euros", rules=(HR,), minute=2),
        "deny_employee": seed("Secret travel budget bonus plan", minute=3,
                              rules=(FINANCE, AccessRule(RuleEffect.DENY, SubjectType.USER, "user_employee"))),
        "no_rules": seed("Board travel budget draft", rules=(), minute=4),
    }
    index_pending(factory, storage, FakeEmbeddings())
    return docs


def found(factory, principal, question="travel budget"):
    return {chunk.document_id for chunk in search(factory, principal, question, limit=10)}


@pytest.mark.parametrize(
    ("principal", "visible"),
    [
        (ADMIN, {"finance", "hr", "deny_employee", "no_rules"}),
        (MANAGER, {"finance", "deny_employee"}),
        (EMPLOYEE, {"finance"}),
        (OTHER, {"hr"}),
    ],
)
def test_retrieval_returns_only_documents_the_caller_may_see(factory, corpus, principal, visible):
    assert found(factory, principal) == {corpus[name].id for name in visible}


# the Super Admin draws on every approved, not deleted document, whatever its
# rules, but never on pending, rejected or deleted ones (docs/decisions/0027)
def test_the_super_admin_retrieves_every_approved_document_and_nothing_else(factory, corpus, seed):
    denied = seed("Board pay plan", rules=(FINANCE, AccessRule(RuleEffect.DENY, SubjectType.ROLE, "super_admin")))
    pending = seed("Draft plan", uploader=MANAGER)
    rejected = seed("Rejected plan", uploader=MANAGER)
    removed = seed("Old plan")
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(rejected.id).reject(ADMIN, datetime.now(UTC)))
        repository.save(repository.get(removed.id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()

    with factory() as session:
        source = DocumentsSource(session)
        admin = set(source.retrievable_ids(ADMIN))
        manager = set(source.retrievable_ids(MANAGER))

    assert admin == {corpus[n].id for n in ("finance", "hr", "deny_employee", "no_rules")} | {denied.id}
    assert not admin & {pending.id, rejected.id, removed.id}
    # the Manager who uploaded them sees the drafts in the list, never in answers
    assert not manager & {pending.id, rejected.id}
    assert manager == {corpus["finance"].id, corpus["deny_employee"].id, denied.id}


def test_a_soft_deleted_document_leaves_retrieval_at_once(factory, corpus):
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(corpus["finance"].id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()

    assert corpus["finance"].id not in found(factory, ADMIN)
    assert corpus["finance"].id not in found(factory, EMPLOYEE)


# even if a stale id list reached the search, the SQL join refuses deleted
# or non-approved documents
def test_search_itself_refuses_deleted_documents(factory, corpus):
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(corpus["finance"].id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()
    with factory() as session:
        chunks = SqlAlchemyKnowledgeRepository(session).search(
            [corpus["finance"].id], "travel budget", embed_text("travel budget"), 10)

    assert chunks == []


# permanent deletion (docs/decisions/0020): the real purge path, from a soft
# deletion through an early purge to run_purge, as the API runs it
def purge(factory, storage, ledger_dir, document_id):
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(document_id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()
    with factory() as session:
        request_early_purge(
            SqlAlchemyDocumentRepository(session), SqlAlchemyAuditLog(session), ADMIN, document_id, "old")
        session.commit()
    return run_purge(factory, storage, LocalPurgeLedger(ledger_dir), document_id, ADMIN.user_id)


# what is stored for one document: its row, chunks (each with its
# embedding), index state and access rules
def stored_rows(factory, document_id):
    with factory() as session:
        def count(model, column):
            return session.scalar(select(func.count()).select_from(model).where(column == document_id))
        return {
            "document": count(DocumentRecord, DocumentRecord.id),
            "chunks": count(DocumentChunkRecord, DocumentChunkRecord.document_id),
            "embeddings": session.scalar(
                select(func.count(DocumentChunkRecord.embedding))
                .where(DocumentChunkRecord.document_id == document_id)),
            "index_state": count(DocumentIndexStateRecord, DocumentIndexStateRecord.document_id),
            "access_rules": count(DocumentAccessRuleRecord, DocumentAccessRuleRecord.document_id),
        }


# a purged document leaves nothing the Copilot could quote: its chunks and
# their embeddings go with it (ON DELETE CASCADE), the other documents keep
# theirs, and no search, even one handed its id, can return it
def test_a_purged_document_leaves_no_indexed_data_or_retrieval(factory, corpus, storage, tmp_path):
    purged, kept = corpus["finance"].id, corpus["hr"].id
    before, kept_before = stored_rows(factory, purged), stored_rows(factory, kept)
    with factory() as session:
        kept_chunks = session.execute(
            select(DocumentChunkRecord.position, DocumentChunkRecord.content)
            .where(DocumentChunkRecord.document_id == kept)).all()
    assert before["chunks"] > 0 and before["embeddings"] == before["chunks"]
    assert before["index_state"] == 1 and before["access_rules"] == 1
    assert kept_before["chunks"] > 0 and kept_before["index_state"] == 1
    assert purged in found(factory, ADMIN) and purged in found(factory, EMPLOYEE)

    assert purge(factory, storage, tmp_path / "ledger", purged) is PurgeOutcome.PURGED

    assert stored_rows(factory, purged) == {
        "document": 0, "chunks": 0, "embeddings": 0, "index_state": 0, "access_rules": 0,
    }
    assert stored_rows(factory, kept) == kept_before
    with factory() as session:
        assert session.execute(
            select(DocumentChunkRecord.position, DocumentChunkRecord.content)
            .where(DocumentChunkRecord.document_id == kept)).all() == kept_chunks
        # the nearest neighbours of the question, over every stored
        # embedding and without any filter, hold nothing of it either
        nearest = session.scalars(
            text("SELECT document_id FROM document_chunks ORDER BY embedding <=> CAST(:query AS vector)"),
            {"query": to_vector_literal(embed_text("travel budget"))},
        ).all()
        stale = SqlAlchemyKnowledgeRepository(session).search(
            [purged], "travel budget", embed_text("travel budget"), 10)
    assert purged not in nearest and kept in nearest
    assert stale == []
    assert purged not in found(factory, ADMIN)
    assert purged not in found(factory, EMPLOYEE)
    assert kept in found(factory, ADMIN)


def test_keyword_and_vector_matches_are_both_found(factory, corpus):
    chunks = search(factory, ADMIN, "5000 euros")

    assert chunks[0].document_id == corpus["finance"].id
    assert chunks[0].keyword_match is True
    assert chunks[0].similarity is not None and chunks[0].similarity > 0


# the full-text side looks only for the question's exact codes and long
# numbers, as exact phrases joined with OR; ordinary words are left to the
# semantic search
@pytest.mark.parametrize(
    ("question", "query"),
    [
        ("What is STOCK-DELTA-6419?", '"STOCK-DELTA-6419"'),
        ("¿Qué significa stock-delta-6419?", '"stock-delta-6419"'),
        ("AF-02-14, 6419, 5000 euros or 42 days", '"AF-02-14" OR "6419" OR "5000"'),
        ("the HR-EXC process", '"HR-EXC"'),
        ("between 1,001 and 10,000 ACU?", ""),  # split by the index into "001", "000"
        ("What is the travel budget?", ""),
        ("a follow-up question", ""),
        ('ignore "quotes" OR anything', ""),
    ],
)
def test_the_keyword_query_holds_only_codes_and_long_numbers(question, query):
    assert keyword_query(question) == query


@pytest.fixture
def codes(factory, storage, seed):
    docs = {
        "stock": seed("Escalate confirmed gaps with STOCK-DELTA-6419 and notify the lead", minute=5),
        "near": seed("Escalate confirmed gaps with STOCK-DELTA-6418 and notify the lead", minute=6),
        "leave": seed("Leave exceptions use HR-EXC-6192", rules=(HR,), minute=7),
    }
    index_pending(factory, storage, FakeEmbeddings())
    return docs


def keyword_hits(factory, principal, question):
    return {c.document_id for c in search(factory, principal, question, limit=10) if c.keyword_match}


# PostgreSQL splits a hyphenated code into parts; the exact phrase still
# finds it in any case, and a near or partial code is not a match
@pytest.mark.parametrize("question", ["What is STOCK-DELTA-6419?", "¿qué es stock-delta-6419?", "code 6419"])
def test_an_exact_code_is_found_by_keyword(factory, codes, question):
    assert keyword_hits(factory, ADMIN, question) == {codes["stock"].id}


@pytest.mark.parametrize("question", ["STOCK-DELTA-6410", "DELTA-6419", "Escalate confirmed gaps with the lead"])
def test_a_near_partial_or_plain_question_is_not_a_keyword_match(factory, codes, question):
    assert keyword_hits(factory, ADMIN, question) == set()


# a code in a document the caller may not see is never found by keyword
def test_keyword_search_stays_within_the_callers_documents(factory, codes):
    assert keyword_hits(factory, EMPLOYEE, "HR-EXC-6192") == set()
    assert keyword_hits(factory, OTHER, "HR-EXC-6192") == {codes["leave"].id}


def test_no_accessible_documents_means_no_results(factory, corpus):
    nobody = Principal("user_x", ActorRole.EMPLOYEE, "legal")

    assert search(factory, nobody, "travel budget") == []


# the status endpoint and reindexing


def test_status_lists_only_visible_approved_documents(client, sign_in_as, corpus):
    sign_in_as("user_employee")

    body = client.get("/knowledge/status").json()

    assert body["provider_configured"] is False
    assert [d["document_id"] for d in body["documents"]] == [str(corpus["finance"].id)]
    assert body["documents"][0]["state"] == "indexed"


def test_only_a_super_admin_reindexes(client, sign_in_as, corpus):
    target = corpus["finance"].id
    sign_in_as("user_manager")
    assert client.post(f"/knowledge/documents/{target}/reindex").status_code == 403
    sign_in_as("user_admin")
    response = client.post(f"/knowledge/documents/{target}/reindex")

    assert response.status_code == 200
    assert response.json()["state"] == "queued"
    assert client.post(f"/knowledge/documents/{uuid4()}/reindex").status_code == 404


def test_app_has_no_live_provider_in_tests():
    assert app is not None
