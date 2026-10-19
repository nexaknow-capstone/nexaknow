from app.documents.application.ports import DocumentRepository
from app.documents.domain.access_policy import Principal
from app.documents.domain.documents import Document, is_listed_for


# the documents a caller may see in listings, newest first. The repository
# filters in storage; the domain rule is applied again as a safety net, so a
# storage bug can never expose a restricted document
def list_documents(documents: DocumentRepository, principal: Principal) -> list[Document]:
    visible = [d for d in documents.list_for(principal) if is_listed_for(d, principal)]
    return sorted(visible, key=lambda document: document.uploaded_at, reverse=True)
