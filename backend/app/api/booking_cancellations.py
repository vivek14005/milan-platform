from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.models.booking_cancellation import BookingCancellation
from app.models.enquiry import Enquiry
from app.models.notifications import Notification
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.booking_cancellation import (
    BookingCancellationCreate,
    BookingCancellationReview,
    BookingCancellationWithdraw,
)


router = APIRouter(
    prefix="/booking-cancellations",
    tags=["Booking Cancellations"],
)


# =========================================================
# HELPERS
# =========================================================

def normalize_role(value) -> str:
    return str(value or "").strip().lower()


def get_logged_in_user(
    db: Session,
    current_user: dict,
):
    user_id_value = current_user.get("sub")

    if not user_id_value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid login token.",
        )

    user_id = int(user_id_value)

    user = (
        db.query(User)
        .filter(User.id == user_id)
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    role = normalize_role(user.role)

    if role not in {"customer", "vendor"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Only customers and vendors can use "
                "booking cancellation."
            ),
        )

    return user, role


def get_enquiry_and_vendor(
    enquiry_id: int,
    db: Session,
):
    enquiry = (
        db.query(Enquiry)
        .filter(Enquiry.id == enquiry_id)
        .first()
    )

    if not enquiry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking enquiry not found.",
        )

    vendor = (
        db.query(Vendor)
        .filter(Vendor.id == enquiry.vendor_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vendor profile not found.",
        )

    return enquiry, vendor


def get_participant_role(
    user_id: int,
    enquiry: Enquiry,
    vendor: Vendor,
):
    if user_id == enquiry.customer_id:
        return "customer"

    if user_id == vendor.user_id:
        return "vendor"

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have access to this booking.",
    )


def serialize_cancellation(
    cancellation: BookingCancellation,
):
    return {
        "id": cancellation.id,
        "enquiry_id": cancellation.enquiry_id,
        "customer_id": cancellation.customer_id,
        "vendor_id": cancellation.vendor_id,
        "requested_by_user_id": (
            cancellation.requested_by_user_id
        ),
        "requested_by_role": cancellation.requested_by_role,
        "reason": cancellation.reason,
        "status": cancellation.status,
        "reviewed_by_user_id": (
            cancellation.reviewed_by_user_id
        ),
        "review_note": cancellation.review_note,
        "requested_at": cancellation.requested_at,
        "reviewed_at": cancellation.reviewed_at,
        "cancelled_at": cancellation.cancelled_at,
    }


def add_notification(
    db: Session,
    enquiry: Enquiry,
    vendor: Vendor,
    recipient_role: str,
    title: str,
    message: str,
    notification_type: str,
):
    notification = Notification(
        customer_id=(
            enquiry.customer_id
            if recipient_role == "customer"
            else None
        ),
        recipient_user_id=(
            vendor.user_id
            if recipient_role == "vendor"
            else None
        ),
        enquiry_id=enquiry.id,
        vendor_id=vendor.id,
        title=title,
        message=message,
        notification_type=notification_type,
        is_read=False,
    )

    db.add(notification)


# =========================================================
# CREATE CANCELLATION REQUEST
# =========================================================

@router.post("/enquiries/{enquiry_id}")
def request_booking_cancellation(
    enquiry_id: int,
    cancellation_data: BookingCancellationCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user, _ = get_logged_in_user(
        db=db,
        current_user=current_user,
    )

    enquiry, vendor = get_enquiry_and_vendor(
        enquiry_id=enquiry_id,
        db=db,
    )

    participant_role = get_participant_role(
        user_id=user.id,
        enquiry=enquiry,
        vendor=vendor,
    )

    enquiry_status = normalize_role(enquiry.status)

    if enquiry_status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This booking is already cancelled.",
        )

    if enquiry_status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A completed booking cannot be cancelled.",
        )

    if enquiry_status != "accepted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cancellation can only be requested "
                "for an accepted booking."
            ),
        )

    existing_request = (
        db.query(BookingCancellation)
        .filter(
            BookingCancellation.enquiry_id == enquiry.id,
            BookingCancellation.status == "pending",
        )
        .first()
    )

    if existing_request:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A cancellation request is already pending "
                "for this booking."
            ),
        )

    cancellation = BookingCancellation(
        enquiry_id=enquiry.id,
        customer_id=enquiry.customer_id,
        vendor_id=vendor.id,
        requested_by_user_id=user.id,
        requested_by_role=participant_role,
        reason=cancellation_data.reason,
        status="pending",
    )

    db.add(cancellation)
    db.flush()

    recipient_role = (
        "vendor"
        if participant_role == "customer"
        else "customer"
    )

    requester_name = (
        enquiry.customer_name
        if participant_role == "customer"
        else vendor.business_name
    )

    add_notification(
        db=db,
        enquiry=enquiry,
        vendor=vendor,
        recipient_role=recipient_role,
        title="Booking Cancellation Requested",
        message=(
            f"{requester_name} requested cancellation "
            f"for booking MILAN-{enquiry.id:06d}."
        ),
        notification_type="booking_cancellation_requested",
    )

    db.commit()
    db.refresh(cancellation)

    return {
        "message": (
            "Booking cancellation request submitted successfully."
        ),
        "participant_role": participant_role,
        "cancellation": serialize_cancellation(cancellation),
        "payment_notice": (
            "Existing payment records and receipts remain saved. "
            "Any refund must be discussed directly between "
            "the customer and vendor."
        ),
    }


# =========================================================
# GET CANCELLATION DETAILS FOR ONE BOOKING
# =========================================================

@router.get("/enquiries/{enquiry_id}")
def get_booking_cancellations(
    enquiry_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user, _ = get_logged_in_user(
        db=db,
        current_user=current_user,
    )

    enquiry, vendor = get_enquiry_and_vendor(
        enquiry_id=enquiry_id,
        db=db,
    )

    participant_role = get_participant_role(
        user_id=user.id,
        enquiry=enquiry,
        vendor=vendor,
    )

    cancellations = (
        db.query(BookingCancellation)
        .filter(
            BookingCancellation.enquiry_id == enquiry.id
        )
        .order_by(
            BookingCancellation.id.desc()
        )
        .all()
    )

    pending_request = next(
        (
            item
            for item in cancellations
            if item.status == "pending"
        ),
        None,
    )

    return {
        "participant_role": participant_role,
        "booking_status": enquiry.status,
        "count": len(cancellations),
        "pending_cancellation": (
            serialize_cancellation(pending_request)
            if pending_request
            else None
        ),
        "cancellations": [
            serialize_cancellation(item)
            for item in cancellations
        ],
    }


# =========================================================
# ACCEPT OR REJECT CANCELLATION REQUEST
# =========================================================

@router.put("/{cancellation_id}/review")
def review_booking_cancellation(
    cancellation_id: int,
    review_data: BookingCancellationReview,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user, _ = get_logged_in_user(
        db=db,
        current_user=current_user,
    )

    cancellation = (
        db.query(BookingCancellation)
        .filter(
            BookingCancellation.id == cancellation_id
        )
        .first()
    )

    if not cancellation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cancellation request not found.",
        )

    enquiry, vendor = get_enquiry_and_vendor(
        enquiry_id=cancellation.enquiry_id,
        db=db,
    )

    participant_role = get_participant_role(
        user_id=user.id,
        enquiry=enquiry,
        vendor=vendor,
    )

    if cancellation.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This cancellation request has already "
                "been reviewed."
            ),
        )

    if user.id == cancellation.requested_by_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "The person who requested cancellation "
                "cannot review the same request."
            ),
        )

    expected_reviewer_role = (
        "vendor"
        if cancellation.requested_by_role == "customer"
        else "customer"
    )

    if participant_role != expected_reviewer_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot review this cancellation request.",
        )

    now = datetime.now(timezone.utc)

    cancellation.reviewed_by_user_id = user.id
    cancellation.review_note = review_data.review_note
    cancellation.reviewed_at = now

    requester_role = cancellation.requested_by_role

    if review_data.action == "accept":
        cancellation.status = "accepted"
        cancellation.cancelled_at = now

        # This removes the enquiry from the automatic
        # accepted/completed calendar calculation.
        enquiry.status = "cancelled"

        notification_title = "Booking Cancellation Accepted"
        notification_message = (
            f"Cancellation for booking "
            f"MILAN-{enquiry.id:06d} has been accepted."
        )
        notification_type = "booking_cancellation_accepted"
        response_message = (
            "Booking cancelled successfully. "
            "The automatic calendar availability has been updated."
        )

    else:
        cancellation.status = "rejected"

        notification_title = "Booking Cancellation Rejected"
        notification_message = (
            f"Cancellation for booking "
            f"MILAN-{enquiry.id:06d} has been rejected."
        )
        notification_type = "booking_cancellation_rejected"
        response_message = (
            "Booking cancellation request rejected."
        )

    add_notification(
        db=db,
        enquiry=enquiry,
        vendor=vendor,
        recipient_role=requester_role,
        title=notification_title,
        message=notification_message,
        notification_type=notification_type,
    )

    db.commit()
    db.refresh(cancellation)
    db.refresh(enquiry)

    return {
        "message": response_message,
        "booking_status": enquiry.status,
        "cancellation": serialize_cancellation(cancellation),
        "calendar_notice": (
            "The calendar is calculated automatically from "
            "active bookings. Any manual calendar override "
            "will remain until the vendor removes it."
            if review_data.action == "accept"
            else None
        ),
        "payment_notice": (
            "Payment history has not been deleted. "
            "Milan does not process refunds automatically."
        ),
    }


# =========================================================
# WITHDRAW OWN PENDING REQUEST
# =========================================================

@router.put("/{cancellation_id}/withdraw")
def withdraw_booking_cancellation(
    cancellation_id: int,
    withdraw_data: BookingCancellationWithdraw,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user, _ = get_logged_in_user(
        db=db,
        current_user=current_user,
    )

    if not withdraw_data.confirmation_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Please confirm before withdrawing "
                "the cancellation request."
            ),
        )

    cancellation = (
        db.query(BookingCancellation)
        .filter(
            BookingCancellation.id == cancellation_id
        )
        .first()
    )

    if not cancellation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cancellation request not found.",
        )

    if cancellation.requested_by_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You can only withdraw your own "
                "cancellation request."
            ),
        )

    if cancellation.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Only a pending cancellation request "
                "can be withdrawn."
            ),
        )

    enquiry, vendor = get_enquiry_and_vendor(
        enquiry_id=cancellation.enquiry_id,
        db=db,
    )

    cancellation.status = "withdrawn"
    cancellation.reviewed_by_user_id = user.id
    cancellation.review_note = (
        "Cancellation request withdrawn by requester."
    )
    cancellation.reviewed_at = datetime.now(timezone.utc)

    recipient_role = (
        "vendor"
        if cancellation.requested_by_role == "customer"
        else "customer"
    )

    add_notification(
        db=db,
        enquiry=enquiry,
        vendor=vendor,
        recipient_role=recipient_role,
        title="Cancellation Request Withdrawn",
        message=(
            f"The cancellation request for booking "
            f"MILAN-{enquiry.id:06d} was withdrawn."
        ),
        notification_type="booking_cancellation_withdrawn",
    )

    db.commit()
    db.refresh(cancellation)

    return {
        "message": (
            "Cancellation request withdrawn successfully."
        ),
        "cancellation": serialize_cancellation(cancellation),
    }