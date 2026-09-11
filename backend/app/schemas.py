from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class StudentCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    external_id: str | None = None


class DiscussionCreate(BaseModel):
    group_id: int
    title: str = Field(min_length=1, max_length=180)
    topic: str = ""


class UtteranceCreate(BaseModel):
    student_id: int
    text: str = Field(min_length=1)


class CriterionUpdate(BaseModel):
    weight: float | None = Field(default=None, ge=0, le=10)
    active: bool | None = None
