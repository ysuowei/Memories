"""远程 LLM 调用封装。

支持两种协议（按数据库 model_configs.api_type 字段分发）：
- openai     OpenAI 兼容 Chat Completions（POST {base_url}/chat/completions）
- anthropic  Anthropic 原生 Messages API（POST {base_url}/messages）

对外接口保持不变：
- chat_complete:        非流式，一次返回完整字符串
- chat_complete_stream: 流式生成器，逐 delta 产出文本片段

异常统一包装为 RemoteServiceError("llm", ...)。
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Iterator, Literal

import httpx

from app.shared import config, http_client
from app.shared.exceptions import ConfigError, RemoteServiceError

logger = logging.getLogger(__name__)

ANTHROPIC_VERSION = "2023-06-01"


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


def _resolve_provider():
    """读取 active LLM 配置（含 api_type）。"""
    from app.modules.model_config import service as model_config_service

    provider = model_config_service.get_active_provider("llm")
    if not provider.api_key:
        raise ConfigError("active llm api_key is empty")
    return provider


# ── OpenAI 兼容 ─────────────────────────────────────────

def _openai_payload(
    messages: list[ChatMessage],
    *,
    stream: bool,
    model: str,
    max_tokens: int | None,
    temperature: float | None,
) -> dict:
    return {
        "model": model,
        "messages": [{"role": m.role, "content": m.content} for m in messages],
        "stream": stream,
        "max_tokens": max_tokens if max_tokens is not None else config.LLM_MAX_TOKENS,
        "temperature": temperature if temperature is not None else config.LLM_TEMPERATURE,
    }


def _openai_headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _openai_chat_complete(
    base_url: str, api_key: str, default_model: str, messages: list[ChatMessage],
    *, model: str | None, max_tokens: int | None, temperature: float | None,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = _openai_payload(
        messages, stream=False, model=model or default_model,
        max_tokens=max_tokens, temperature=temperature,
    )
    try:
        response = http_client.get_client().post(
            url, json=payload, headers=_openai_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise RemoteServiceError("llm", f"request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RemoteServiceError(
            "llm", f"http {response.status_code}: {response.text[:200]}",
            status_code=response.status_code,
        )
    try:
        body = response.json()
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise RemoteServiceError("llm", f"invalid response body: {exc}") from exc


def _openai_chat_stream(
    base_url: str, api_key: str, default_model: str, messages: list[ChatMessage],
    *, model: str | None, max_tokens: int | None, temperature: float | None,
) -> Iterator[str]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = _openai_payload(
        messages, stream=True, model=model or default_model,
        max_tokens=max_tokens, temperature=temperature,
    )
    client = http_client.get_client()
    try:
        with client.stream(
            "POST", url, json=payload, headers=_openai_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        ) as response:
            if response.status_code >= 400:
                err_body = response.read().decode("utf-8", errors="replace")[:200]
                raise RemoteServiceError(
                    "llm", f"http {response.status_code}: {err_body}",
                    status_code=response.status_code,
                )
            for line in response.iter_lines():
                if not line:
                    continue
                if line.startswith("data: "):
                    data = line[len("data: "):].strip()
                elif line.startswith("data:"):
                    data = line[len("data:"):].strip()
                else:
                    continue
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk["choices"][0].get("delta", {})
                    text = delta.get("content")
                except (KeyError, IndexError, ValueError, TypeError):
                    continue
                if text:
                    yield text
    except httpx.HTTPError as exc:
        raise RemoteServiceError("llm", f"stream failed: {exc}") from exc


# ── Anthropic Messages ──────────────────────────────────

def _anthropic_split(messages: list[ChatMessage]) -> tuple[str | None, list[dict]]:
    """Anthropic 协议要求 system 单独传，user/assistant 进 messages。"""
    system_parts: list[str] = []
    convo: list[dict] = []
    for m in messages:
        if m.role == "system":
            system_parts.append(m.content)
        else:
            convo.append({"role": m.role, "content": m.content})
    system = "\n\n".join(p for p in system_parts if p) if system_parts else None
    return system, convo


def _anthropic_payload(
    messages: list[ChatMessage],
    *,
    stream: bool,
    model: str,
    max_tokens: int | None,
    temperature: float | None,
) -> dict:
    system, convo = _anthropic_split(messages)
    payload: dict = {
        "model": model,
        "messages": convo,
        "stream": stream,
        "max_tokens": max_tokens if max_tokens is not None else config.LLM_MAX_TOKENS,
        "temperature": temperature if temperature is not None else config.LLM_TEMPERATURE,
    }
    if system:
        payload["system"] = system
    return payload


def _anthropic_headers(api_key: str) -> dict:
    return {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }


def _anthropic_chat_complete(
    base_url: str, api_key: str, default_model: str, messages: list[ChatMessage],
    *, model: str | None, max_tokens: int | None, temperature: float | None,
) -> str:
    url = base_url.rstrip("/") + "/messages"
    payload = _anthropic_payload(
        messages, stream=False, model=model or default_model,
        max_tokens=max_tokens, temperature=temperature,
    )
    try:
        response = http_client.get_client().post(
            url, json=payload, headers=_anthropic_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise RemoteServiceError("llm", f"request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RemoteServiceError(
            "llm", f"http {response.status_code}: {response.text[:200]}",
            status_code=response.status_code,
        )
    try:
        body = response.json()
        # content 是 [{"type":"text","text":"..."},...]，取所有 text 拼接
        parts = [b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"]
        return "".join(parts)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise RemoteServiceError("llm", f"invalid response body: {exc}") from exc


def _anthropic_chat_stream(
    base_url: str, api_key: str, default_model: str, messages: list[ChatMessage],
    *, model: str | None, max_tokens: int | None, temperature: float | None,
) -> Iterator[str]:
    """Anthropic SSE：事件类型行 `event: <name>` + 数据行 `data: {...}`。

    需要的事件：
    - content_block_delta:  { delta: { type: "text_delta", text: "..." } }
    - message_stop:         结束
    - error:                抛出
    """
    url = base_url.rstrip("/") + "/messages"
    payload = _anthropic_payload(
        messages, stream=True, model=model or default_model,
        max_tokens=max_tokens, temperature=temperature,
    )
    client = http_client.get_client()
    try:
        with client.stream(
            "POST", url, json=payload, headers=_anthropic_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        ) as response:
            if response.status_code >= 400:
                err_body = response.read().decode("utf-8", errors="replace")[:200]
                raise RemoteServiceError(
                    "llm", f"http {response.status_code}: {err_body}",
                    status_code=response.status_code,
                )
            current_event = ""
            for line in response.iter_lines():
                if not line:
                    current_event = ""
                    continue
                if line.startswith("event:"):
                    current_event = line[len("event:"):].strip()
                    continue
                if line.startswith("data: "):
                    data = line[len("data: "):].strip()
                elif line.startswith("data:"):
                    data = line[len("data:"):].strip()
                else:
                    continue
                if not data:
                    continue
                try:
                    chunk = json.loads(data)
                except (ValueError, TypeError):
                    continue
                if current_event == "content_block_delta":
                    delta = chunk.get("delta", {})
                    if delta.get("type") == "text_delta":
                        text = delta.get("text")
                        if text:
                            yield text
                elif current_event == "message_stop":
                    break
                elif current_event == "error":
                    err = chunk.get("error", {}).get("message", "anthropic error")
                    raise RemoteServiceError("llm", err)
    except httpx.HTTPError as exc:
        raise RemoteServiceError("llm", f"stream failed: {exc}") from exc


# ── 公开接口（按 api_type 分发） ────────────────────────

def chat_complete(
    messages: list[ChatMessage],
    *,
    model: str | None = None,
    provider: "Any | None" = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> str:
    """非流式 chat completion。若传入 provider 则使用其连接信息，否则走 active 默认。"""
    if not messages:
        raise ValueError("chat_complete() requires at least one message")

    if provider is None:
        provider = _resolve_provider()

    if provider.api_type == "anthropic":
        return _anthropic_chat_complete(
            provider.base_url, provider.api_key, provider.model_name, messages,
            model=model, max_tokens=max_tokens, temperature=temperature,
        )
    return _openai_chat_complete(
        provider.base_url, provider.api_key, provider.model_name, messages,
        model=model, max_tokens=max_tokens, temperature=temperature,
    )


def chat_complete_stream(
    messages: list[ChatMessage],
    *,
    model: str | None = None,
    provider: "Any | None" = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> Iterator[str]:
    """流式 chat completion。若传入 provider 则使用其连接信息，否则走 active 默认。"""
    if not messages:
        raise ValueError("chat_complete_stream() requires at least one message")

    if provider is None:
        provider = _resolve_provider()

    if provider.api_type == "anthropic":
        return _anthropic_chat_stream(
            provider.base_url, provider.api_key, provider.model_name, messages,
            model=model, max_tokens=max_tokens, temperature=temperature,
        )
    return _openai_chat_stream(
        provider.base_url, provider.api_key, provider.model_name, messages,
        model=model, max_tokens=max_tokens, temperature=temperature,
    )
