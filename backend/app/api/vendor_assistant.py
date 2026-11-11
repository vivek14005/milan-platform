import re
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.models.vendor import Vendor
from app.schemas.vendor_assistant import (
    VendorAssistantAction,
    VendorAssistantChatRequest,
    VendorAssistantChatResponse,
    VendorAssistantExecuteRequest,
)
from app.api.vendor_calendar import update_vendor_calendar_day
from app.schemas.vendor_calendar import VendorCalendarDayUpdate

router = APIRouter(
    prefix="/vendor-assistant",
    tags=["Vendor Assistant"],
)


# =========================================================
# SUPPORTED COMMAND SUGGESTIONS
# =========================================================

DEFAULT_SUGGESTIONS = [
    "Open dashboard",
    "Open enquiries",
    "Open packages",
    "Open calendar",
    "December calendar dikhao",
    "15 December available karo",
    "20 December discussion mark karo",
    "25 December booked karo",
]


# =========================================================
# MONTH NAMES
# =========================================================

MONTH_NAMES = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


# =========================================================
# NAVIGATION COMMANDS
# =========================================================

NAVIGATION_COMMANDS = {
    "dashboard": "/vendor-dashboard",
    "home": "/",
    "enquiry": "/vendor-dashboard",
    "enquiries": "/vendor-dashboard",
    "package": "/vendor-packages",
    "packages": "/vendor-packages",
    "calendar": "/vendor-calendar",
    "booking calendar": "/vendor-calendar",
    "bookings": "/my-bookings",
    "my bookings": "/my-bookings",
    "profile": "/vendor-profile-setup",
    "business profile": "/vendor-profile-setup",
    "portfolio": "/vendor-profile-setup",
    "verification": "/vendor-verification",
}


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def normalize_text(value: str) -> str:
    text = str(value or "").strip().lower()

    text = re.sub(
        r"\s+",
        " ",
        text,
    )

    return text


def get_vendor(
    db: Session,
    current_user: dict,
) -> Vendor:
    user_id_value = current_user.get("sub")

    if not user_id_value:
        raise HTTPException(
            status_code=401,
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
            status_code=404,
            detail="User not found.",
        )

    role = str(user.role or "").strip().lower()

    if role != "vendor":
        raise HTTPException(
            status_code=403,
            detail="Only vendors can use Vendor Assistant.",
        )

    vendor = (
        db.query(Vendor)
        .filter(Vendor.user_id == user_id)
        .first()
    )

    if not vendor:
        raise HTTPException(
            status_code=404,
            detail="Vendor profile not found.",
        )

    return vendor


def find_month(text: str) -> Optional[int]:
    for month_name, month_number in MONTH_NAMES.items():
        if re.search(
            rf"\b{re.escape(month_name)}\b",
            text,
        ):
            return month_number

    return None


def find_year(text: str) -> Optional[int]:
    match = re.search(
        r"\b(20\d{2})\b",
        text,
    )

    if not match:
        return None

    year = int(match.group(1))

    if year < 2020 or year > 2100:
        return None

    return year


def find_day(text: str) -> Optional[int]:
    match = re.search(
        r"\b([1-9]|[12]\d|3[01])(?:st|nd|rd|th)?\b",
        text,
    )

    if not match:
        return None

    return int(match.group(1))


def create_calendar_date(
    text: str,
) -> Optional[str]:
    day = find_day(text)
    month = find_month(text)
    year = find_year(text)

    if day is None or month is None:
        return None

    if year is None:
        year = date.today().year

    try:
        selected_date = date(
            year,
            month,
            day,
        )
    except ValueError:
        return None

    return selected_date.isoformat()


def find_calendar_status(
    text: str,
) -> Optional[str]:
    available_words = [
        "available",
        "free",
        "green",
        "khali",
        "khaali",
    ]

    discussion_words = [
        "discussion",
        "discuss",
        "yellow",
        "baat chal rahi",
        "baat chal rhi",
        "talking",
    ]

    booked_words = [
        "booked",
        "booking",
        "red",
        "block",
        "blocked",
        "busy",
    ]

    for word in available_words:
        if word in text:
            return "available"

    for word in discussion_words:
        if word in text:
            return "discussion"

    for word in booked_words:
        if word in text:
            return "booked"

    return None


def find_navigation_path(
    text: str,
) -> Optional[tuple[str, str]]:
    navigation_words = [
        "open",
        "show",
        "dikhao",
        "kholo",
        "le chalo",
        "go to",
    ]

    has_navigation_word = any(
        word in text
        for word in navigation_words
    )

    if not has_navigation_word:
        return None

    sorted_commands = sorted(
        NAVIGATION_COMMANDS.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    )

    for command_name, path in sorted_commands:
        if command_name in text:
            return command_name, path

    return None


def unsupported_response() -> VendorAssistantChatResponse:
    return VendorAssistantChatResponse(
        message=(
            "Sorry, main abhi is task ko complete nahi kar sakta. "
            "Please supported commands mein se koi command select karein."
        ),
        understood=False,
        requires_confirmation=False,
        action=VendorAssistantAction(
            action_type="unsupported",
        ),
        suggestions=DEFAULT_SUGGESTIONS,
    )


# =========================================================
# ASSISTANT CAPABILITIES
# =========================================================

@router.get("/capabilities")
def get_vendor_assistant_capabilities(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    vendor = get_vendor(
        db=db,
        current_user=current_user,
    )

    return {
        "vendor_id": vendor.id,
        "title": "Milan Vendor Assistant",
        "description": (
            "This assistant supports predefined vendor commands. "
            "Calendar changes always require vendor confirmation."
        ),
        "can_do": [
            "Open Vendor Dashboard",
            "Open Enquiries",
            "Open Vendor Packages",
            "Open Booking Calendar",
            "Open My Bookings",
            "Open Business Profile",
            "Open Verification",
            "Show a monthly calendar",
            "Check a date's availability",
            "Mark a date Available",
            "Mark a date Discussion",
            "Mark a date Booked",
        ],
        "cannot_do": [
            "Cancel a confirmed customer booking",
            "Accept or reject payments automatically",
            "Read unsupported open-ended questions",
            "Change account passwords",
            "Access another vendor's information",
        ],
        "suggestions": DEFAULT_SUGGESTIONS,
    }


# =========================================================
# CHAT COMMAND PARSER
# =========================================================

@router.post(
    "/chat",
    response_model=VendorAssistantChatResponse,
)
def vendor_assistant_chat(
    request: VendorAssistantChatRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    get_vendor(
        db=db,
        current_user=current_user,
    )

    text = normalize_text(
        request.message
    )

    if not text:
        return unsupported_response()

    # -----------------------------------------------------
    # NAVIGATION COMMAND
    # -----------------------------------------------------

    navigation = find_navigation_path(text)

    if navigation:
        command_name, path = navigation

        return VendorAssistantChatResponse(
            message=(
                f"{command_name.title()} open kiya ja raha hai."
            ),
            understood=True,
            requires_confirmation=False,
            action=VendorAssistantAction(
                action_type="navigate",
                path=path,
            ),
            suggestions=DEFAULT_SUGGESTIONS,
        )

    # -----------------------------------------------------
    # SHOW MONTH CALENDAR
    # -----------------------------------------------------

    month = find_month(text)
    year = find_year(text)

    show_month_words = [
        "calendar dikhao",
        "calendar show",
        "month dikhao",
        "monthly calendar",
        "calendar kholo",
    ]

    if (
        month is not None
        and any(word in text for word in show_month_words)
    ):
        selected_year = (
            year
            if year is not None
            else date.today().year
        )

        return VendorAssistantChatResponse(
            message=(
                "Selected month ka booking calendar "
                "open kiya ja raha hai."
            ),
            understood=True,
            requires_confirmation=False,
            action=VendorAssistantAction(
                action_type="show_month",
                year=selected_year,
                month=month,
                path="/vendor-calendar",
            ),
            suggestions=DEFAULT_SUGGESTIONS,
        )

    # -----------------------------------------------------
    # DATE AVAILABILITY CHECK
    # -----------------------------------------------------

    calendar_date = create_calendar_date(text)

    check_words = [
        "check",
        "status",
        "available hai",
        "free hai",
        "khali hai",
        "khaali hai",
        "availability",
    ]
    if (
    calendar_date is not None
    and calendar_status is not None
    ):
        return VendorAssistantChatResponse(
            message=(
                f"{calendar_date} ki availability check ki ja rahi hai."
            ),
            understood=True,
            requires_confirmation=False,
            action=VendorAssistantAction(
                action_type="check_date",
                calendar_date=calendar_date,
            ),
            suggestions=DEFAULT_SUGGESTIONS,
        )

    # -----------------------------------------------------
    # CALENDAR STATUS UPDATE
    # -----------------------------------------------------

    calendar_status = find_calendar_status(text)

    update_words = [
        "mark",
        "karo",
        "kar do",
        "set",
        "change",
        "block",
    ]

    if (
        calendar_date is not None
        and calendar_status is not None
        and any(word in text for word in update_words)
    ):
        status_labels = {
            "available": "Available (Green)",
            "discussion": "Discussion (Yellow)",
            "booked": "Booked (Red)",
        }

        return VendorAssistantChatResponse(
            message=(
                f"{calendar_date} ko "
                f"{status_labels[calendar_status]} mark karne ke liye "
                "aapki confirmation required hai."
            ),
            understood=True,
            requires_confirmation=True,
            action=VendorAssistantAction(
                action_type="update_calendar",
                calendar_date=calendar_date,
                calendar_status=calendar_status,
                reason="Updated using Milan Vendor Assistant",
            ),
            suggestions=DEFAULT_SUGGESTIONS,
        )

    # -----------------------------------------------------
    # UNSUPPORTED COMMAND
    # -----------------------------------------------------

    return unsupported_response()
@router.post("/execute")
def execute_vendor_assistant_action(
    request: VendorAssistantExecuteRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    get_vendor(
        db=db,
        current_user=current_user,
    )

    action = request.action

    if action.action_type != "update_calendar":
        raise HTTPException(
            status_code=400,
            detail="Only calendar update actions can be executed.",
        )

    if not request.confirmation_accepted:
        raise HTTPException(
            status_code=400,
            detail="Please confirm before updating the calendar.",
        )

    if not action.calendar_date:
        raise HTTPException(
            status_code=400,
            detail="Calendar date is required.",
        )

    if action.calendar_status not in {
        "available",
        "discussion",
        "booked",
    }:
        raise HTTPException(
            status_code=400,
            detail="Invalid calendar status.",
        )

    try:
        selected_date = date.fromisoformat(
            action.calendar_date
        )
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid calendar date.",
        )

    calendar_data = VendorCalendarDayUpdate(
        calendar_date=selected_date,
        status=action.calendar_status,
        reason=(
            action.reason
            or "Updated using Milan Vendor Assistant"
        ),
        confirmation_accepted=True,
    )

    result = update_vendor_calendar_day(
        calendar_data=calendar_data,
        db=db,
        current_user=current_user,
    )

    return {
        "message": "Vendor Assistant completed the calendar update.",
        "assistant_warning": (
            "Please check your calendar once. "
            "Changing calendar status does not cancel a booking."
        ),
        "result": result,
    }