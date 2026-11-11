from calendar import monthrange
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.database import get_db
from app.models.booking_payment import BookingPaymentProof
from app.models.enquiry import Enquiry
from app.models.vendor import Vendor
from app.models.vendor_calendar import (
    VendorCalendarAudit,
    VendorCalendarDay,
)
from app.schemas.vendor_calendar import VendorCalendarDayUpdate


router = APIRouter(
    prefix="/vendor-calendar",
    tags=["Vendor Calendar"],
)


STATUS_COLORS = {
    "available": "green",
    "discussion": "yellow",
    "booked": "red",
}


def get_logged_in_vendor(
    db: Session,
    current_user: dict,
):
    user_id = int(current_user.get("sub"))

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vendor profile not found.",
        )

    return vendor, user_id


def get_date_enquiries(
    db: Session,
    vendor_id: int,
    calendar_date: date,
):
    return (
        db.query(Enquiry)
        .filter(
            Enquiry.vendor_id == vendor_id,
            Enquiry.wedding_date == calendar_date.isoformat(),
            Enquiry.status.in_(["accepted", "completed"]),
        )
        .order_by(Enquiry.id.desc())
        .all()
    )


def enquiry_has_received_payment(
    db: Session,
    enquiry_id: int,
):
    payment = (
        db.query(BookingPaymentProof)
        .filter(
            BookingPaymentProof.enquiry_id == enquiry_id,
            BookingPaymentProof.status == "received",
        )
        .first()
    )

    return payment is not None


def automatic_date_status(
    db: Session,
    vendor_id: int,
    calendar_date: date,
):
    enquiries = get_date_enquiries(
        db=db,
        vendor_id=vendor_id,
        calendar_date=calendar_date,
    )

    if not enquiries:
        return {
            "status": "available",
            "source": "automatic",
            "enquiries": [],
            "has_confirmed_booking": False,
        }

    has_confirmed_booking = False
    enquiry_list = []

    for enquiry in enquiries:
        payment_received = enquiry_has_received_payment(
            db=db,
            enquiry_id=enquiry.id,
        )

        if payment_received:
            has_confirmed_booking = True

        enquiry_list.append({
            "id": enquiry.id,
            "customer_name": enquiry.customer_name,
            "package_name": enquiry.package_name,
            "package_price": enquiry.package_price,
            "status": enquiry.status,
            "payment_received": payment_received,
        })

    calculated_status = (
        "booked"
        if has_confirmed_booking
        else "discussion"
    )

    return {
        "status": calculated_status,
        "source": "booking",
        "enquiries": enquiry_list,
        "has_confirmed_booking": has_confirmed_booking,
    }


@router.get("/month")
def get_vendor_calendar_month(
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    vendor, _ = get_logged_in_vendor(
        db=db,
        current_user=current_user,
    )

    number_of_days = monthrange(year, month)[1]

    month_start = date(year, month, 1)
    month_end = date(year, month, number_of_days)

    manual_records = (
        db.query(VendorCalendarDay)
        .filter(
            VendorCalendarDay.vendor_id == vendor.id,
            VendorCalendarDay.calendar_date >= month_start,
            VendorCalendarDay.calendar_date <= month_end,
        )
        .all()
    )

    manual_record_map = {
        record.calendar_date: record
        for record in manual_records
    }

    calendar_days = []

    for day_number in range(1, number_of_days + 1):
        current_date = date(
            year,
            month,
            day_number,
        )

        automatic_data = automatic_date_status(
            db=db,
            vendor_id=vendor.id,
            calendar_date=current_date,
        )

        manual_record = manual_record_map.get(
            current_date
        )

        if manual_record:
            final_status = manual_record.status
            source = manual_record.source
            reason = manual_record.reason
            linked_enquiry_id = (
                manual_record.linked_enquiry_id
            )
        else:
            final_status = automatic_data["status"]
            source = automatic_data["source"]
            reason = None
            linked_enquiry_id = None

        calendar_days.append({
            "date": current_date.isoformat(),
            "day": day_number,
            "status": final_status,
            "color": STATUS_COLORS[final_status],
            "source": source,
            "reason": reason,
            "linked_enquiry_id": linked_enquiry_id,
            "has_confirmed_booking": automatic_data[
                "has_confirmed_booking"
            ],
            "has_manual_override": manual_record is not None,
            "has_status_conflict": (
                automatic_data["has_confirmed_booking"]
                and final_status != "booked"
            ),
            "enquiries": automatic_data["enquiries"],
        })

    return {
        "vendor_id": vendor.id,
        "year": year,
        "month": month,
        "legend": {
            "available": "green",
            "discussion": "yellow",
            "booked": "red",
        },
        "days": calendar_days,
    }


@router.put("/day")
def update_vendor_calendar_day(
    calendar_data: VendorCalendarDayUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    vendor, user_id = get_logged_in_vendor(
        db=db,
        current_user=current_user,
    )

    if not calendar_data.confirmation_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Please confirm the calendar warning "
                "before changing this date."
            ),
        )

    automatic_data = automatic_date_status(
        db=db,
        vendor_id=vendor.id,
        calendar_date=calendar_data.calendar_date,
    )

    calendar_day = (
        db.query(VendorCalendarDay)
        .filter(
            VendorCalendarDay.vendor_id == vendor.id,
            VendorCalendarDay.calendar_date
            == calendar_data.calendar_date,
        )
        .first()
    )

    previous_status = (
        calendar_day.status
        if calendar_day
        else automatic_data["status"]
    )

    if not calendar_day:
        calendar_day = VendorCalendarDay(
            vendor_id=vendor.id,
            calendar_date=calendar_data.calendar_date,
        )

        db.add(calendar_day)
        db.flush()

    calendar_day.status = calendar_data.status
    calendar_day.source = "manual"
    calendar_day.reason = calendar_data.reason
    calendar_day.updated_by_user_id = user_id

    db.flush()

    audit = VendorCalendarAudit(
        vendor_id=vendor.id,
        calendar_day_id=calendar_day.id,
        calendar_date=calendar_data.calendar_date,
        previous_status=previous_status,
        new_status=calendar_data.status,
        action_source="manual",
        changed_by_user_id=user_id,
        reason=calendar_data.reason,
        warning_confirmed="yes",
    )

    db.add(audit)
    db.commit()
    db.refresh(calendar_day)

    has_conflict = (
        automatic_data["has_confirmed_booking"]
        and calendar_data.status != "booked"
    )

    return {
        "message": "Calendar status updated successfully.",
        "calendar_day": {
            "id": calendar_day.id,
            "date": calendar_day.calendar_date,
            "status": calendar_day.status,
            "color": STATUS_COLORS[calendar_day.status],
            "source": calendar_day.source,
            "reason": calendar_day.reason,
            "has_confirmed_booking": automatic_data[
                "has_confirmed_booking"
            ],
            "has_status_conflict": has_conflict,
        },
        "warning": (
            "A confirmed booking exists on this date. "
            "Changing the calendar status does not cancel "
            "the customer booking."
            if has_conflict
            else None
        ),
    }


@router.delete("/day/{calendar_date}")
def remove_manual_calendar_status(
    calendar_date: date,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    vendor, user_id = get_logged_in_vendor(
        db=db,
        current_user=current_user,
    )

    calendar_day = (
        db.query(VendorCalendarDay)
        .filter(
            VendorCalendarDay.vendor_id == vendor.id,
            VendorCalendarDay.calendar_date == calendar_date,
        )
        .first()
    )

    if not calendar_day:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Manual calendar status not found.",
        )

    automatic_data = automatic_date_status(
        db=db,
        vendor_id=vendor.id,
        calendar_date=calendar_date,
    )

    audit = VendorCalendarAudit(
        vendor_id=vendor.id,
        calendar_day_id=None,
        calendar_date=calendar_date,
        previous_status=calendar_day.status,
        new_status=automatic_data["status"],
        action_source="manual_reset",
        changed_by_user_id=user_id,
        reason="Manual status removed.",
        warning_confirmed="yes",
    )

    db.add(audit)
    db.delete(calendar_day)
    db.commit()

    return {
        "message": "Manual calendar status removed.",
        "automatic_status": automatic_data["status"],
        "color": STATUS_COLORS[
            automatic_data["status"]
        ],
    }


@router.get("/audit")
def get_vendor_calendar_audit(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    vendor, _ = get_logged_in_vendor(
        db=db,
        current_user=current_user,
    )

    audit_items = (
        db.query(VendorCalendarAudit)
        .filter(
            VendorCalendarAudit.vendor_id == vendor.id
        )
        .order_by(
            VendorCalendarAudit.id.desc()
        )
        .limit(limit)
        .all()
    )

    return {
        "count": len(audit_items),
        "audit": [
            {
                "id": item.id,
                "date": item.calendar_date,
                "previous_status": item.previous_status,
                "new_status": item.new_status,
                "action_source": item.action_source,
                "changed_by_user_id": (
                    item.changed_by_user_id
                ),
                "reason": item.reason,
                "warning_confirmed": (
                    item.warning_confirmed
                ),
                "created_at": item.created_at,
            }
            for item in audit_items
        ],
    }
# =========================================================
# EXECUTE CONFIRMED ASSISTANT ACTION
# =========================================================

