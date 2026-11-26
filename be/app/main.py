from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.controllers import calendar, health, notifications, review
from app.core.exceptions import ServiceError


def create_app() -> FastAPI:
    application = FastAPI(
        title="ShiftCheck", version="0.1.0",
        description="Classify notifications, match them to calendar events and find schedule conflicts.",
    )

    @application.exception_handler(ServiceError)
    async def service_error_handler(_: Request, error: ServiceError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(error)})

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, error: RequestValidationError) -> JSONResponse:
        # Validation must not echo private notification bodies back into errors.
        details = [{"loc": item["loc"], "type": item["type"], "msg": item["msg"]}
                   for item in error.errors()]
        return JSONResponse(status_code=422, content={"detail": details})

    application.include_router(health.router)
    application.include_router(calendar.router, prefix="/api")
    application.include_router(notifications.router, prefix="/api")
    application.include_router(review.router, prefix="/api")
    return application


app = create_app()
