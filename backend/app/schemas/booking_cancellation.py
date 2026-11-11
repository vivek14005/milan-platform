from typing import Literal, Optional

from pydantic import BaseModel, field_validator


class BookingCancellationCreate(BaseModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value):
        cleaned_value = value.strip()

        if len(cleaned_value) < 5:
            raise ValueError(
                "Cancellation reason must be at least 5 characters."
            )

        if len(cleaned_value) > 1000:
            raise ValueError(
                "Cancellation reason cannot exceed 1000 characters."
            )

        return cleaned_value


class BookingCancellationReview(BaseModel):
    action: Literal[
        "accept",
        "reject",
    ]

    review_note: Optional[str] = None

    @field_validator("review_note")
    @classmethod
    def validate_review_note(cls, value):
        if value is None:
            return None

        cleaned_value = value.strip()

        if len(cleaned_value) > 1000:
            raise ValueError(
                "Review note cannot exceed 1000 characters."
            )

        return cleaned_value or None


class BookingCancellationWithdraw(BaseModel):
    confirmation_accepted: bool = False