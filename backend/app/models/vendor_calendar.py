from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.db.database import Base


class VendorCalendarDay(Base):
    __tablename__ = "vendor_calendar_days"
    __table_args__ = (
        UniqueConstraint(
            "vendor_id",
            "calendar_date",
            name="uq_vendor_calendar_day",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    vendor_id = Column(
        Integer,
        ForeignKey("vendors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    calendar_date = Column(
        Date,
        nullable=False,
        index=True,
    )

    status = Column(
        String(20),
        nullable=False,
        default="available",
        index=True,
    )

    source = Column(
        String(20),
        nullable=False,
        default="manual",
    )

    reason = Column(
        Text,
        nullable=True,
    )

    linked_enquiry_id = Column(
        Integer,
        ForeignKey("enquiries.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    updated_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class VendorCalendarAudit(Base):
    __tablename__ = "vendor_calendar_audits"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    vendor_id = Column(
        Integer,
        ForeignKey("vendors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    calendar_day_id = Column(
        Integer,
        ForeignKey(
            "vendor_calendar_days.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    calendar_date = Column(
        Date,
        nullable=False,
        index=True,
    )

    previous_status = Column(
        String(20),
        nullable=True,
    )

    new_status = Column(
        String(20),
        nullable=False,
    )

    action_source = Column(
        String(20),
        nullable=False,
        default="manual",
    )

    changed_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    reason = Column(
        Text,
        nullable=True,
    )

    warning_confirmed = Column(
        String(20),
        nullable=False,
        default="yes",
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )