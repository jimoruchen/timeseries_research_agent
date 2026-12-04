import re
import urllib.parse

import httpx
from fastapi import APIRouter

router = APIRouter(prefix="/journals", tags=["journals"])

_CACHE: dict[str, dict] = {}
_SEARCH = "https://www.letpub.com.cn/index.php?page=journalapp&view=search&searchname={q}"


def _letpub_url(name: str) -> str:
    return _SEARCH.format(q=urllib.parse.quote(name))


def _extract_impact(html: str) -> str | None:
    # Require a decimal value in a plausible range to avoid matching years etc.
    for pattern in (
        r"影响因子[^0-9]{0,40}(\d{1,2}\.\d{1,3})",
        r"Impact\s*Factor[^0-9]{0,40}(\d{1,2}\.\d{1,3})",
    ):
        match = re.search(pattern, html, re.IGNORECASE)
        if match:
            try:
                value = float(match.group(1))
            except ValueError:
                continue
            if 0 < value < 100:
                return match.group(1)
    return None


@router.get("/impact")
async def journal_impact(name: str) -> dict:
    key = name.strip()
    if not key:
        return {"code": 0, "message": "ok", "data": {"name": "", "impact_factor": None, "letpub_url": ""}}
    if key in _CACHE:
        return {"code": 0, "message": "ok", "data": _CACHE[key]}

    url = _letpub_url(key)
    impact = None
    try:
        async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
            resp = await client.get(url)
        if resp.status_code == 200:
            impact = _extract_impact(resp.text)
    except httpx.HTTPError:
        impact = None

    data = {"name": key, "impact_factor": impact, "letpub_url": url}
    _CACHE[key] = data
    return {"code": 0, "message": "ok", "data": data}
