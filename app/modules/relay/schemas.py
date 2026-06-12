"""OpenAI / Anthropic 兼容请求响应模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ── OpenAI 兼容格式 ──────────────────────────────────────

class OpenAIChatMessage(BaseModel):
    role: str
    content: str | list | None = None


class OpenAIChatRequest(BaseModel):
    model: str
    messages: list[OpenAIChatMessage]
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    stop: str | list[str] | None = None
    n: int | None = None
    user: str | None = None
    # 扩展字段：支持 RAG 记忆注入
    session_id: str | None = None


class OpenAIUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class OpenAIChoiceMessage(BaseModel):
    role: str = "assistant"
    content: str | None = None


class OpenAIChoice(BaseModel):
    index: int = 0
    message: OpenAIChoiceMessage
    finish_reason: str | None = "stop"
    logprobs: dict | None = None


class OpenAIChatResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[OpenAIChoice]
    usage: OpenAIUsage | None = None
    system_fingerprint: str | None = None


class OpenAIDelta(BaseModel):
    role: str | None = None
    content: str | None = None


class OpenAIStreamChoice(BaseModel):
    index: int = 0
    delta: OpenAIDelta
    finish_reason: str | None = None
    logprobs: dict | None = None


class OpenAIChatChunk(BaseModel):
    id: str
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: list[OpenAIStreamChoice]
    system_fingerprint: str | None = None


# ── Anthropic 格式 ───────────────────────────────────────

class AnthropicMessage(BaseModel):
    role: str
    content: str | list


class AnthropicMessageRequest(BaseModel):
    model: str
    messages: list[AnthropicMessage]
    # Claude Code / cc-switch 会以内容块数组形式发送 system，需同时兼容字符串与数组
    system: str | list | None = None
    stream: bool = False
    max_tokens: int = 4096
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    stop_sequences: list[str] | None = None
    metadata: dict | None = None
    tools: list | None = None
    tool_choice: dict | None = None
    # 扩展字段
    session_id: str | None = None


class AnthropicContentBlock(BaseModel):
    type: str = "text"
    text: str = ""


class AnthropicUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


class AnthropicMessageResponse(BaseModel):
    id: str
    type: str = "message"
    role: str = "assistant"
    content: list[AnthropicContentBlock]
    model: str
    stop_reason: str | None = "end_turn"
    stop_sequence: str | None = None
    usage: AnthropicUsage
    system_fingerprint: str | None = None


# ── 管理端 ───────────────────────────────────────────────

class RelaySettingsResponse(BaseModel):
    auth_enabled: bool
    rag_enabled: bool
    ip_whitelist: list[str]


class RelaySettingsUpdate(BaseModel):
    auth_enabled: bool | None = None
    rag_enabled: bool | None = None
    ip_whitelist: list[str] | None = None


class RelayApiKeyCreate(BaseModel):
    user_id: str
    name: str = ""


class RelayApiKeyResponse(BaseModel):
    id: str
    user_id: str
    key_prefix: str
    name: str
    enabled: bool
    created_at: str | None = None
    last_used_at: str | None = None
    username: str | None = None
    key: str | None = None  # 仅创建时返回明文
