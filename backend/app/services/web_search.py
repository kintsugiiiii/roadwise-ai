"""无需额外密钥的公开信息检索与 Roadwise 数据查询。"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import httpx

from .opportunities import list_competitions, list_opportunities, list_technology_frontier


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def _published_at(value: str) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return value


async def search_web(query: str, limit: int = 8) -> dict[str, Any]:
    """通过 Bing News RSS 搜索公开网页新闻；不需要 API key。"""
    query = _clean_text(query)
    if not query:
        return {"query": "", "items": [], "sources": [], "error": "搜索词不能为空"}
    limit = max(1, min(int(limit or 8), 10))
    url = f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss"
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "RoadwiseLab/1.0"}) as client:
            response = await client.get(url)
            response.raise_for_status()
        root = ET.fromstring(response.text)
    except (httpx.HTTPError, ET.ParseError) as exc:
        return {"query": query, "items": [], "sources": [], "error": f"公开搜索暂时不可用：{exc}"}

    items: list[dict[str, Any]] = []
    for node in root.findall("./channel/item")[:limit]:
        title = _clean_text(node.findtext("title", ""))
        link = _clean_text(node.findtext("link", ""))
        if not title or not link:
            continue
        items.append({
            "title": title,
            "url": link,
            "summary": _clean_text(node.findtext("description", ""))[:500],
            "publishedAt": _published_at(node.findtext("pubDate", "")),
            "source": _clean_text(node.findtext("source", "")) or "Bing News",
        })
    return {"query": query, "items": items, "sources": [{"title": item["title"], "url": item["url"]} for item in items]}


async def roadwise_data(dataset: str, limit: int = 12) -> dict[str, Any]:
    """读取当前产品已有的技术、资本和赛事数据，供 Agent 做分析。"""
    dataset = (dataset or "").lower().strip()
    limit = max(1, min(int(limit or 12), 20))
    try:
        if dataset in {"technology", "tech", "技术", "技术前沿"}:
            payload = await list_technology_frontier(force_refresh=False)
        elif dataset in {"investment", "capital", "融资", "资本", "资本风向"}:
            payload = await list_opportunities("investment", force_refresh=False)
        elif dataset in {"competition", "competitions", "赛事"}:
            payload = list_competitions("all")
        else:
            return {"dataset": dataset, "error": "dataset 只能是 technology、investment 或 competition"}
    except Exception as exc:
        return {"dataset": dataset, "error": f"Roadwise 数据暂时不可用：{exc}"}

    if isinstance(payload, dict):
        trimmed = dict(payload)
        for key in ("items", "articles", "events", "opportunities", "results"):
            if isinstance(trimmed.get(key), list):
                trimmed[key] = trimmed[key][:limit]
        return {"dataset": dataset, "data": trimmed}
    if isinstance(payload, list):
        return {"dataset": dataset, "data": payload[:limit]}
    return {"dataset": dataset, "data": payload}
