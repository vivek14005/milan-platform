from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.booking_payments import payment_summary
from app.core.security import get_current_user
from app.db.database import get_db
from app.models.booking_flow import EnquiryPriceNegotiation
from app.models.enquiry import Enquiry
from app.models.user import User
from app.models.vendor import Vendor


router = APIRouter(
    prefix="/bookings",
    tags=["Bookings"],
)


def normalize_role(value) -> str:
    return str(value or "").strip().lower()


def booking_status(
    enquiry: Enquiry,
    amount_received: int,
    payment_complete: bool,
):
    enquiry_status = normalize_role(enquiry.status)

    if enquiry_status == "completed":
        return "completed", "Wedding Completed"

    if payment_complete:
        return "payment_complete", "Payment Complete"

    if amount_received > 0:
        return "confirmed", "Booking Confirmed"

    return "awaiting_payment", "Awaiting Booking Payment"


def build_booking(
    enquiry: Enquiry,
    vendor: Vendor,
    customer: User | None,
    negotiation: EnquiryPriceNegotiation,
    db: Session,
):
    summary = payment_summary(
        enquiry_id=enquiry.id,
        final_price=negotiation.final_price,
        db=db,
    )

    status_value, status_label = booking_status(
        enquiry=enquiry,
        amount_received=summary["amount_received"],
        payment_complete=summary["payment_complete"],
    )

    return {
        "booking_id": f"MILAN-{enquiry.id:06d}",
        "enquiry_id": enquiry.id,
        "status": status_value,
        "status_label": status_label,
        "wedding_date": enquiry.wedding_date,
        "package": {
            "id": enquiry.package_id,
            "name": enquiry.package_name,
            "price": enquiry.package_price,
            "is_custom": enquiry.package_id is None,
        },
        "customer": {
            "id": enquiry.customer_id,
            "full_name": (
                customer.full_name
                if customer and customer.full_name
                else enquiry.customer_name
            ),
            "phone": enquiry.phone,
            "email": customer.email if customer else None,
        },
        "vendor": {
            "id": vendor.id,
            "business_name": vendor.business_name,
            "category": vendor.category,
            "phone": vendor.phone,
            "is_verified": vendor.is_verified,
            "area": vendor.area,
            "district": vendor.district,
            "state": vendor.state,
        },
        "price": {
            "final_price": negotiation.final_price,
            "amount_received": summary["amount_received"],
            "pending_verification_amount": summary[
                "pending_verification_amount"
            ],
            "remaining_amount": summary["remaining_amount"],
            "payment_complete": summary["payment_complete"],
        },
        "timeline": [
            {
                "key": "enquiry_accepted",
                "label": "Enquiry Accepted",
                "complete": True,
            },
            {
                "key": "price_finalized",
                "label": "Price Finalised",
                "complete": True,
            },
            {
                "key": "advance_received",
                "label": "Booking Amount Received",
                "complete": summary["amount_received"] > 0,
            },
            {
                "key": "booking_confirmed",
                "label": "Booking Confirmed",
                "complete": summary["amount_received"] > 0,
            },
            {
                "key": "payment_complete",
                "label": "Payment Complete",
                "complete": summary["payment_complete"],
            },
            {
                "key": "wedding_completed",
                "label": "Wedding Completed",
                "complete": normalize_role(enquiry.status) == "completed",
            },
        ],
    }


def get_finalized_negotiation(
    enquiry_id: int,
    db: Session,
):
    return (
        db.query(EnquiryPriceNegotiation)
        .filter(
            EnquiryPriceNegotiation.enquiry_id == enquiry_id,
            EnquiryPriceNegotiation.status == "price_finalized",
            EnquiryPriceNegotiation.final_price.isnot(None),
        )
        .first()
    )


@router.get("/me")
def get_my_bookings(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user_id = int(current_user.get("sub"))
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    role = normalize_role(user.role)

    if role == "customer":
        enquiries = (
            db.query(Enquiry)
            .filter(
                Enquiry.customer_id == user_id,
                Enquiry.status.in_(["accepted", "completed"]),
            )
            .order_by(Enquiry.id.desc())
            .all()
        )
        participant_vendor = None

    elif role == "vendor":
        participant_vendor = (
            db.query(Vendor)
            .filter(Vendor.user_id == user_id)
            .first()
        )

        if not participant_vendor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Vendor profile not found.",
            )

        enquiries = (
            db.query(Enquiry)
            .filter(
                Enquiry.vendor_id == participant_vendor.id,
                Enquiry.status.in_(["accepted", "completed"]),
            )
            .order_by(Enquiry.id.desc())
            .all()
        )

    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers and vendors can view bookings.",
        )

    bookings = []

    for enquiry in enquiries:
        negotiation = get_finalized_negotiation(enquiry.id, db)

        if not negotiation:
            continue

        vendor = (
            participant_vendor
            if participant_vendor and participant_vendor.id == enquiry.vendor_id
            else db.query(Vendor).filter(Vendor.id == enquiry.vendor_id).first()
        )

        if not vendor:
            continue

        customer = (
            user
            if role == "customer"
            else db.query(User).filter(User.id == enquiry.customer_id).first()
        )

        bookings.append(
            build_booking(
                enquiry=enquiry,
                vendor=vendor,
                customer=customer,
                negotiation=negotiation,
                db=db,
            )
        )

    return {
        "participant_role": role,
        "count": len(bookings),
        "bookings": bookings,
    }


@router.get("/{enquiry_id}")
def get_booking_details(
    enquiry_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    user_id = int(current_user.get("sub"))
    enquiry = db.query(Enquiry).filter(Enquiry.id == enquiry_id).first()

    if not enquiry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking enquiry not found.",
        )

    vendor = db.query(Vendor).filter(Vendor.id == enquiry.vendor_id).first()

    if not vendor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vendor profile not found.",
        )

    if user_id not in {enquiry.customer_id, vendor.user_id}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this booking.",
        )

    negotiation = get_finalized_negotiation(enquiry.id, db)

    if not negotiation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The booking price has not been finalised yet.",
        )

    customer = (
        db.query(User)
        .filter(User.id == enquiry.customer_id)
        .first()
    )

    return build_booking(
        enquiry=enquiry,
        vendor=vendor,
        customer=customer,
        negotiation=negotiation,
        db=db,
    )
