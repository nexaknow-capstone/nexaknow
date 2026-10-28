from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.database import Base


# database representation of an Identity user; role holds the Role enum
# value as text (docs/decisions/0003); job_title is optional profile data
# (docs/decisions/0015); disabled_at is set while the account is disabled
# (docs/decisions/0023)
class UserRecord(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    role: Mapped[str] = mapped_column(String)
    department: Mapped[str] = mapped_column(String)
    job_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
