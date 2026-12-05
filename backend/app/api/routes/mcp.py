from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.mcp_client import client

router = APIRouter(prefix="/mcp", tags=["mcp"])


class ToolCallRequest(BaseModel):
    name: str
    arguments: dict = {}


@router.get("/tools")
async def list_tools() -> dict:
    try:
        tools = await client.list_tools()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"MCP server error: {exc}") from exc
    return {"code": 0, "message": "ok", "data": {"tools": tools}}


@router.post("/call")
async def call_tool(req: ToolCallRequest) -> dict:
    try:
        data = await client.call_tool(req.name, req.arguments)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"MCP call failed: {exc}") from exc
    return {"code": 0, "message": "ok", "data": data}
