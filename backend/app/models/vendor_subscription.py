
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


class VendorSubscription(Base):
    __tablename__ = "vendor_subscriptions"

    id = Column(Integer, primary_key=True, index=True)

    vendor_id = Column(
        Integer,
        ForeignKey("vendors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # monthly = 30 days, yearly = 365 days
    plan_type = Column(
        String(20),
        nullable=False,
    )

    # pending, active, expired, failed
    status = Column(
        String(20),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )

    # Amount will be stored in paise.
    # Example: ₹499 = 49900 paise.
    # NULL until pricing is finalized.
    amount_paise = Column(
        Integer,
        nullable=True,
    )

    currency = Column(
        String(10),
        nullable=False,
        default="INR",
        server_default="INR",
    )

    razorpay_order_id = Column(
        String(100),
        nullable=True,
        unique=True,
        index=True,
    )

    razorpay_payment_id = Column(
        String(100),
        nullable=True,
        unique=True,
        index=True,
    )

    started_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    expires_at = Column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    failure_reason = Column(
        String(500),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    vendor = relationship(
        "Vendor",
        backref="subscriptions",
    )


Index(
    "ix_vendor_subscription_vendor_status",
    VendorSubscription.vendor_id,
    VendorSubscription.status,
)
