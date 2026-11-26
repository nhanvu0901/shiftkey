from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator



Category = Literal[
    "new_shift", "swap_result", "team_schedule", "deadline", "info_only", "not_related",
]


class Notification(BaseModel):
    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    sender: str = Field(min_length=1)
    received_at: AwareDatetime
    text: str = Field(min_length=1)

    @field_validator("received_at", mode="before")
    @classmethod
    def parse_received_at(cls, value: object) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                pass
        raise ValueError("received_at must be an ISO 8601 datetime with a timezone")


class NotificationAnalysis(Notification):
    category: Category | None
    confidence: float | None = Field(ge=0, le=1, allow_inf_nan=False)
    needs_review: bool
