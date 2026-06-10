"""Prompt 模板与 token 估算。

任务 2.3.2：
- SYSTEM_PROMPT：系统角色提示，固定模板（CLAUDE.md §7.4）
- format_docs：把检索到的记忆格式化为人类可读片段
- build_messages：组装 messages 列表（system + user），含动态上下文裁剪

任务 4.1.4：
- 接入 tiktoken 真实 tokenizer（可选，fallback 到字符估算）
- max_context_tokens 从 config.LLM_CONTEXT_WINDOW 动态读取
- 预留 max_tokens 输出空间，防止上下文溢出
"""
from __future__ import annotations

import logging

from app.modules.retrieval.schemas import RetrievedMemory
from app.shared import config
from app.shared.llm import ChatMessage

logger = logging.getLogger(__name__)

# ── Tokenizer（尝试 tiktoken，失败则 fallback）───────────
_tokenizer: object | None = None


def _load_tokenizer() -> object | None:
    """懒加载 tiktoken，找不到则 fallback 到字符估算。"""
    global _tokenizer
    if _tokenizer is not None:
        return _tokenizer if _tokenizer is not False else None  # noqa: E712
    try:
        import tiktoken
        _tokenizer = tiktoken.get_encoding("cl100k_base")
        logger.info("using tiktoken cl100k_base for token counting")
        return _tokenizer
    except Exception:
        _tokenizer = False
        logger.info("tiktoken not available, falling back to char estimation")
        return None


def estimate_tokens(text: str) -> int:
    """Token 计数：优先 tiktoken，失败则字符估算。

    字符估算规则：CJK 字符按 1 计，其他按 0.25 计。
    """
    if not text:
        return 0

    enc = _load_tokenizer()
    if enc is not None:
        try:
            return len(enc.encode(text))
        except Exception:
            pass

    cjk = 0
    other = 0
    for ch in text:
        if "一" <= ch <= "鿿":
            cjk += 1
        else:
            other += 1
    return cjk + (other + 3) // 4


SYSTEM_PROMPT = (
    "你是一个有长期记忆能力的 AI 助手。\n"
    "在回答用户问题前，你会先查阅【相关历史记忆】，这些是用户在过往对话中提供的事实或偏好。\n"
    "回答规则：\n"
    "1. 优先利用相关历史记忆中的事实，确保回答与历史一致\n"
    "2. 若历史信息与当前问题相关性不强，正常回答即可，不要强行套用历史\n"
    "3. 若历史信息相互矛盾，以最新的为准\n"
    "4. 用简洁、自然的中文回答，不要复述记忆原文\n"
)


def _context_budget() -> int:
    """计算可用于注入记忆的 token 预算。

    budget = context_window - max_tokens(output预留) - system_prompt - user_estimate
    保留 10% 安全余量。
    """
    window = config.LLM_CONTEXT_WINDOW
    output = config.LLM_MAX_TOKENS
    available = int(window * 0.9)  # 10% 安全余量
    budget = available - output - estimate_tokens(SYSTEM_PROMPT)
    return max(0, budget)


def format_docs(memories: list[RetrievedMemory]) -> str:
    """把检索到的记忆格式化为多行文本。

    顺序约定：调用方已按 final_score 降序传入，本函数仅按下标编号。
    """
    if not memories:
        return ""
    lines: list[str] = ["【相关历史记忆】"]
    for i, m in enumerate(memories, start=1):
        archived_label = " [已归档]" if m.is_archived else ""
        lines.append(
            f"[#{i}{archived_label} 相关性={m.relevance_score:.2f} 重要性={m.importance_score:.2f}]"
        )
        if m.summary:
            lines.append(f"摘要: {m.summary}")
        else:
            lines.append(f"Q: {m.user_query}")
            lines.append(f"A: {m.ai_response}")
        lines.append("")
    return "\n".join(lines).rstrip()


def build_messages(
    user_message: str,
    retrieved: list[RetrievedMemory],
    *,
    max_context_tokens: int | None = None,
) -> list[ChatMessage]:
    """组装最终 messages：system → 历史记忆（嵌入 system content）→ user。

    上下文预算 = LLM_CONTEXT_WINDOW * 0.9 - LLM_MAX_TOKENS - SYSTEM_PROMPT_tokens
    超预算时按 final_score 降序裁剪：低分记忆优先丢弃，
    若该记忆有 summary 则降级为只保留摘要。

    若显式传入 max_context_tokens，则覆盖自动预算（测试兼容）。
    """
    budget = max_context_tokens if max_context_tokens is not None else _context_budget()
    # 减去 user_message 本身的 token
    budget -= estimate_tokens(user_message)
    budget = max(0, budget)

    kept: list[RetrievedMemory] = []
    used = 0
    for mem in retrieved:
        chunk = _format_single(mem, prefer_summary=False)
        cost = estimate_tokens(chunk)
        if used + cost <= budget:
            kept.append(mem)
            used += cost
            continue
        if mem.summary:
            chunk = _format_single(mem, prefer_summary=True)
            cost = estimate_tokens(chunk)
            if used + cost <= budget:
                kept.append(_with_summary_only(mem))
                used += cost

    dropped = len(retrieved) - len(kept)
    if dropped > 0:
        logger.debug("context trim: kept=%d dropped=%d budget=%d used=%d", len(kept), dropped, budget, used)

    system_text = SYSTEM_PROMPT
    docs_text = format_docs(kept)
    if docs_text:
        system_text = f"{SYSTEM_PROMPT}\n{docs_text}"

    return [
        ChatMessage(role="system", content=system_text),
        ChatMessage(role="user", content=user_message),
    ]


def _format_single(mem: RetrievedMemory, *, prefer_summary: bool) -> str:
    if prefer_summary and mem.summary:
        return f"摘要: {mem.summary}"
    return f"Q: {mem.user_query}\nA: {mem.ai_response}"


def _with_summary_only(mem: RetrievedMemory) -> RetrievedMemory:
    """返回一个只保留 summary 的副本，让 format_docs 走摘要分支。"""
    return mem.model_copy(update={"user_query": "", "ai_response": ""})
