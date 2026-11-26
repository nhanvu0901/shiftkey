from pydantic import BaseModel, Field, computed_field
from app.models.notification import Notification


class DraftChecks(BaseModel):
    facts_ok: bool
    ai_ok: bool | None = None
    ai_probability: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    issues: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def passed(self) -> bool:
        return self.facts_ok and self.ai_ok is True


class MessageDraft(BaseModel):
    text: str
    checks: DraftChecks


class DraftCheckRequest(BaseModel):
    text: str = Field(min_length=1)
    notifications: list[Notification] = Field(default_factory=list)
