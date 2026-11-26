import math

from app.clients.openrouter import OpenRouterClient
from app.models.analysis import AnalyzeNotificationsResponse
from app.models.notification import Notification, NotificationAnalysis
from app.prompts.notifications import NOTIFICATION_QUESTIONS


def _valid_confidence(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 0 <= value <= 1 and math.isfinite(value):
            return value
    return None


class NotificationService:
    def __init__(
        self,
        client: OpenRouterClient,
        decision_model: str,
        confidence_min: float = 0.60,
    ):
        self.client = client
        self.decision_model = decision_model
        self.confidence_min = confidence_min

    def analyze(self, notifications: list[Notification]) -> AnalyzeNotificationsResponse:
        results = [self._analyze_notification(notification) for notification in notifications]
        return AnalyzeNotificationsResponse(
            notifications=results
        )

    def _analyze_notification(self, notification: Notification) -> NotificationAnalysis:
        response = self.client.post_json("/api/alpha/decisions", {
            "model": self.decision_model,
            "state": notification.model_dump_json(),
            "questions": NOTIFICATION_QUESTIONS,
        })
        answers = response.get("answers")
        if not isinstance(answers, dict):
            answers = {}
        category = answers.get("category")
        if not isinstance(category, dict):
            category = {}
        category_label = category.get("choice") if category.get("type") == "choice" else None
        if not isinstance(category_label, str) or category_label not in NOTIFICATION_QUESTIONS["category"]["criteria"]:
            category_label = None
        confidence = _valid_confidence(category.get("confidence"))
        needs_review = (
            category_label is None or confidence is None or confidence < self.confidence_min
        )
        return NotificationAnalysis(
            **notification.model_dump(), category=category_label, confidence=confidence,
            needs_review=needs_review,
        )
