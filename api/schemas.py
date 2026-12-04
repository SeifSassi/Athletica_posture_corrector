from typing import Optional

from pydantic import BaseModel, Field, model_validator


class StartSessionRequest(BaseModel):
    exercise: str = Field(..., min_length=1)
    target_reps: int = Field(..., gt=0)
    target_sets: int = Field(..., gt=0)
    rest_seconds: Optional[int] = Field(default=None, ge=1)
    user_id: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_rest_requirements(self) -> "StartSessionRequest":
        if self.target_sets > 1 and self.rest_seconds is None:
            raise ValueError("rest_seconds is required when target_sets > 1")
        return self


class SessionStartResponse(BaseModel):
    ok: bool
    session_id: str
    message: str


class SessionStopResponse(BaseModel):
    ok: bool
    session_id: str
    message: str
    final_stats: dict
