from datetime import date
from typing import Optional

from pydantic import BaseModel, field_validator


ALLOWED_CALENDAR_STATUSES = {
    "available",
    "discussion",
    "booked",
}


class VendorCalendarDayUpdate(BaseModel):
    calendar_date: date
    status: str
    reason: Optional[str] = None
    confirmation_accepted: bool = False

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        normalized_value = value.strip().lower()

        if normalized_value not in ALLOWED_CALENDAR_STATUSES:
            raise ValueError(
                "Status must be available, discussion or booked."
            )

        return normalized_value

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):
        if value is None:
            return None

        cleaned_value = value.strip()

        if len(cleaned_value) > 500:
            raise ValueError(
                "Reason cannot be more than 500 characters."
            )

        return cleaned_value or None


class VendorCalendarAIAction(BaseModel):
    message: str

    @field_validator("message")
    @classmethod
    def validate_message(cls, value):
        cleaned_value = value.strip()

        if len(cleaned_value) < 2:
            raise ValueError(
                "Please enter a valid calendar instruction."
            )

        if len(cleaned_value) > 500:
            raise ValueError(
                "Calendar instruction is too long."
            )

        return cleaned_value