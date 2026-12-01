from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.database import Base


# database representation of an audit event (docs/decisions/0008)
class AuditEventRecord(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    outcome: Mapped[str] = mapped_column(String)
    target_id: Mapped[str | None] = mapped_column(String)
    # the actor's department when the event was recorded; NULL for events
    # recorded before 0009 and for actors without an account (0035)
    department: Mapped[str | None] = mapped_column(String)
