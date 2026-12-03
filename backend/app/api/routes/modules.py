from fastapi import APIRouter

router = APIRouter(tags=["system"])

MODULES = [
    {"key": "knowledge", "name": "RAG 时序领域知识库", "desc": "论文、代码、技术文档的知识获取"},
    {"key": "data", "name": "MCP 数据分析", "desc": "数据接入、质量分析、预处理"},
    {"key": "literature", "name": "文献与开题辅助", "desc": "文献综述、研究现状、报告撰写"},
    {"key": "repro", "name": "环境感知与交互式代码复现", "desc": "环境适配、执行文档、错误诊断、实验复现"},
    {"key": "reporter", "name": "Reporter 实验分析与报告生成", "desc": "指标分析、误差诊断、不确定性评估"},
    {"key": "memory", "name": "科研经验学习与沉淀", "desc": "成功策略提取、历史经验复用、持续优化"},
]


@router.get("/modules")
def list_modules() -> dict:
    return {"code": 0, "message": "ok", "data": {"items": MODULES}}
