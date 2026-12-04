"""LLM-based structured paper insight extraction."""

import json
import re
import uuid

from app.services.llm_client import get_llm_client

_PROMPT = """你是科研论文信息抽取助手。请从下面的论文文本中抽取结构化信息，**只输出 JSON**，不要任何解释或 Markdown。

字段：
- model_name: 论文提出的模型/方法简称（如 Informer、PatchTST、GraFITi）；没有则空字符串
- model_full_name: 模型全称；没有则空字符串
- research_problem: 研究问题（1-3 句）
- core_method: 核心方法（2-4 句）
- innovations: 创新点（字符串数组，2-5 条）
- model_architecture: 模型架构要点（2-4 句）
- datasets: 使用的数据集（字符串数组）
- metrics: 评价指标（字符串数组，如 MAE、RMSE、MAPE、R2）
- experimental_setup: 实验设置要点（1-3 句）
- venue: 发表会议/期刊（能从文本判断则填，否则空字符串）

论文文本：
"""


def _parse_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


async def extract_insights(text: str) -> dict:
    llm = get_llm_client()
    if not llm.configured:
        raise RuntimeError("LLM not configured")
    messages = [{"role": "user", "content": _PROMPT + (text or "")[:12000]}]
    raw = await llm.complete(messages, str(uuid.uuid4()), max_tokens=2000)
    data = _parse_json(raw)
    if not isinstance(data, dict):
        raise ValueError("insights JSON is not an object")
    return data
