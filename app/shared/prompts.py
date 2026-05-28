"""Prompt 模板与 token 估算。

任务 2.3.2：
- SYSTEM_PROMPT：系统角色提示，固定模板（CLAUDE.md §7.4）
- format_docs：把检索到的记忆格式化为人类可读片段
- build_messages：组装 messages 列表（system + user），含动态上下文裁剪

token 估算本期采用纯字符长度法（中文 1 字符≈1 token，英文 4 字符≈1 token）。
4.1.4 任务再考虑接入真实 tokenizer。
"""
from __future__ import annotations

from app.modules.retrieval.schemas import RetrievedMemory
from app.shared.llm import ChatMessage


SYSTEM_PROMPT = (
    "你是一个有长期记忆能力的 AI 助手。\n"
    "在回答用户问题前，你会先查阅【相关历史记忆】，这些是用户在过往对话中提供的事实或偏好。\n"
    "回答规则：\n"
    "1. 优先利用相关历史记忆中的事实，确保回答与历史一致\n"
    "2. 若历史信息与当前问题相关性不强，正常回答即可，不要强行套用历史\n"
    "3. 若历史信息相互矛盾，以最新的为准\n"
    "4. 用简洁、自然的中文回答，不要复述记忆原文\n"
)


def estimate_tokens(text: str) -> int:
    """字符级 token 估算：CJK 字符按 1 计，其他按 0.25 计。

    粗略但稳定，避免引入 tiktoken / transformers 依赖。
    用于 build_messages 中动态裁剪上下文。
    """
    if not text:
        return 0
    cjk = 0
    other = 0
    for ch in text:
        if "一" <= ch <= "鿿":
            cjk += 1
        else:
            other += 1
    return cjk + (other + 3) // 4


def format_docs(memories: list[RetrievedMemory]) -> str:
    """把检索到的记忆格式化为多行文本。

    顺序约定：调用方已按 final_score 降序传入，本函数仅按下标编号。
    """
    if not memories:
        return ""
    lines: list[str] = ["【相关历史记忆】"]
    for i, m in enumerate(memories, start=1):
        lines.append(
            f"[#{i} 相关性={m.relevance_score:.2f} 重要性={m.importance_score:.2f}]"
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
    max_context_tokens: int = 6000,
) -> list[ChatMessage]:
    """组装最终 messages：system → 历史记忆（嵌入 system content）→ user。

    超 max_context_tokens 时按 final_score 降序裁剪：低分记忆优先丢弃，
    若该记忆有 summary 则降级为只保留摘要。
    """
    base_tokens = estimate_tokens(SYSTEM_PROMPT) + estimate_tokens(user_message)
    budget = max(0, max_context_tokens - base_tokens)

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
