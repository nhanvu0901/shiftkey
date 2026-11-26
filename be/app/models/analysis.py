from pydantic import BaseModel, Field

from app.models.notification import Notification, NotificationAnalysis


class AnalyzeNotificationsRequest(BaseModel):
    notifications: list[Notification] = Field(min_length=1)


class AnalyzeNotificationsResponse(BaseModel):
    notifications: list[NotificationAnalysis]
