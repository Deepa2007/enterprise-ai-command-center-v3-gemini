from pydantic import BaseModel, Field
from typing import Literal

class LoginRequest(BaseModel):
    username: str
    password: str

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: str | None = None

class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str = ""

class ChatResponse(BaseModel):
    conversation_id: str
    answer: str
    agent: str
    citations: list[dict] = []
    approval_required: bool = False
    approval_id: int | None = None

class ActionRequest(BaseModel):
    action_type: Literal["email.send", "slack.post", "github.pull_request"]
    payload: dict
    conversation_id: str | None = None

class SQLQueryRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=10000)
    params: dict = Field(default_factory=dict)
