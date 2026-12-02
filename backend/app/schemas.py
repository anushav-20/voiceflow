from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: str
    email: str
    name: str
    role: str
    plan: str
    subscription_status: str
    is_active: bool
    created_at: datetime


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    system_prompt: str = Field(min_length=10, max_length=8000)
    first_message: str = Field(default="Hi! How can I help you today?", max_length=500)
    language: str = Field(default="en", max_length=8)
    voice_id: str = Field(default="21m00Tcm4TlvDq8ikWAM", max_length=64)
    tts_model: str = Field(default="eleven_turbo_v2_5", max_length=64)
    stt_model: str = Field(default="scribe_v1", max_length=64)
    llm_model: str = Field(default="gpt-4o-mini", max_length=64)
    temperature: float = Field(default=0.6, ge=0, le=1.5)
    max_turns: int = Field(default=40, ge=1, le=200)


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    system_prompt: str | None = Field(default=None, min_length=10, max_length=8000)
    first_message: str | None = Field(default=None, max_length=500)
    language: str | None = Field(default=None, max_length=8)
    voice_id: str | None = Field(default=None, max_length=64)
    tts_model: str | None = Field(default=None, max_length=64)
    stt_model: str | None = Field(default=None, max_length=64)
    llm_model: str | None = Field(default=None, max_length=64)
    temperature: float | None = Field(default=None, ge=0, le=1.5)
    max_turns: int | None = Field(default=None, ge=1, le=200)
    status: Literal["draft", "deployed", "paused"] | None = None


class AgentOut(ORM):
    id: str
    name: str
    description: str
    system_prompt: str
    first_message: str
    language: str
    voice_id: str
    tts_model: str
    stt_model: str
    llm_model: str
    temperature: float
    max_turns: int
    status: str
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    agent_id: str


class MessageOut(ORM):
    seq: int
    role: str
    text: str
    stt_ms: float | None
    llm_ms: float | None
    tts_ms: float | None
    total_ms: float | None
    created_at: datetime


class ConversationOut(ORM):
    id: str
    agent_id: str
    status: str
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: float
    turn_count: int
    avg_latency_ms: float
    p95_latency_ms: float
    error_count: int
    summary: str
    sentiment: str
    resolved: bool | None


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class ConversationStarted(BaseModel):
    conversation: ConversationOut
    ws_ticket: str
    ws_path: str
    providers: dict[str, str]
    mocked: bool


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ApiKeyOut(ORM):
    id: str
    name: str
    prefix: str
    revoked: bool
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreated(ApiKeyOut):
    key: str  # plaintext, returned exactly once


class ProviderKeyIn(BaseModel):
    provider: Literal["elevenlabs", "openai"]
    api_key: str = Field(min_length=8, max_length=300)


class CheckoutIn(BaseModel):
    plan: Literal["pro", "scale"]


class AdminUserPatch(BaseModel):
    role: Literal["user", "admin"] | None = None
    plan: Literal["free", "pro", "scale"] | None = None
    is_active: bool | None = None
