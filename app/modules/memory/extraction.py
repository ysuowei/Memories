"""LLM 驱动的实体/主题/摘要提取。

从对话内容中提取结构化信息：
- entities: 人名、地名、产品名、技术术语等命名实体
- topics: 对话涉及的主题标签
- summary: 一句话摘要
"""
from __future__ import annotations

import json
import logging
import re

from app.shared import llm
from app.shared.llm import ChatMessage

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT = """从以下对话中提取结构化信息，返回严格的 JSON 格式（不要包含 markdown 代码块标记）：

用户: {user_query}
AI: {ai_response}

要求：
1. entities: 提取对话中出现的命名实体（人名、地名、组织名、产品名、技术术语），最多 10 个
2. topics: 提取对话涉及的主题标签（如"编程"、"健康"、"旅行"），最多 5 个
3. summary: 用一句话概括这段对话的核心内容（不超过 50 字）

返回格式：
{{"entities": ["实体1", "实体2"], "topics": ["主题1", "主题2"], "summary": "一句话摘要"}}"""


def _parse_json_lenient(raw: str) -> dict:
    """尽量从 LLM 输出中解析出 JSON 对象，容忍代码围栏与首尾噪声。"""
    text = raw.strip()
    # 去掉 ```json ... ``` 围栏
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 退而求其次：抓第一个 { 到最后一个 } 之间的内容
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("no JSON object in LLM response")


def extract(user_query: str, ai_response: str) -> tuple[list[str], list[str], str | None]:
    """提取实体、主题和摘要。

    Returns:
        (entities, topics, summary) — 失败时返回 ([], [], None)
    """
    try:
        prompt = _EXTRACTION_PROMPT.format(
            user_query=user_query[:500],
            ai_response=ai_response[:1000],
        )
        result = llm.chat_complete(
            [ChatMessage(role="user", content=prompt)],
            max_tokens=800,
            temperature=0.1,
        )
        data = _parse_json_lenient(result)
        entities = [str(e) for e in data.get("entities", []) if e][:10]
        topics = [str(t) for t in data.get("topics", []) if t][:5]
        summary = str(data.get("summary", ""))[:100] or None
        return entities, topics, summary
    except Exception as exc:  # noqa: BLE001
        logger.warning("extraction failed (non-blocking): %s", exc)
        return [], [], None
