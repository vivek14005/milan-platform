from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.booking_payment import BookingPaymentProof
from app.models.enquiry import Enquiry
from app.models.review import Review
from app.models.vendor import Vendor
from app.models.vendor_calendar import VendorCalendarDay
from app.models.vendor_package import VendorPackage


router = APIRouter(
    prefix="/vendor-recommendations",
    tags=["AI Vendor Recommendations"],
)


def clean_text(value):
    return str(value or "").strip().casefold()


def calculate_profile_completeness(vendor):
    fields = [
        vendor.business_name,
        vendor.category,
        vendor.phone,
        vendor.address,
        vendor.state,
        vendor.district,
        vendor.area,
        vendor.pincode,
        vendor.description,
    ]

    completed_fields = sum(
        1 for field in fields
        if field and str(field).strip()
    )

    return round(
        completed_fields / len(fields),
        2
    )


def get_vendor_availability(
    vendor_id: int,
    wedding_date: date,
    db: Session,
):
    date_text = wedding_date.isoformat()

    manual_day = (
        db.query(VendorCalendarDay)
        .filter(
            VendorCalendarDay.vendor_id == vendor_id,
            VendorCalendarDay.calendar_date == wedding_date,
        )
        .first()
    )

    active_enquiries = (
        db.query(Enquiry)
        .filter(
            Enquiry.vendor_id == vendor_id,
            Enquiry.wedding_date == date_text,
            Enquiry.status.in_(
                ["accepted", "completed"]
            ),
        )
        .all()
    )

    has_received_payment = False

    if active_enquiries:
        enquiry_ids = [
            enquiry.id
            for enquiry in active_enquiries
        ]

        has_received_payment = (
            db.query(BookingPaymentProof.id)
            .filter(
                BookingPaymentProof.enquiry_id.in_(
                    enquiry_ids
                ),
                BookingPaymentProof.status == "received",
            )
            .first()
            is not None
        )

    if has_received_payment:
        availability_status = "booked"
        source = "confirmed_booking"

    elif manual_day:
        availability_status = manual_day.status
        source = "manual"

    elif active_enquiries:
        availability_status = "discussion"
        source = "accepted_enquiry"

    else:
        availability_status = "available"
        source = "automatic"

    colors = {
        "available": "green",
        "discussion": "yellow",
        "booked": "red",
    }

    return {
        "date": date_text,
        "status": availability_status,
        "color": colors[availability_status],
        "source": source,
        "is_available": (
            availability_status == "available"
        ),
    }


@router.get("")
def recommend_vendors(
    category: str = Query(
        ...,
        min_length=2,
        description="Required wedding service category",
    ),
    state: str | None = Query(
        default=None,
    ),
    district: str | None = Query(
        default=None,
    ),
    area: str | None = Query(
        default=None,
    ),
    wedding_date: date | None = Query(
        default=None,
        description="Wedding date in YYYY-MM-DD format",
    ),
    
    limit: int = Query(
        default=10,
        ge=1,
        le=30,
    ),
    db: Session = Depends(get_db),
):
    requested_category = clean_text(category)
    requested_state = clean_text(state)
    requested_district = clean_text(district)
    requested_area = clean_text(area)

    vendors = (
        db.query(Vendor)
        .filter(
            func.lower(
                func.trim(Vendor.category)
            ) == requested_category
        )
        .all()
    )

    recommendations = []

    for vendor in vendors:
        availability = None

        if wedding_date:
            availability = get_vendor_availability(
                vendor_id=vendor.id,
                wedding_date=wedding_date,
                db=db,
            )

            # Booked/Red vendor recommendation à¤®à¥‡à¤‚ à¤¨à¤¹à¥€à¤‚ à¤†à¤à¤—à¤¾à¥¤
            if availability["status"] == "booked":
                continue

        review_data = (
            db.query(
                func.avg(Review.rating).label(
                    "average_rating"
                ),
                func.count(Review.id).label(
                    "review_count"
                ),
            )
            .filter(
                Review.vendor_id == vendor.id
            )
            .first()
        )

        average_rating = round(
            float(
                review_data.average_rating or 0
            ),
            1,
        )

        review_count = int(
            review_data.review_count or 0
        )

        active_packages = (
            db.query(VendorPackage)
            .filter(
                VendorPackage.vendor_id == vendor.id,
                VendorPackage.is_active.is_(True),
            )
            .order_by(
                VendorPackage.price.asc()
            )
            .all()
        )

        minimum_package_price = (
            active_packages[0].price
            if active_packages
            else None
        )

        score = 25.0
        maximum_score = 45.0

        match_reasons = [
            f"{vendor.category} service available"
        ]

        # Explainable score details (does not change score calculation)
        match_breakdown = [
            {
                "label": f"{vendor.category} service match",
                "earned": 25,
                "maximum": 25,
            }
        ]

        # -------------------------------------------------
        # STATE SCORE
        # -------------------------------------------------

        if requested_state:
            maximum_score += 12

            if clean_text(vendor.state) == requested_state:
                score += 12
                match_reasons.append(
                    "Same state"
                )

            match_breakdown.append({
                "label": "State match",
                "earned": 12 if clean_text(vendor.state) == requested_state else 0,
                "maximum": 12,
            })

        # -------------------------------------------------
        # DISTRICT SCORE
        # -------------------------------------------------

        if requested_district:
            maximum_score += 18

            if (
                clean_text(vendor.district)
                == requested_district
            ):
                score += 18
                match_reasons.append(
                    "Same district or city"
                )

            match_breakdown.append({
                "label": "District match",
                "earned": 18 if clean_text(vendor.district) == requested_district else 0,
                "maximum": 18,
            })

        # -------------------------------------------------
        # AREA SCORE
        # -------------------------------------------------

        if requested_area:
            maximum_score += 10

            if clean_text(vendor.area) == requested_area:
                score += 10
                match_reasons.append(
                    "Same area"
                )

            match_breakdown.append({
                "label": "Area match",
                "earned": 10 if clean_text(vendor.area) == requested_area else 0,
                "maximum": 10,
            })

        # -------------------------------------------------
        # DATE AVAILABILITY SCORE â€” MAXIMUM 20
        # -------------------------------------------------

        if wedding_date:
            maximum_score += 20

            if availability["status"] == "available":
                score += 20
                match_reasons.append(
                    f"Available on {wedding_date.isoformat()}"
                )

            elif availability["status"] == "discussion":
                score += 8
                match_reasons.append(
                    "Another enquiry is under discussion "
                    f"on {wedding_date.isoformat()}"
                )

            availability_points = (
                20 if availability["status"] == "available"
                else 8 if availability["status"] == "discussion"
                else 0
            )
            match_breakdown.append({
                "label": "Wedding date availability",
                "earned": availability_points,
                "maximum": 20,
            })

        # -------------------------------------------------
        # RATING SCORE â€” MAXIMUM 10
        # -------------------------------------------------

        rating_score = (
            average_rating / 5
        ) * 10

        score += rating_score

        match_breakdown.append({
            "label": "Customer rating",
            "earned": round(rating_score, 1),
            "maximum": 10,
        })

        if average_rating >= 4:
            match_reasons.append(
                f"Highly rated: {average_rating}/5"
            )

        # -------------------------------------------------
        # VERIFIED SCORE â€” MAXIMUM 5
        # -------------------------------------------------

        if vendor.is_verified:
            score += 5
            match_reasons.append(
                "Milan verified vendor"
            )

        match_breakdown.append({
            "label": "Verified vendor",
            "earned": 5 if vendor.is_verified else 0,
            "maximum": 5,
        })

       # -------------------------------------------------
        # PROFILE COMPLETENESS â€” MAXIMUM 5
        # -------------------------------------------------

        profile_completeness = (
            calculate_profile_completeness(
                vendor
            )
        )

        score += profile_completeness * 5

        match_breakdown.append({
            "label": "Profile completeness",
            "earned": round(profile_completeness * 5, 1),
            "maximum": 5,
        })

        if profile_completeness >= 0.80:
            match_reasons.append(
                "Complete business profile"
            )

        match_score = round(
            min(
                (score / maximum_score) * 100,
                100,
            ),
            1,
        )

        recommendations.append({
            "vendor": {
                "id": vendor.id,
                "user_id": vendor.user_id,
                "business_name": vendor.business_name,
                "category": vendor.category,
                "phone": vendor.phone,
                "address": vendor.address,
                "state": vendor.state,
                "district": vendor.district,
                "area": vendor.area,
                "pincode": vendor.pincode,
                "description": vendor.description,
                "is_verified": vendor.is_verified,
                "profile_views": vendor.profile_views,
            },
            "ai_match": {
                "match_score": match_score,
                "match_label": (
                "Excellent"
                if match_score >= 85
                else "Great"
                if match_score >= 70
                else "Good"
                if match_score >= 50
                else "Possible"
            ),
                "match_reasons": match_reasons,
                "match_breakdown": match_breakdown,
            },
            "rating": {
                "average": average_rating,
                "review_count": review_count,
            },
            "pricing": {
                "minimum_package_price": (
                    minimum_package_price
                ),
                "active_package_count": len(
                    active_packages
                ),
            },
            "availability": availability,
            "profile_completeness": round(
                profile_completeness * 100
            ),
        })

    recommendations.sort(
        key=lambda item: (
            item["ai_match"]["match_score"],
            item["rating"]["average"],
            item["rating"]["review_count"],
            item["vendor"]["profile_views"],
        ),
        reverse=True,
    )

    selected_recommendations = (
        recommendations[:limit]
    )

    return {
        "message": (
            "AI vendor recommendations generated "
            "successfully."
        ),
        "recommendation_method": (
            "Explainable weighted matching"
        ),
        "search": {
            "category": category,
            "state": state,
            "district": district,
            "area": area,
            "wedding_date": (
                wedding_date.isoformat()
                if wedding_date
                else None
            ),
        },
        "count": len(
            selected_recommendations
        ),
        "recommendations": (
            selected_recommendations
        ),
    }