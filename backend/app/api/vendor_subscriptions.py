import os
from datetime import datetime, timezone, timedelta
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.db.database import get_db
from app.core.security import get_current_user
from app.models.vendor import Vendor
from app.models.vendor_subscription import VendorSubscription
from app.models.notifications import Notification
router = APIRouter(
    prefix="/vendor-subscriptions",
    tags=["Vendor Subscriptions"]
)
# =========================================================
# GET CURRENT LOGGED-IN VENDOR
# =========================================================
def get_current_vendor(db: Session, current_user: dict):
    try:
        user_id = int(current_user.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=401,
            detail="Invalid user authentication"
        )
    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )
    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found"
        )
    return vendor
# =========================================================
# PROCESS SUBSCRIPTION REMINDERS AND EXPIRY
# =========================================================
SUBSCRIPTION_NOTIFICATIONS_ENABLED = False
def process_subscription_notifications(db: Session, vendor_id: int = None):
    if not SUBSCRIPTION_NOTIFICATIONS_ENABLED:
        return
    now_utc = datetime.now(timezone.utc)
    india_tz = ZoneInfo("Asia/Kolkata")
    now_ist = now_utc.astimezone(india_tz)
    query = db.query(VendorSubscription).filter(
        VendorSubscription.status == "active"
    )
    if vendor_id is not None:
        query = query.filter(
            VendorSubscription.vendor_id == vendor_id
        )
    subscriptions = query.all()
    for subscription in subscriptions:
        vendor = db.query(Vendor).filter(
            Vendor.id == subscription.vendor_id
        ).first()
        if not vendor:
            continue
        expiry_at = subscription.expires_at
        if expiry_at is None:
            expiry_at_utc = now_utc
        else:
            if expiry_at.tzinfo is None:
                expiry_at = expiry_at.replace(tzinfo=timezone.utc)
            expiry_at_utc = expiry_at.astimezone(timezone.utc)
        # Expire only after the exact expiry timestamp.
        if expiry_at_utc <= now_utc:
            notification_type = "subscription_expired"
            title = "Premium subscription expired"
            message = (
                "Your Premium plan has expired. "
                "Your account is now on the Free plan. "
                "Renew Premium to restore Premium benefits."
            )
            subscription.status = "expired"
        else:
            expiry_at_ist = expiry_at_utc.astimezone(india_tz)
            days_remaining = (
                expiry_at_ist.date() - now_ist.date()
            ).days
            if days_remaining > 3:
                continue
            notification_type = "subscription_expiry_reminder"
            if days_remaining == 0:
                title = "Premium expires today"
                message = (
                    "Your Premium subscription expires today. "
                    "Renew before expiry to continue enjoying "
                    "Premium benefits."
                )
            else:
                title = f"Premium expires in {days_remaining} days"
                message = (
                    f"Your Premium subscription expires in "
                    f"{days_remaining} days. "
                    f"Renew before expiry to continue enjoying "
                    f"Premium benefits."
                )
        # Prevent duplicate notifications.
        existing_notification = db.query(Notification).filter(
            Notification.recipient_user_id == vendor.user_id,
            Notification.vendor_id == vendor.id,
            Notification.notification_type == notification_type,
            Notification.message == message
        ).first()
        if not existing_notification:
            notification = Notification(
                recipient_user_id=vendor.user_id,
                vendor_id=vendor.id,
                title=title,
                message=message,
                notification_type=notification_type,
                is_read=False
            )
            db.add(notification)
    db.commit()
# Existing function name preserved
def expire_old_subscriptions(db: Session, vendor_id: int):
    process_subscription_notifications(
        db,
        vendor_id
    )
# =========================================================
# FORMAT SUBSCRIPTION RESPONSE
# =========================================================
def subscription_to_dict(subscription: VendorSubscription):
    return {
        "id": subscription.id,
        "plan_type": subscription.plan_type,
        "status": subscription.status,
        "amount_paise": subscription.amount_paise,
        "currency": subscription.currency,
        "started_at": (
            subscription.started_at.isoformat()
            if subscription.started_at else None
        ),
        "expires_at": (
            subscription.expires_at.isoformat()
            if subscription.expires_at else None
        ),
        "verified_at": (
            subscription.verified_at.isoformat()
            if subscription.verified_at else None
        ),
        "created_at": (
            subscription.created_at.isoformat()
            if subscription.created_at else None
        )
    }
# =========================================================
# GET CURRENT SUBSCRIPTION + HISTORY
#
# GET /vendor-subscriptions/me
# =========================================================
@router.get("/me")
def get_my_subscription(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    vendor = get_current_vendor(db, current_user)
    expire_old_subscriptions(
        db,
        vendor.id
    )
    now = datetime.now(timezone.utc)
    active_subscription = (
        db.query(VendorSubscription)
        .filter(
            VendorSubscription.vendor_id == vendor.id,
            VendorSubscription.status == "active",
            VendorSubscription.expires_at > now
        )
        .order_by(
            VendorSubscription.expires_at.desc()
        )
        .first()
    )
    history = (
        db.query(VendorSubscription)
        .filter(
            VendorSubscription.vendor_id == vendor.id
        )
        .order_by(
            VendorSubscription.created_at.desc()
        )
        .limit(10)
        .all()
    )
    is_premium = active_subscription is not None
    return {
        "vendor_id": vendor.id,
        "business_name": vendor.business_name,
        "current_plan": (
            "premium" if is_premium else "free"
        ),
        "is_premium": is_premium,
        "subscription": (
            subscription_to_dict(active_subscription)
            if active_subscription else None
        ),
        "history": [
            subscription_to_dict(item)
            for item in history
        ]
    }
# =========================================================
# FREE TEST MODE REQUEST
# =========================================================
class TestSubscriptionRequest(BaseModel):
    plan_type: Literal["monthly", "yearly"]
# =========================================================
# TEST ACTIVATE PREMIUM
#
# POST /vendor-subscriptions/test-activate
#
# DEVELOPMENT TESTING ONLY
# =========================================================
@router.post("/test-activate")
def test_activate_premium(
    request: TestSubscriptionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    # Test endpoint disabled by default.
    test_mode = (
        os.getenv(
            "MILAN_ALLOW_TEST_SUBSCRIPTIONS",
            "false"
        ).lower() == "true"
    )
    if not test_mode:
        raise HTTPException(
            status_code=403,
            detail="Test subscriptions are disabled"
        )
    vendor = get_current_vendor(
        db,
        current_user
    )
    now = datetime.now(timezone.utc)
    duration_days = (
        30
        if request.plan_type == "monthly"
        else 365
    )
    expiry_date = now + timedelta(
        days=duration_days
    )
    try:
        # Expire previous active subscriptions.
        db.query(VendorSubscription).filter(
            VendorSubscription.vendor_id == vendor.id,
            VendorSubscription.status == "active"
        ).update(
            {"status": "expired"},
            synchronize_session="fetch"
        )
        new_subscription = VendorSubscription(
            vendor_id=vendor.id,
            plan_type=request.plan_type,
            status="active",
            amount_paise=None,
            currency="INR",
            started_at=now,
            expires_at=expiry_date,
            verified_at=None
        )
        db.add(new_subscription)
        db.commit()
        db.refresh(new_subscription)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not activate test subscription"
        )
    return {
        "message": "Premium activated successfully in test mode",
        "test_mode": True,
        "current_plan": "premium",
        "is_premium": True,
        "subscription": subscription_to_dict(
            new_subscription
        )
    }
# =========================================================
# TEST EXPIRE PREMIUM SUBSCRIPTION
#
# POST /vendor-subscriptions/test-expire
#
# DEVELOPMENT TESTING ONLY
# =========================================================
@router.post("/test-expire")
def test_expire_premium(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    test_mode = (
        os.getenv(
            "MILAN_ALLOW_TEST_SUBSCRIPTIONS",
            "false"
        ).lower() == "true"
    )
    if not test_mode:
        raise HTTPException(
            status_code=403,
            detail="Test subscriptions are disabled"
        )
    vendor = get_current_vendor(
        db,
        current_user
    )
    now = datetime.now(timezone.utc)
    try:
        updated = db.query(VendorSubscription).filter(
            VendorSubscription.vendor_id == vendor.id,
            VendorSubscription.status == "active"
        ).update(
            {
                "status": "expired",
                "expires_at": now - timedelta(seconds=1)
            },
            synchronize_session="fetch"
        )
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not expire test subscription"
        )
    return {
        "message": "Test subscription expired",
        "test_mode": True,
        "expired_subscriptions": updated,
        "current_plan": "free",
        "is_premium": False
    }
# =========================================================
# TEST PREMIUM EXPIRY REMINDER
# DEVELOPMENT TESTING ONLY
# =========================================================
@router.post("/test-reminder")
def test_subscription_reminder(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    if not SUBSCRIPTION_NOTIFICATIONS_ENABLED:
        raise HTTPException(status_code=403, detail="Subscription notifications are disabled")
    test_mode = (
        os.getenv(
            "MILAN_ALLOW_TEST_SUBSCRIPTIONS",
            "false"
        ).lower() == "true"
    )
    if not test_mode:
        raise HTTPException(
            status_code=403,
            detail="Test subscriptions are disabled"
        )
    vendor = get_current_vendor(db, current_user)
    subscription = db.query(VendorSubscription).filter(
        VendorSubscription.vendor_id == vendor.id,
        VendorSubscription.status == "active"
    ).first()
    if not subscription:
        raise HTTPException(
            status_code=404,
            detail="No active subscription found"
        )
    # Preserve the original expiry date.
    original_expiry = subscription.expires_at
    try:
        # Temporarily simulate expiry in 5 days.
        subscription.expires_at = (
    datetime.now(timezone.utc).replace(
        hour=23,
        minute=59,
        second=59,
        microsecond=0
    ) + timedelta(days=3)
)
        process_subscription_notifications(
            db,
            vendor.id
        )
        # Restore the original expiry date.
        subscription.expires_at = original_expiry
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not generate test reminder"
        )
    return {
        "message": "Test reminder generated",
        "test_mode": True,
        "subscription_status": subscription.status,
        "original_expiry_restored": True
    }
