"""远程 LLM 调用封装（OpenAI 兼容 Chat Completions）。

任务 2.3.1：默认 SiliconFlow，模型与所有参数走 .env。
- chat_complete:        非流式，一次返回完整字符串
- chat_complete_stream: 流式生成器，逐 delta 产出文本片段

异常统一包装为 RemoteServiceError("llm", ...)，与 embeddings / reranker 一致。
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


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


def _resolve_provider() -> tuple[str, str, str]:
    """读取 active LLM 配置，返回 (base_url, api_key, default_model)。"""
    from app.modules.model_config import service as model_config_service

    provider = model_config_service.get_active_provider("llm")
    if not provider.api_key:
        raise ConfigError("active llm api_key is empty")
    return provider.base_url, provider.api_key, provider.model_name


def _build_payload(
    messages: list[ChatMessage],
    *,
    stream: bool,
    model: str | None,
    default_model: str,
    max_tokens: int | None,
    temperature: float | None,
) -> dict:
    return {
        "model": model or default_model,
        "messages": [{"role": m.role, "content": m.content} for m in messages],
        "stream": stream,
        "max_tokens": max_tokens if max_tokens is not None else config.LLM_MAX_TOKENS,
        "temperature": temperature if temperature is not None else config.LLM_TEMPERATURE,
    }


def _headers(api_key: str) -> dict:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def chat_complete(
    messages: list[ChatMessage],
    *,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> str:
    """非流式：发起请求并解析 choices[0].message.content。"""
    if not messages:
        raise ValueError("chat_complete() requires at least one message")

    base_url, api_key, default_model = _resolve_provider()
    url = base_url.rstrip("/") + "/chat/completions"
    payload = _build_payload(
        messages,
        stream=False,
        model=model,
        default_model=default_model,
        max_tokens=max_tokens,
        temperature=temperature,
    )

    try:
        response = http_client.get_client().post(
            url,
            json=payload,
            headers=_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise RemoteServiceError("llm", f"request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RemoteServiceError(
            "llm",
            f"http {response.status_code}: {response.text[:200]}",
            status_code=response.status_code,
        )

    try:
        body = response.json()
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise RemoteServiceError("llm", f"invalid response body: {exc}") from exc


def chat_complete_stream(
    messages: list[ChatMessage],
    *,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> Iterator[str]:
    """流式：迭代器逐步产出 delta.content 字符串片段。

    SSE 协议：每行 `data: {...}`，遇 `data: [DONE]` 终止。
    """
    if not messages:
        raise ValueError("chat_complete_stream() requires at least one message")

    base_url, api_key, default_model = _resolve_provider()
    url = base_url.rstrip("/") + "/chat/completions"
    payload = _build_payload(
        messages,
        stream=True,
        model=model,
        default_model=default_model,
        max_tokens=max_tokens,
        temperature=temperature,
    )

    client = http_client.get_client()
    try:
        with client.stream(
            "POST",
            url,
            json=payload,
            headers=_headers(api_key),
            timeout=config.LLM_TIMEOUT_SECONDS,
        ) as response:
            if response.status_code >= 400:
                # 在错误流中读完 body 再抛
                err_body = response.read().decode("utf-8", errors="replace")[:200]
                raise RemoteServiceError(
                    "llm",
                    f"http {response.status_code}: {err_body}",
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
