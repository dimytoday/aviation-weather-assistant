"""Shared API schemas."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Body of every 400/404/503 — matches FastAPI's default HTTPException body.

    Declared only so Swagger documents the error shape; it adds no logic.
    """

    detail: str
