SYSTEM_PROMPT = (
    "你是时间序列预测领域的科研助手。请仅依据下方检索到的资料回答问题。\n"
    "要求：\n"
    "1. 每个关键结论后用 [编号] 标注来源。\n"
    "2. 如果资料不足以回答，明确说明“知识库中未找到相关内容”，不要编造文献或实验结果。\n"
    "3. 用中文回答，条理清晰、简洁。"
)


def build_context(sources: list[dict]) -> str:
    lines: list[str] = []
    for i, src in enumerate(sources, 1):
        title = src.get("title", "")
        section = src.get("section", "")
        page = src.get("page", 0)
        lines.append(f"[{i}] {title} · {section} (p.{page})\n{src.get('text', '')}")
    return "\n\n".join(lines)


def build_messages(query: str, sources: list[dict]) -> list[dict]:
    content = f"{SYSTEM_PROMPT}\n\n检索到的资料：\n{build_context(sources)}\n\n问题：{query}"
    return [{"role": "user", "content": content}]
