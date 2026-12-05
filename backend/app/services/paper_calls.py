"""Public paper call feeds used by the paper-submission workspace.

The service keeps source-specific parsing on the server so the browser only
receives a small, normalized list of calls for papers.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import unescape
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import httpx

from .paper_call_audiences import CEPR_AUDIENCES, ccf_audience_2027

CCFDDL_URL = "https://ccfddl.com/conference/allconf.json"
SHANGHAI = ZoneInfo("Asia/Shanghai")
PBCSF_CALLS = (
    ("中国金融学术年会", "CFRC", "https://cfrc.pbcsf.tsinghua.edu.cn/cfrc2027zh/lwtj/zwtz.htm"),
    ("金融未来学者论坛", "FSFF", "https://cfrc.pbcsf.tsinghua.edu.cn/cfrc2027zh/jrwlxzlt/FSFF_zwtz.htm"),
)
PHBS_NOTICES = "https://www.phbs.pku.edu.cn/zsjx/zsxx/yjs.htm"
PHBS_FORUM_HISTORY = (
    "https://www.phbs.pku.edu.cn/info/1801/154721.htm",
    "https://www.phbs.pku.edu.cn/info/1801/178531.htm",
)
CEPR_FEEDS = ("https://cepr.org/rss/events", "https://cepr.org/rss/recently-added-events")
NYSEA_UNDERGRAD = "https://www.nyseconomicsassociation.org/annual-conference/undergraduate-contest/"
NAACL_STUDENT_CFP = "https://naacl27-srw.github.io/"
CACHE_TTL_SECONDS = 900
_cache: tuple[float, dict[str, Any]] | None = None
_cache_lock = asyncio.Lock()


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", value)
    if not match:
        return None
    try:
        return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)), tzinfo=timezone.utc)
    except ValueError:
        return None


def _slug(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _in_year(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:  # February 29 in a non-leap year.
        return day.replace(year=year, day=28)


def _submission_instant(value: str, zone: str) -> datetime | None:
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    if timestamp.tzinfo:
        return timestamp
    if "T" not in value and " " not in value:
        return None
    if zone in {"AoE", "PT"}:
        tz = timezone(timedelta(hours=-12)) if zone == "AoE" else ZoneInfo("America/Los_Angeles")
    else:
        match = re.fullmatch(r"UTC([+-])(\d{1,2})(?::([0-5]\d))?", zone)
        if not match:
            return timestamp.replace(tzinfo=timezone.utc) if zone == "UTC" else None
        offset = timedelta(hours=int(match[2]), minutes=int(match[3] or 0))
        if offset >= timedelta(days=1):
            return None
        tz = timezone(offset if match[1] == "+" else -offset)
    if timestamp.replace(tzinfo=tz, fold=0).utcoffset() != timestamp.replace(tzinfo=tz, fold=1).utcoffset():
        return None
    return timestamp.replace(tzinfo=tz)


def _ccf_calls(conferences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for conference in conferences:
        if not isinstance(conference, dict) or conference.get("sub") != "AI":
            continue
        ranking = conference.get("rank") if isinstance(conference.get("rank"), dict) else {}
        editions = conference.get("confs", [])
        history: dict[int, date] = {}
        latest_year = 0
        for edition in editions:
            if not isinstance(edition, dict):
                continue
            year = edition.get("year")
            if isinstance(year, int):
                latest_year = max(latest_year, year)
            timelines = edition.get("timeline") if isinstance(edition.get("timeline"), list) else []
            for timeline in timelines:
                if not isinstance(timeline, dict):
                    continue
                deadline_key = next((key for key in ("deadline", "abstract_deadline") if timeline.get(key)), None)
                deadline_text = timeline.get(deadline_key) if deadline_key else None
                deadline = _parse_date(deadline_text)
                if not deadline:
                    continue
                instant = _submission_instant(deadline_text, str(edition.get("timezone") or ""))
                if isinstance(year, int):
                    history[year] = min(history.get(year, deadline.date()), deadline.date())
                comment = str(timeline.get("comment") or "投稿截止")
                title = f"{conference.get('title', '未命名会议')} {edition.get('year', '')} · {comment}"
                acronym = str(conference.get("title") or "AI")
                audience = ccf_audience_2027(acronym, comment) if year == 2027 else None
                calls.append({
                    "id": _slug("ccfddl", str(edition.get("id") or conference.get("title")), str(deadline_text), comment),
                    "title": title,
                    "acronym": str(conference.get("title") or "AI")[:12],
                    "area": "人工智能",
                    "source": "CCFDDL",
                    "sourceUrl": "https://ccfddl.com/",
                    "officialUrl": edition.get("link"),
                    "deadline": instant.astimezone(SHANGHAI).date().isoformat() if instant else deadline.date().isoformat(),
                    "deadlineAt": instant.isoformat() if instant else None,
                    "conferenceDate": str(edition.get("date") or "待公布"),
                    "location": str(edition.get("place") or "待公布"),
                    "rank": f"CCF {ranking.get('ccf')}" if ranking.get("ccf") else "未标注 CCF",
                    "tags": ["CCF", "AI", comment],
                    "verification": "来源于 CCFDDL 公共数据",
                    "audience": audience[1] if audience else "本届投稿资格待核实",
                    "audienceUrl": audience[0] if audience else None,
                })
        years = sorted(history)
        if len(years) < 2:
            continue
        prior, last = years[-2:]
        interval = last - prior
        if interval not in {1, 2}:
            continue
        expected_last = _in_year(history[prior], history[prior].year + interval)
        if abs((history[last] - expected_last).days) > 60:
            continue
        target = last + interval
        if target < latest_year:
            continue
        estimate = _in_year(history[last], history[last].year + interval)
        name = str(conference.get("title") or "未命名会议")
        calls.append({
            "id": _slug("ccfddl-estimate", str(conference.get("conference_key") or name), str(target)),
            "title": f"{name} {target}",
            "acronym": name,
            "area": "人工智能",
            "source": "CCFDDL",
            "sourceUrl": CCFDDL_URL,
            "officialUrl": None,
            "deadline": None,
            "estimatedDeadline": estimate.isoformat(),
            "estimateBasis": [history[prior].isoformat(), history[last].isoformat()],
            "conferenceDate": "待公布",
            "location": "待公布",
            "rank": f"CCF {ranking['ccf']}" if ranking.get("ccf") else "未标注 CCF",
            "tags": ["AI"],
            "status": "尚未公布",
        })
    return calls


def _strip_html(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _pbcsf_call(html: str, name: str, acronym: str, url: str) -> dict[str, Any]:
    content = re.sub(r"\s+", "", _strip_html(html))
    chinese_date = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
    deadline = re.search(rf"于{chinese_date}前[^。]{{0,150}}提交[^。]{{0,60}}论文", content)
    event_date = re.search(rf"{name}(?:计划)?将?于({chinese_date}(?:(?:至|[-–])\d{{1,2}}月\d{{1,2}}日)?)在", content)
    edition = re.search(rf"(20\d{{2}}){name}", content)
    if not deadline or not event_date or not edition:
        raise ValueError("PBCSF call date fields missing")
    deadline_day = date(*(int(part) for part in deadline.groups())).isoformat()
    location = "北京 · 清华大学五道口金融学院" if "在清华大学五道口金融学院举行" in content else "北京" if "在北京举行" in content else "详见官网"
    return {
        "id": _slug("pbcsf", acronym, edition[1]),
        "title": f"{edition[1]}{name}",
        "acronym": acronym,
        "area": "经管",
        "source": "清华大学五道口金融学院",
        "sourceUrl": url,
        "officialUrl": url,
        "deadline": deadline_day,
        "conferenceDate": event_date[1],
        "location": location,
        "rank": "高校学术会议",
        "tags": ["金融", "学术论坛"],
        "audience": "在读博士生、博士后或助理教授（主要作者及汇报人）" if acronym == "FSFF" else "公开征稿 · 公告未注明学历要求",
    }


def _management_call(
    *, source: str, url: str, title: str, deadline: date,
    conference_date: str, location: str, tags: list[str], acronym: str = "",
) -> dict[str, Any]:
    return {
        "id": _slug(source, url, title),
        "title": title,
        "acronym": acronym,
        "area": "经管",
        "source": source,
        "sourceUrl": url,
        "officialUrl": url,
        "deadline": deadline.isoformat(),
        "conferenceDate": conference_date,
        "location": location,
        "rank": "经管会议",
        "tags": tags,
    }


@dataclass(frozen=True)
class UniversityCall:
    source: str
    url: str
    title: str
    acronym: str
    tags: tuple[str, ...]
    deadline_pattern: str
    venue_pattern: str
    audience: str
    deadline_format: str = "%B %d, %Y"
    undergraduate_evidence: str | None = None
    status: str | None = None

    def parse(self, html: str) -> dict[str, Any]:
        content = _strip_html(html)
        deadline = re.search(self.deadline_pattern, content, re.I)
        venue = re.search(self.venue_pattern, content, re.I)
        if not deadline or not venue:
            raise ValueError("University call date or location missing")
        item = _management_call(
            source=self.source, url=self.url, title=self.title, acronym=self.acronym,
            deadline=datetime.strptime(deadline[1], self.deadline_format).date(),
            conference_date=venue["date"], location=venue["location"], tags=list(self.tags),
        )
        item["audience"] = self.audience
        if self.undergraduate_evidence:
            if not re.search(self.undergraduate_evidence, content, re.I):
                raise ValueError("Undergraduate eligibility wording missing")
            item["undergraduate"] = "confirmed"
        if self.status:
            item["status"] = self.status
        return item


async def _phbs_forum(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    index, *archives = await asyncio.gather(
        client.get(PHBS_NOTICES), *(client.get(url) for url in PHBS_FORUM_HISTORY),
    )
    index.raise_for_status()
    current_year = datetime.now(SHANGHAI).year
    for href, body in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', index.text, re.S):
        label = _strip_html(body)
        if not re.search(rf"(?:{current_year}|{current_year + 1})年全国优秀大学生经济金融论坛.{0,4}的通知", label):
            continue
        url = urljoin(PHBS_NOTICES, href)
        if url not in PHBS_FORUM_HISTORY and url.startswith("https://www.phbs.pku.edu.cn/info/"):
            response = await client.get(url)
            response.raise_for_status()
            return [_phbs_forum_call(response.text, url)]

    history = []
    for response, url in zip(archives, PHBS_FORUM_HISTORY):
        response.raise_for_status()
        history.append(_phbs_forum_call(response.text, url))
    previous, latest = sorted(history, key=lambda item: item["deadline"])
    last_day = date.fromisoformat(latest["deadline"])
    return [{
        **latest,
        "id": _slug("phbs-forum-estimate", str(last_day.year + 1)),
        "deadline": None,
        "estimatedDeadline": _in_year(last_day, last_day.year + 1).isoformat(),
        "estimateBasis": [previous["deadline"], latest["deadline"]],
        "audience": "往届面向全国高校符合毕业年份要求的本科生",
        "audienceUrl": latest["sourceUrl"],
        "undergraduate": "historical",
        "officialUrl": None,
        "conferenceDate": "待公布",
        "status": "尚未公布",
    }]


def _phbs_forum_call(html: str, url: str) -> dict[str, Any]:
    text = re.sub(r"\s+", "", _strip_html(html))
    date_pattern = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
    dates = re.search(rf"申请截止时间为{date_pattern}|开通时间为{date_pattern}[^。]{{0,30}}?-{date_pattern}", text)
    audience = re.search(r"全国高校20\d{2}年应届本科毕业生", text)
    if not dates or not audience:
        raise ValueError("PHBS forum deadline or audience missing")
    parts = dates.groups()[:3] if dates[1] else dates.groups()[-3:]
    item = _management_call(
        source="北京大学汇丰商学院", url=url, title="全国优秀大学生经济金融论坛",
        deadline=date(*(int(part) for part in parts)), conference_date="详见官网",
        location="深圳 · 北京大学汇丰商学院", tags=["经济", "金融", "本科生论坛"],
    )
    return {**item, "audience": audience[0], "undergraduate": "confirmed"}


UNIVERSITY_CALLS = (
    UniversityCall(
        source="上海交通大学上海高级金融学院",
        url="https://en.saif.sjtu.edu.cn/events/saif_conference.html",
        title="上海高级金融学院研究年会",
        acronym="SAIF",
        tags=("金融", "金融经济学"),
        audience="面向研究者 · 公告未注明学历要求",
        deadline_pattern=r"submission deadline is\s+([A-Za-z]+ \d{1,2}, 20\d{2})",
        venue_pattern=r"research conference on (?P<date>[A-Za-z]+ \d{1,2}[-–]\d{1,2}, 20\d{2}), in (?P<location>[^.]+)\.",
    ),
    UniversityCall(
        source="浙江大学（欧洲会计学会刊载）",
        url="https://eaa-online.org/arc/events/2027-regional-international-accounting-research-forum-on-china/",
        title="中国国际会计研究区域论坛",
        acronym="RIARF-China",
        tags=("会计", "审计", "公司治理"),
        audience="目标群体为会计研究人员、博士生及青年研究人员；未写明仅限这些群体",
        deadline_pattern=r"Submission deadline:\s*([A-Za-z]+ \d{1,2}, 20\d{2})",
        venue_pattern=r"\(RIARF-China\)\s+(?P<location>Zhejiang University\s*•\s*Hangzhou, China)\s+(?P<date>[A-Za-z]+ \d{1,2}[–-]\d{1,2}, 20\d{2})",
    ),
    UniversityCall(
        source="广东财经大学金融学院",
        url="https://finance.gdufe.edu.cn/2026/1104/c4344a245069/page.htm",
        title="人工智能与金融科技国际学术会议",
        acronym="IC-AIF",
        tags=("金融科技", "数字经济"),
        audience="公开征稿 · 公告未注明学历要求",
        deadline_pattern=r"截稿日期\s*[：:]\s*(20\d{2}年\d{1,2}月\d{1,2}日)",
        venue_pattern=r"会议时间\s*[：:]\s*(?P<date>.*?)\s*会议地点\s*[：:]\s*(?P<location>.*?)\s*递交检索",
        deadline_format="%Y年%m月%d日",
    ),
    UniversityCall(
        source="中国地质大学（武汉）经济管理学院",
        url="https://whiceb.cug.edu.cn/cn/",
        title="武汉电子商务国际会议",
        acronym="WHICEB",
        tags=("电子商务", "信息系统"),
        audience="公开征稿 · 公告未注明学历要求",
        deadline_pattern=r"会议投稿系统已经开放，欢迎投稿，截止时间是\s*(20\d{2}年\d{1,2}月\d{1,2}日)",
        venue_pattern=r"武汉电子商务国际会议将于(?P<date>20\d{2}年\d{1,2}月\d{1,2}日至\d{1,2}日)在(?P<location>[^，。]+)举行",
        deadline_format="%Y年%m月%d日",
    ),
    UniversityCall(
        source="维也纳经济大学",
        url="https://www.wu.ac.at/en/center-for-students-of-economics/forum-for-future-economists-2027",
        title="未来经济学家论坛",
        acronym="FFE",
        tags=("经济学", "本科生论坛"),
        audience="本科生、硕士生",
        undergraduate_evidence=r"aimed at bachelor[’']s and master[’']s students",
        deadline_pattern=r"(\d{1,2} [A-Za-z]+ 20\d{2})\s*:\s*Deadline for submitting proposals",
        venue_pattern=r"On (?P<date>\d{1,2} [A-Za-z]+ 20\d{2}), the third Forum for Future Economists \(FFE\) Conference will take place at (?P<location>Vienna University of Economics and Business)",
        deadline_format="%d %B %Y",
        status="研究提案截止",
    ),
    UniversityCall(
        source="Western Economic Association International",
        url="https://www.weai.org/undergrad-student-program",
        title="西部经济学协会本科生研究专场",
        acronym="WEAI",
        tags=("经济学", "本科生论坛"),
        audience="限 WEAI 机构会员高校的本科生及毕业六个月内的作者",
        undergraduate_evidence=r"offered exclusively\s*to WEAI\s+Institutional Member universities",
        deadline_pattern=r"deadline for submission of research proposals is\s*([A-Za-z]+ \d{1,2}, 20\d{2})",
        venue_pattern=r"102nd Annual Conference,\s*(?P<date>June \d{1,2}\s*[-–]\s*July \d{1,2}, 20\d{2}), in (?P<location>Honolulu, Hawaii)",
        status="研究提案截止",
    ),
)


def _nysea_undergrad_call(html: str) -> dict[str, Any]:
    content = _strip_html(html)
    deadline = re.search(r"To enter the contest, please submit the following by\s+([A-Za-z]+ \d{1,2}, 20\d{2})", content, re.I)
    opening = re.search(r"submission portal will open on\s+([A-Za-z]+ \d{1,2}, 20\d{2})", content, re.I)
    if not deadline or not opening or "all authors must be undergraduate students" not in content.lower():
        raise ValueError("NYSEA undergraduate call fields missing")
    date_format = "%B %d, %Y"
    opens = datetime.strptime(opening[1], date_format).date()
    item = _management_call(
        source="New York State Economic Association", url=NYSEA_UNDERGRAD,
        title="纽约州经济学会本科生论文征集", acronym="NYSEA",
        deadline=datetime.strptime(deadline[1], date_format).date(),
        conference_date="详见官网", location="详见官网", tags=["经济学", "本科生论文"],
    )
    item.update(
        audience="上一学年为本科生，论文须在本科期间完成，所有作者须符合资格",
        undergraduate="confirmed",
        status=f"{opens.isoformat()} 开放投稿" if datetime.now(SHANGHAI).date() < opens else "论文截止",
    )
    return item


def _naacl_student_call(html: str) -> dict[str, Any]:
    content = _strip_html(html)
    deadline = re.search(
        r"SRW paper and student-status proof submission deadline \(OpenReview\)\s*([A-Za-z]+ \d{1,2}, 2027)",
        content,
    )
    if not deadline or not all(phrase in content for phrase in (
        "including high school, undergraduate, MSc/MA, and PhD students",
        "The first author must be a current student or must have completed the work while a student",
    )):
        raise ValueError("NAACL SRW deadline or eligibility missing")
    deadline_day = datetime.strptime(deadline[1], "%B %d, %Y").date()
    instant = _submission_instant(f"{deadline_day}T23:59:00", "AoE")
    return {
        "id": _slug("naacl-srw", "2027", "research-paper"),
        "title": "NAACL 2027 学生研究研讨会 · 研究论文",
        "acronym": "NAACL SRW",
        "area": "人工智能",
        "source": "NAACL 学生研究研讨会",
        "sourceUrl": NAACL_STUDENT_CFP,
        "officialUrl": f"{NAACL_STUDENT_CFP}#cfp",
        "audienceUrl": f"{NAACL_STUDENT_CFP}#cfp",
        "deadline": instant.astimezone(SHANGHAI).date().isoformat() if instant else deadline_day.isoformat(),
        "deadlineAt": instant.isoformat() if instant else None,
        "conferenceDate": "研讨会日期待公布",
        "location": "美国 · 旧金山",
        "rank": "会议研讨会",
        "tags": ["自然语言处理", "学生研究"],
        "audience": "高中生、本科生、硕士生、博士生；第一作者须在读或在就读期间完成研究",
        "undergraduate": "confirmed",
    }


async def _cepr_calls(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    ns = {"cepr": "https://cepr.org/rss/ns/1.0"}
    items = {}
    responses = await asyncio.gather(*(client.get(url) for url in CEPR_FEEDS), return_exceptions=True)
    loaded = False
    for response in responses:
        if isinstance(response, Exception) or not response.is_success:
            continue
        try:
            feed = ET.fromstring(response.content)
        except ET.ParseError:
            continue
        loaded = True
        for event in feed.findall("./channel/item"):
            title = event.findtext("title", "").strip()
            url = event.findtext("link", "").strip()
            value = event.findtext("cepr:event_cfp_deadline", "", ns).strip()
            day = _parse_date(value)
            if not title or not url.startswith("https://cepr.org/events/") or not day:
                continue
            instant = _submission_instant(value, "")
            dates = [
                parsed.date().isoformat() for field in ("event_start", "event_end")
                if (parsed := _parse_date(event.findtext(f"cepr:{field}", "", ns)))
            ]
            places = [
                part for field in ("city", "country")
                if (part := event.findtext(f"cepr:{field}", "", ns).strip())
            ]
            topics = event.findtext("cepr:programme_areas", "", ns)
            item = _management_call(
                source="CEPR", url=url, title=title,
                deadline=instant.astimezone(SHANGHAI).date() if instant else day.date(),
                conference_date=" — ".join(dict.fromkeys(dates)) or "详见官网",
                location=", ".join(dict.fromkeys(places)) or "详见官网",
                tags=[tag.strip() for tag in topics.split(",") if tag.strip()] or ["经济"],
            )
            item["deadlineAt"] = instant.isoformat() if instant else None
            event_slug = url.rstrip("/").rsplit("/", 1)[-1]
            audience = CEPR_AUDIENCES.get((event_slug, item["deadline"]))
            item["audience"] = audience or "本届投稿资格待核实"
            if audience:
                item["audienceUrl"] = url
            items.setdefault(url.rstrip("/"), item)
    if not loaded:
        raise ValueError("No usable CEPR feed")
    return list(items.values())


async def _additional_calls(client: httpx.AsyncClient) -> tuple[list[dict[str, Any]], list[str]]:
    async def fetch_call(url, parser):
        response = await client.get(url)
        response.raise_for_status()
        return [parser(response.text)]

    sources = {
        "北京大学汇丰商学院": _phbs_forum(client),
        "CEPR": _cepr_calls(client),
        "NAACL 学生研究研讨会": fetch_call(NAACL_STUDENT_CFP, _naacl_student_call),
        "New York State Economic Association": fetch_call(NYSEA_UNDERGRAD, _nysea_undergrad_call),
        **{call.source: fetch_call(call.url, call.parse) for call in UNIVERSITY_CALLS},
    }
    results = await asyncio.gather(*sources.values(), return_exceptions=True)
    items, errors = [], []
    for source, result in zip(sources, results):
        if isinstance(result, Exception):
            errors.append(f"{source}征稿来源暂时不可用")
        else:
            items.extend(result)
    return items, errors


def _upcoming_calls(items: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    today = now.astimezone(SHANGHAI).date()
    horizon = _in_year(today, today.year + 1)
    upcoming = []
    for item in items:
        day = item["deadline"] or item.get("estimatedDeadline")
        if not day or not today.isoformat() <= day <= horizon.isoformat():
            continue
        instant = item.get("deadlineAt")
        if instant and datetime.fromisoformat(instant) <= now:
            continue
        upcoming.append(item)
    return sorted(upcoming, key=lambda item: (item["deadline"] is None, item["deadline"] or item["estimatedDeadline"]))


async def list_paper_calls(force_refresh: bool = False) -> dict[str, Any]:
    global _cache
    async with _cache_lock:
        if _cache and not force_refresh and time.time() - _cache[0] < CACHE_TTL_SECONDS:
            return {**_cache[1], "items": _upcoming_calls(_cache[1]["items"], datetime.now(timezone.utc))}
        async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Roadwise/1.0"}) as client:
            urls = [CCFDDL_URL, *(url for _, _, url in PBCSF_CALLS)]
            responses, additional = await asyncio.gather(
                asyncio.gather(*(client.get(url) for url in urls), return_exceptions=True),
                _additional_calls(client),
            )
            ccf_response, *responses = responses
        now = datetime.now(timezone.utc)
        items, source_errors = additional
        if isinstance(ccf_response, Exception):
            source_errors.append("CCFDDL 暂时不可用")
        elif ccf_response.is_success:
            try:
                items.extend(_ccf_calls(ccf_response.json()))
            except (TypeError, ValueError):
                source_errors.append("CCFDDL 数据格式异常")
        else:
            source_errors.append(f"CCFDDL 返回 {ccf_response.status_code}")
        for (name, acronym, url), response in zip(PBCSF_CALLS, responses):
            try:
                if isinstance(response, Exception):
                    raise response
                response.raise_for_status()
                items.append(_pbcsf_call(response.text, name, acronym, url))
            except (httpx.HTTPError, ValueError):
                source_errors.append(f"清华五道口 · {name}暂时不可用")
        for item in items:
            if item.get("audience") and item.get("officialUrl") and item["source"] != "CCFDDL":
                if item["audience"] != "本届投稿资格待核实":
                    item.setdefault("audienceUrl", item["officialUrl"])
        result = {"items": items, "areas": ["全部方向", "人工智能", "经管"], "sources": sorted({item["source"].split(" · ")[0] for item in items}), "sourceErrors": list(dict.fromkeys(source_errors)), "fetchedAt": datetime.now(timezone.utc).isoformat()}
        _cache = (time.time(), result)
        return {**result, "items": _upcoming_calls(items, now)}
