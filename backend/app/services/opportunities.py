"""Live opportunity feeds for the Work area.

The browser never calls these sources directly. FastAPI fetches, normalizes,
deduplicates, and caches the public feeds before returning a small stable
payload to the frontend.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html import unescape
from typing import Any, Literal
from urllib.parse import parse_qs, quote, urlparse

import httpx

OpportunityCategory = Literal["events", "technology", "investment"]

FEED_CONFIGS: dict[str, list[dict[str, str]]] = {
    "events": [
        {
            "name": "Bing News · 赛事机会",
            "url": "https://www.bing.com/news/search?q=" + quote("比赛") + "&format=rss",
        },
    ],
    "technology": [
        {
            "name": "Bing News · 技术热点",
            "url": "https://www.bing.com/news/search?q=" + quote("人工智能 技术 开源") + "&format=rss",
        },
    ],
    "investment": [
        {"name": "Bing News · 人工智能融资", "industry": "人工智能", "url": "https://www.bing.com/news/search?q=" + quote("人工智能 融资 投资") + "&format=rss"},
        {"name": "Bing News · 机器人融资", "industry": "机器人", "url": "https://www.bing.com/news/search?q=" + quote("机器人 融资 投资") + "&format=rss"},
        {"name": "Bing News · 生物医疗融资", "industry": "生物医疗", "url": "https://www.bing.com/news/search?q=" + quote("生物医药 医疗 融资 投资") + "&format=rss"},
        {"name": "Bing News · 新能源融资", "industry": "新能源", "url": "https://www.bing.com/news/search?q=" + quote("新能源 储能 电池 融资 投资") + "&format=rss"},
        {"name": "Bing News · 新材料融资", "industry": "新材料", "url": "https://www.bing.com/news/search?q=" + quote("新材料 化工 融资 投资") + "&format=rss"},
        {"name": "Bing News · 数字经济融资", "industry": "数字经济", "url": "https://www.bing.com/news/search?q=" + quote("数字经济 软件 科技 融资 投资") + "&format=rss"},
        {"name": "Bing News · 已披露融资", "industry": "综合科技", "url": "https://www.bing.com/news/search?q=" + quote("科技企业 完成融资 获投 亿元 A轮") + "&format=rss"},
        {"name": "Bing News · 产业投资事件", "industry": "综合科技", "url": "https://www.bing.com/news/search?q=" + quote("企业 融资金额 融资轮次 战略投资") + "&format=rss"},
        {"name": "Google News · 人工智能融资", "industry": "人工智能", "url": "https://news.google.com/rss/search?q=" + quote("人工智能 融资 亿元") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 机器人融资", "industry": "机器人", "url": "https://news.google.com/rss/search?q=" + quote("机器人 融资 获投") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 生物医疗融资", "industry": "生物医疗", "url": "https://news.google.com/rss/search?q=" + quote("生物医药 融资 亿元") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 新能源融资", "industry": "新能源", "url": "https://news.google.com/rss/search?q=" + quote("新能源 储能 融资 亿元") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 新材料融资", "industry": "新材料", "url": "https://news.google.com/rss/search?q=" + quote("新材料 融资 亿元") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 数字经济融资", "industry": "数字经济", "url": "https://news.google.com/rss/search?q=" + quote("数字经济 科技企业 融资 亿元") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 新能源轮融资", "industry": "新能源", "url": "https://news.google.com/rss/search?q=" + quote("光伏 储能 电池 完成融资 轮融资") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 数字经济轮融资", "industry": "数字经济", "url": "https://news.google.com/rss/search?q=" + quote("软件 SaaS 云计算 完成融资 轮融资") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 新材料轮融资", "industry": "新材料", "url": "https://news.google.com/rss/search?q=" + quote("材料 化工 半导体材料 完成融资 轮融资") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 生物医疗轮融资", "industry": "生物医疗", "url": "https://news.google.com/rss/search?q=" + quote("创新药 医疗器械 生物医药 完成融资 轮融资") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
        {"name": "Google News · 机器人轮融资", "industry": "机器人", "url": "https://news.google.com/rss/search?q=" + quote("机器人 人形机器人 完成融资 轮融资") + "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"},
    ],
}

CACHE_TTL_SECONDS = 600
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_technology_source_cache: dict[str, list[dict[str, Any]]] = {}
_cache_lock = asyncio.Lock()

COMPETITION_CATALOG: list[dict[str, Any]] = [
    {
        "id": "lanqiao-2027",
        "name": "蓝桥杯全国大学生软件和信息技术大赛（第十八届）",
        "level": "全国性大学生赛事",
        "recognition": "计算机、软件、人工智能、电子等方向常见；是否计入综测/推免由学校细则决定",
        "registrationStart": "2026-10-08T10:00:00+08:00",
        "registrationDeadline": "2026-12-18T14:00:00+08:00",
        "registrationLabel": "软件、电子、人工智能、鸿蒙赛项",
        "competitionPeriod": "2027年4月至6月（省赛约4月，全国总决赛约6月）",
        "usualRegistrationPeriod": "每年10月至12月",
        "usualCompetitionPeriod": "每年4月至6月",
        "officialUrl": "https://dasai.lanqiao.cn/notices/3002/",
        "noticeUrl": "https://www.scuec.edu.cn/jky/info/1167/5995.htm",
        "sourceName": "学校教务/学院报名通知（引用组委会赛程）",
        "tags": ["编程", "人工智能", "软件", "电子"],
    },
    {
        "id": "mcm-icm-2027",
        "name": "美国大学生数学建模竞赛（MCM/ICM）",
        "level": "国际性大学生赛事",
        "recognition": "数学建模、数据分析、科研申请常见；是否计入综测/推免由学校细则决定",
        "registrationStart": "2026-09-07T00:00:00+08:00",
        "registrationDeadline": "2027-01-28T19:00:00+08:00",
        "registrationLabel": "国内辅助报名渠道截止时间，最终资格以 COMAP 队伍编号为准",
        "competitionPeriod": "2027年1月29日至2月2日",
        "usualRegistrationPeriod": "每年9月至1月",
        "usualCompetitionPeriod": "每年1月底至2月初",
        "officialUrl": "https://www.comap.com/undergraduate-contests/mcm/",
        "noticeUrl": "https://www.nmmcm.org.cn/News/202.html",
        "sourceName": "竞赛通知与官方 COMAP 入口",
        "tags": ["数学建模", "数据分析", "英文论文"],
    },
    {
        "id": "cumcm-2027",
        "name": "全国大学生数学建模竞赛（高教社杯）",
        "level": "全国性大学生赛事",
        "recognition": "中国高校常见数学建模赛事；是否计入综测/推免由学校细则决定",
        "registrationStart": None,
        "registrationDeadline": None,
        "registrationLabel": "2027 年正式报名通知尚未发布",
        "competitionPeriod": "每年9月（2026年为9月10日至13日）",
        "usualRegistrationPeriod": "每年6月至9月，校内报名时间因学校和赛区不同而不同",
        "usualCompetitionPeriod": "每年9月第二个周末附近",
        "officialUrl": "https://www.mcm.edu.cn/",
        "noticeUrl": "https://www.cmathc.org.cn/cumcm/tzgg/418.html",
        "sourceName": "全国大学生数学建模竞赛组委会",
        "tags": ["数学建模", "科研实践", "团队赛"],
    },
    {
        "id": "innovation-2027",
        "name": "中国国际大学生创新大赛",
        "level": "教育部等部门主办的全国性赛事",
        "recognition": "创新创业项目常见；是否计入综测/推免以及加分档次必须以本校细则为准",
        "registrationStart": None,
        "registrationDeadline": None,
        "registrationLabel": "2027 年正式通知尚未发布",
        "competitionPeriod": "通常每年7月至11月",
        "usualRegistrationPeriod": "通常每年7月至9月",
        "usualCompetitionPeriod": "通常每年8月至11月，校赛、省赛时间由学校和省级组织安排",
        "officialUrl": "https://cy.ncss.cn/",
        "noticeUrl": "https://www.moe.gov.cn/srcsite/A08/s5672/202607/t20260731_1445670.html",
        "sourceName": "教育部通知 / 全国大学生创业服务网",
        "tags": ["创新创业", "项目计划", "商业计划"],
    },
    {
        "id": "challenge-cup-2027",
        "name": "挑战杯全国大学生课外学术科技作品竞赛",
        "level": "全国性大学生赛事",
        "recognition": "学术科技和创新实践方向常见；是否计入综测/推免由学校细则决定",
        "registrationStart": None,
        "registrationDeadline": None,
        "registrationLabel": "校级选拔时间以学校通知为准",
        "competitionPeriod": "通常为两年一届，校级选拔多在春季启动",
        "usualRegistrationPeriod": "通常每年3月至5月关注校级通知",
        "usualCompetitionPeriod": "校赛、区赛、国赛分阶段进行，具体年份安排不同",
        "officialUrl": "https://www.tiaozhanbei.net/",
        "noticeUrl": "https://www.sanxiau.edu.cn/info/1002/8301.htm",
        "sourceName": "团中央赛事体系 / 高校校级通知",
        "tags": ["学术科技", "调查报告", "科技发明"],
    },
]

# 2024 全国普通高校大学生竞赛榜单中的其余项目。名单作为赛事目录，
# 具体年度报名时间必须等待对应主办方/高校正式通知后再进入 active 视图。
EXTRA_COMPETITION_NAMES = [
    "‘挑战杯’中国大学生创业计划竞赛",
    "ACM-ICPC国际大学生程序设计竞赛",
    "全国大学生电子设计竞赛",
    "中国大学生医学技术技能大赛",
    "全国大学生机械创新设计大赛",
    "全国大学生结构设计竞赛",
    "全国大学生广告艺术大赛",
    "全国大学生智能汽车竞赛",
    "全国大学生电子商务‘创新、创意及创业’挑战赛",
    "中国大学生工程实践与创新能力大赛",
    "全国大学生物理实验竞赛",
    "‘外研社·国才杯’‘理解当代中国’全国大学生外语能力竞赛",
    "两岸新锐设计竞赛·华灿奖",
    "全国大学生创新创业训练计划年会展示",
    "全国大学生化工设计竞赛",
    "全国大学生机器人竞赛（原全国大学生机器人大赛 RoboMaster / RoboCon）",
    "全国大学生市场调查与分析大赛",
    "全国大学生先进成图技术与产品信息建模创新大赛",
    "全国三维数字化创新设计大赛",
    "‘西门子杯’中国智能制造挑战赛",
    "中国大学生服务外包创新创业大赛",
    "中国大学生计算机设计大赛",
    "中国高校计算机大赛",
    "米兰设计周·中国高校设计学科师生优秀作品展",
    "全国大学生地质技能大赛",
    "全国大学生光电设计竞赛",
    "全国大学生集成电路创新创业大赛",
    "全国大学生金相技能大赛",
    "全国大学生信息安全竞赛",
    "未来设计师·全国高校数字艺术设计大赛",
    "全国周培源大学生力学竞赛",
    "中国大学生机械工程创新创意大赛",
    "中国机器人竞赛 RoboCup 机器人世界杯中国赛",
    "‘中国软件杯’大学生软件设计大赛",
    "中美青年创客大赛",
    "睿抗机器人开发者大赛（RAICOM）",
    "‘大唐杯’全国大学生新一代信息通信技术大赛",
    "华为ICT大赛",
    "全国大学生嵌入式芯片与系统设计竞赛",
    "全国大学生生命科学竞赛（CULSC）",
    "全国高校BIM毕业设计创新大赛",
    "全国高校商业精英挑战赛",
    "‘学创杯’全国大学生创业综合模拟大赛",
    "中国高校智能机器人创意大赛",
    "中国好创意暨全国数字艺术设计大赛",
    "中国机器人及人工智能大赛",
    "全国大学生节能减排社会实践与科技竞赛",
    "‘21世纪杯’全国英语演讲比赛",
    "iCAN大学生创新创业大赛",
    "‘工行杯’全国大学生金融科技创新大赛",
    "中华经典诵读大赛",
    "‘外教社杯’全国高校学生跨文化能力大赛",
    "百度之星·程序设计大赛",
    "全国大学生工业设计大赛",
    "全国大学生水利创新设计大赛",
    "全国大学生化工实验大赛",
    "全国大学生化学实验创新设计大赛",
    "全国大学生计算机系统能力大赛",
    "全国大学生花园设计建造竞赛",
    "全国大学生物联网设计竞赛",
    "全国大学生信息安全与对抗技术竞赛",
    "全国大学生测绘学科创新创业智能大赛",
    "全国大学生统计建模大赛",
    "全国大学生能源经济学术创意大赛",
    "全国大学生基础医学创新研究暨实验设计论坛（大赛）",
    "全国大学生数字媒体科技作品及创意竞赛",
    "全国本科院校税收风险管控案例大赛",
    "全国企业模拟竞赛大赛",
    "全国高等院校校数智化企业经营沙盘大赛",
    "全国数字建筑创新应用大赛",
    "全国校园人工智能算法精英大赛",
    "国际大学生智能农业装备创新大赛",
    "‘科云杯’全国大学生财会职业能力大赛",
    "全国职业院校技能大赛",
    "全国大学生机器人竞赛-RoboTac",
    "世界技能大赛",
    "世界技能大赛中国选拔赛",
    "一带一路金砖国家技能发展与技术创新大赛",
    "码蹄杯全国职业院校程序设计大赛",
]


def _catalog_defaults(name: str) -> tuple[str, str, list[str]]:
    # 目录中的部分赛事尚未逐项核验官方赛程，不使用统一模板猜测月份。
    # 已核验的赛事在 COMPETITION_CATALOG 中单独维护。
    if "华为ICT" in name:
        return "通常每年9月至12月（历年参考）", "通常每年3月至5月（历年参考）", ["信息技术", "工程实践"]
    if any(word in name for word in ("智能汽车", "机器人", "RoboCup", "RoboTac")):
        return "通常每年3月至6月（历年参考）", "通常每年5月至10月（历年参考）", ["机器人", "工程实践"]
    if any(word in name for word in ("信息安全", "安全与对抗")):
        return "通常每年3月至6月（历年参考）", "通常每年6月至9月（历年参考）", ["网络安全", "信息技术"]
    if "芯片" in name:
        return "通常每年3月至6月（历年参考）", "通常每年6月至8月（历年参考）", ["芯片", "电子信息"]
    if any(word in name for word in ("程序", "软件", "人工智能", "计算机", "算法")):
        return "通常每年9月至12月（历年参考）", "通常每年3月至6月（历年参考）", ["信息技术", "工程实践"]
    if any(word in name for word in ("设计", "广告", "数字艺术", "媒体", "创意", "工业设计", "花园")):
        return "通常每年3月至6月（历年参考）", "通常每年4月至10月（历年参考）", ["设计", "创意实践"]
    if any(word in name for word in ("数学", "建模", "统计", "力学", "物理", "化学", "测绘")):
        return "通常每年5月至9月（历年参考）", "通常每年7月至11月（历年参考）", ["学科竞赛", "科研实践"]
    return "通常每年3月至9月（历年参考）", "通常每年4月至12月（历年参考）", ["创新实践", "综合能力"]


_existing_names = {item["name"] for item in COMPETITION_CATALOG}
for _name in EXTRA_COMPETITION_NAMES:
    if _name in _existing_names:
        continue
    _registration_period, _competition_period, _tags = _catalog_defaults(_name)
    COMPETITION_CATALOG.append({
        "id": f"catalog-{len(COMPETITION_CATALOG) + 1}",
        "name": _name,
        "level": "全国普通高校大学生竞赛目录项目",
        "recognition": "是否纳入综测、推免或专业认定范围，必须以本人所在高校最新细则为准",
        "registrationStart": None,
        "registrationDeadline": None,
        "registrationLabel": "本年度正式报名通知待核实",
        "competitionPeriod": _competition_period,
        "usualRegistrationPeriod": _registration_period,
        "usualCompetitionPeriod": _competition_period,
        "officialUrl": None,
        "noticeUrl": None,
        "sourceName": "用户提供的2024全国普通高校大学生竞赛榜单；年度时间待官方通知",
        "tags": _tags,
    })

VERIFIED_OFFICIAL_URLS: dict[str, str] = {
    "中国大学生医学技术技能大赛": "https://medu.bjmu.edu.cn/bjmu/reg.do",
    "全国大学生地质技能大赛": "https://www.geosociety.org.cn/",
    "中国大学生机械工程创新创意大赛": "https://www.cmes.org/",
    "全国大学生水利创新设计大赛": "https://sljzw.hhu.edu.cn/11822/list.psp",
    "全国校园人工智能算法精英大赛": "https://www.aicomp.cn/",
    "全国大学生电子设计竞赛": "https://nuedc-training.com.cn/",
    "全国大学生机械创新设计大赛": "https://umic.moocollege.com/",
    "全国大学生结构设计竞赛": "https://www.structurecontest.com/home",
    "全国大学生广告艺术大赛": "https://www.sun-ada.net/",
    "全国大学生电子商务‘创新、创意及创业’挑战赛": "https://www.3chuang.net/",
    "中国大学生工程实践与创新能力大赛": "http://www.gcxl.edu.cn/new/index.html",
    "‘外研社·国才杯’‘理解当代中国’全国大学生外语能力竞赛": "http://uchallenge.unipus.cn/",
    "两岸新锐设计竞赛·华灿奖": "http://www.huacanjiang.com/home",
    "全国大学生创新创业训练计划年会展示": "http://gjcxcy.bjtu.edu.cn/Index.aspx",
    "全国大学生化工设计竞赛": "https://iche.zju.edu.cn/index.php",
    "全国大学生机器人竞赛（原全国大学生机器人大赛 RoboMaster / RoboCon）": "https://www.cnrobocon.net/",
    "中国机器人竞赛 RoboCup 机器人世界杯中国赛": "http://www.robotac.cn/",
    "全国大学生市场调查与分析大赛": "http://www.china-cssc.org/list-56-1.html",
    "全国大学生先进成图技术与产品信息建模创新大赛": "http://www.chengtudasai.com/",
    "全国三维数字化创新设计大赛": "https://3dds.3ddl.net/",
    "‘西门子杯’中国智能制造挑战赛": "http://www.siemenscup-cimc.org.cn/",
    "中国大学生服务外包创新创业大赛": "http://www.fwwb.org.cn/",
    "中国大学生计算机设计大赛": "https://jsjds.blcu.edu.cn/",
    "全国大学生智能汽车竞赛": "https://www.smartcar.zone/index.html",
    "全国大学生物理实验竞赛": "https://wlsycx.moocollege.com/",
    "全国大学生信息安全竞赛": "https://www.ciscn.cn/",
    "全国大学生统计建模大赛": "https://www.cmathc.org.cn/tjjmds",
    "全国大学生节能减排社会实践与科技竞赛": "https://www.jienengjianpai.org/",
    "华为ICT大赛": "https://e.huawei.com/cn/talent/ict-academy/#/ict-contest?compId=85132018",
    "‘大唐杯’全国大学生新一代信息通信技术大赛": "https://dtcup.dtxiaotangren.com/",
    "全国大学生嵌入式芯片与系统设计竞赛": "https://www.socchina.net/wx/home?trackType=1",
    "全国大学生生命科学竞赛（CULSC）": "https://culsc.cn/",
    "全国大学生物联网设计竞赛": "https://iot.sjtu.edu.cn/",
    "全国大学生光电设计竞赛": "https://gd.moocollege.com/home",
    "全国大学生集成电路创新创业大赛": "https://univ.ciciec.com/pod.jsp",
    "全国大学生金相技能大赛": "https://www.jxds.tech/",
    "‘中国软件杯’大学生软件设计大赛": "https://www.cnsoftbei.com/",
    "全国周培源大学生力学竞赛": "http://zpy.cstam.org.cn/index.aspx",
    "睿抗机器人开发者大赛（RAICOM）": "https://www.raicom.com.cn/",
    "全国高校BIM毕业设计创新大赛": "http://gxbsxs.glodonedu.com/index",
    "中国高校智能机器人创意大赛": "http://www.robotcontest.cn/",
    "中国好创意暨全国数字艺术设计大赛": "https://www.cdec.org.cn/",
    "中华经典诵读大赛": "https://www.jingdiansxj.cn/home",
    "中国高校计算机大赛": "https://www.appcontest.net/home/",
    "未来设计师·全国高校数字艺术设计大赛": "https://www.ncda.org.cn/index.php",
    "全国高校商业精英挑战赛": "https://ssyth.cubec.org.cn/",
    "‘学创杯’全国大学生创业综合模拟大赛": "http://www.xcbds.com",
    "全国大学生数字媒体科技作品及创意竞赛": "https://www.cmit.cn/wap/index.html",
    "全国大学生信息安全与对抗技术竞赛": "https://www.isclab.org.cn/",
    "全国大学生测绘学科创新创业智能大赛": "https://smt.whu.edu.cn/sshd/dxscxcyznds.htm",
    "‘挑战杯’中国大学生创业计划竞赛": "https://www.z-legko.com/",
    "ACM-ICPC国际大学生程序设计竞赛": "https://icpc.global/",
    "米兰设计周·中国高校设计学科师生优秀作品展": "https://milan-aap.org.cn/#/",
    "中美青年创客大赛": "https://chinaus-maker.cscse.edu.cn/",
    "中国机器人及人工智能大赛": "https://www.caairobot.com/index.html",
    "‘21世纪杯’全国英语演讲比赛": "https://contest.i21st.cn/",
    "iCAN大学生创新创业大赛": "https://www.g-ican.com/home/",
    "‘工行杯’全国大学生金融科技创新大赛": "https://www.gonghangbei.com/",
    "‘外教社杯’全国高校学生跨文化能力大赛": "https://ict.sflep.com/",
    "百度之星·程序设计大赛": "https://star.baidu.com/#/program-design-match2026?tab=1",
    "全国大学生工业设计大赛": "https://www.cuidc.net/",
    "全国大学生化工实验大赛": "http://edu.cteic.com/match/app/main",
    "全国大学生化学实验创新设计大赛": "https://cid.nju.edu.cn/",
    "全国大学生计算机系统能力大赛": "https://www.csc-he.cn/",
    "全国大学生花园设计建造竞赛": "https://landscape-caup.tongji.edu.cn/c8/f4/c10586a379124/page.htm",
    "全国本科院校税收风险管控案例大赛": "https://ssfkds.moocollege.com/",
    "全国大学生基础医学创新研究暨实验设计论坛（大赛）": "http://www.jcyxds.com/",
    "全国企业模拟竞赛大赛": "http://www.ibizsim.cn/",
    "全国高等院校校数智化企业经营沙盘大赛": "http://spbk.seentao.com",
    "全国数字建筑创新应用大赛": "http://bisai.ccen.com.cn/",
    "全国大学生能源经济学术创意大赛": "http://energy.qibebt.ac.cn/eneco/contribution/index.html",
    "‘科云杯’全国大学生财会职业能力大赛": "http://match.xmkeyun.com.cn/",
    "全国职业院校技能大赛": "https://www.vcsc.org.cn/",
    "全国大学生机器人竞赛-RoboTac": "http://www.robotac.cn/",
    "世界技能大赛": "https://worldskills.org/",
    "世界技能大赛中国选拔赛": "http://worldskillschina.mohrss.gov.cn/",
    "一带一路金砖国家技能发展与技术创新大赛": "http://www.brskills.com/#/index",
    "码蹄杯全国职业院校程序设计大赛": "https://matiji.net/matibei",
    "国际大学生智能农业装备创新大赛": "http://uiaec.ujs.edu.cn/",
}

for _item in COMPETITION_CATALOG:
    if _item["name"] in VERIFIED_OFFICIAL_URLS:
        _item["officialUrl"] = VERIFIED_OFFICIAL_URLS[_item["name"]]
        _item["sourceName"] = "赛事官方网站"


def _usual_months(value: str | None) -> list[int]:
    return [int(match.group(1)) for match in re.finditer(r"(1[0-2]|[1-9])月", value or "")]


def _months_until(now: datetime, month: int) -> int:
    return (month - now.month) % 12


def upcoming_by_usual_period(item: dict[str, Any], now: datetime | None = None) -> bool:
    current = now or datetime.now(timezone.utc)
    start = item.get("registrationStart")
    if start and datetime.fromisoformat(start) > current:
        return True
    if item.get("registrationDeadline"):
        return False
    usual_months = _usual_months(item.get("usualRegistrationPeriod"))
    # “即将报名”只覆盖当前月及未来约 60 天，避免把全年参考周期全部
    # 当成近期机会；当前周期的开始月也算作临近窗口。
    return bool(usual_months) and min(_months_until(current, month) for month in usual_months) <= 2


def competition_period_display(item: dict[str, Any]) -> str:
    value = item.get("usualCompetitionPeriod") or item.get("competitionPeriod") or "待官方通知"
    return f"通常{value}" if value.startswith("每年") else value


def competition_status(item: dict[str, Any], now: datetime | None = None) -> tuple[str, str]:
    current = now or datetime.now(timezone.utc)
    deadline = item.get("registrationDeadline")
    start = item.get("registrationStart")
    if deadline:
        deadline_at = datetime.fromisoformat(deadline)
        if deadline_at < current:
            return "本年度报名已结束", "官方报名截止时间已过"
        if start and datetime.fromisoformat(start) > current:
            return "待官方通知", "官方已发布未来报名时间，当前报名尚未开始"
        return "正在报名", "官方已发布本年度报名窗口"

    # 没有本年度官方报名日期时，不能用往年周期冒充“即将报名”。
    return "待官方通知", "本年度报名时间尚未由官方确认"


COMPETITION_LOGO_URLS: dict[str, str] = {
    "ACM-ICPC国际大学生程序设计竞赛": "https://icpc.global/static/media/mainLogoMobile2026.273f1be9.png",
    "全国大学生电子设计竞赛": "https://english.shanghai.gov.cn/cmsres/1b/1ba6b20106634cda858e9d02a9a953e2/10fb3ffde640eb9520c1593df1d8d41a.png",
    # Competition emblem published by China University Student Online.
    "全国大学生数学建模竞赛（高教社杯）": "https://univs-news-1256833609.cos.ap-beijing.myqcloud.com/123/upload/resources/image/7470838.png",
    # Challenge Cup emblem exposed by the official competition website.
    "挑战杯全国大学生课外学术科技作品竞赛": "https://www.tiaozhanbei.net/static/images/mobile/tzb_apple_icon.png",
    "‘挑战杯’中国大学生创业计划竞赛": "https://english.shanghai.gov.cn/cmsres/21/2123d4318faa4775833fae391cd386a8/b2a8276e445966bc534db424bf2950eb.png",
    "中国好创意暨全国数字艺术设计大赛": "https://storage.cdec.org.cn/hcy/2022/08/20220830194932963-SxzU.png",
    "全国大学生智能汽车竞赛": "https://www.smartcar.zone/upload/images/2024/7/161ea096aa7bf340.png",
    "全国大学生机械创新设计大赛": "https://oss.moocollege.com/competition-platform/default/0/KAC1gyKv_1769073119949.png",
    "中国大学生医学技术技能大赛": "https://medu.bjmu.edu.cn/bjmu/static/web-images/login_logo.png",
    "世界技能大赛": "https://worldskills.org/application/files/thumbnails/landscape/9915/9163/0149/48618174428_bcdb572d78_k.jpg",
}


def competition_logo_url(item: dict[str, Any]) -> str | None:
    """Return a small official-domain logo source for the frontend card."""
    named_logo = COMPETITION_LOGO_URLS.get(item.get("name", ""))
    if named_logo:
        return named_logo
    explicit = item.get("logoUrl")
    if explicit:
        return explicit
    official_url = item.get("officialUrl")
    host = urlparse(official_url or "").hostname
    if not host:
        return None
    if host in {"www.mcm.edu.cn", "mcm.edu.cn", "www.tiaozhanbei.net", "tiaozhanbei.net", "www.structurecontest.com", "structurecontest.com"}:
        return None
    return f"https://www.google.com/s2/favicons?domain={host}&sz=128"


def list_competitions(view: Literal["registering", "upcoming", "active", "all"] = "active") -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    all_records = []
    for item in COMPETITION_CATALOG:
        status, status_basis = competition_status(item, now)
        all_records.append({
            **item,
            "status": status,
            "statusBasis": status_basis,
            "upcomingEligible": upcoming_by_usual_period(item, now),
            "competitionPeriodDisplay": competition_period_display(item),
            "logoUrl": competition_logo_url(item),
        })
    records = all_records.copy()
    if view == "registering":
        records = [item for item in records if item["status"] == "正在报名"]
    elif view == "upcoming":
        records = [item for item in records if item["upcomingEligible"]]
    elif view == "active":
        records = [item for item in records if item["status"] in {"正在报名", "即将报名"}]
    status_summary = {status: sum(1 for item in all_records if item["status"] == status) for status in ("正在报名", "即将报名", "待官方通知", "本年度报名已结束")}
    status_summary["即将报名"] = sum(1 for item in all_records if item["upcomingEligible"])
    return {
        "view": view,
        "items": records,
        "statusSummary": status_summary,
        "updatedAt": now.isoformat(),
        "notice": "正在报名仅代表官方报名窗口当前开放；即将报名是按官方未来开始日期或往年周期预计，卡片仍会标记为待官方通知，最终以本年度官方通知为准。综测、保研是否加分以及具体分值，以本人所在高校最新综合测评和推免细则为准。",
    }


def _clean_text(value: str | None) -> str:
    text = unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return re.sub(r"\s+", " ", text).strip()


def _item_id(category: str, title: str, link: str) -> str:
    return hashlib.sha1(f"{category}:{title}:{link}".encode()).hexdigest()[:16]


def _extract_funding_fields(title: str, summary: str) -> tuple[str | None, str | None]:
    text = _clean_text(f"{title} {summary}")
    amount_patterns = (
        r"(?:融资|募资|筹集|募集|投资|获投|获融资|完成融资|融得|到账)[^。；，,]{0,18}?((?:人民币|美元|港币|¥|￥|\$)?\s*\d+(?:\.\d+)?\s*(?:亿|亿元|万|万元|万美元|亿港元|万港元|million|billion))",
        r"((?:人民币|美元|港币|¥|￥|\$)\s*\d+(?:\.\d+)?\s*(?:亿|亿元|万|万元|万美元|亿港元|万港元|million|billion))",
    )
    amount = next((match.group(1).replace(" ", "") for pattern in amount_patterns for match in [re.search(pattern, text, re.IGNORECASE)] if match), None)
    round_match = re.search(r"(Pre[- ]?A轮|Pre[- ]?B轮|A\+轮|[A-Z]轮|天使轮|种子轮|战略投资|战略融资|定向增发|IPO|上市融资)", text, re.IGNORECASE)
    round_name = round_match.group(1) if round_match else None
    return amount, round_name


def _infer_investment_industry(title: str, summary: str, fallback: str | None) -> str | None:
    text = _clean_text(f"{title} {summary}").lower()
    industry_terms = [
        ("生物医疗", ("生物医药", "医疗", "医药", "创新生物", "医院", "制药", "临床")),
        ("新能源", ("新能源", "储能", "电池", "光伏", "风电", "氢能", "充电")),
        ("新材料", ("新材料", "化工", "半导体材料", "光刻胶", "复合材料", "材料产业")),
        ("机器人", ("机器人", "具身智能", "人形机器人", "机械臂", "自动驾驶")),
        ("数字经济", ("数字经济", "软件", "数据平台", "云计算", "信息服务", "金融科技")),
        ("人工智能", ("人工智能", "ai", "大模型", "智能体", "机器学习", "深度学习")),
    ]
    for industry, terms in industry_terms:
        if any(term in text for term in terms):
            return industry
    return fallback


def _investment_heatmap(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    disclosed = [item for item in items if item.get("fundingAmount") or item.get("fundingRound")]
    industry_counts: dict[str, int] = {}
    subindustry_counts: dict[str, int] = {}
    subindustry_terms = {
        "大模型与生成式 AI": ("大模型", "生成式", "语言模型", "deepseek", "gpt"),
        "具身智能与机器人": ("机器人", "具身", "人形", "机械臂"),
        "芯片与算力": ("芯片", "算力", "半导体", "gpu"),
        "储能与新能源": ("储能", "电池", "光伏", "新能源", "氢能"),
        "创新药与医疗器械": ("创新药", "医疗", "医药", "生物", "器械"),
        "新材料与先进制造": ("新材料", "材料", "化工", "制造"),
        "软件与数字服务": ("软件", "saas", "云计算", "数字经济", "数据"),
    }
    for item in disclosed:
        industry = item.get("industry") or "其他行业"
        industry_counts[industry] = industry_counts.get(industry, 0) + 1
        text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
        for name, terms in subindustry_terms.items():
            if any(term in text for term in terms):
                subindustry_counts[name] = subindustry_counts.get(name, 0) + 1
    def ranked(counts: dict[str, int], preferred_order: list[str] | None = None) -> list[dict[str, Any]]:
        maximum = max(counts.values(), default=1)
        if preferred_order:
            order = {name: index for index, name in enumerate(preferred_order)}
            names = sorted(counts, key=lambda name: (order.get(name, len(order)), name))
        else:
            names = sorted(counts, key=lambda name: (-counts[name], name))
        return [{"name": name, "count": counts[name], "score": round(counts[name] / maximum * 100)} for name in names]
    industry_order = ["人工智能", "机器人", "新能源", "新材料", "生物医疗", "数字经济", "其他行业"]
    subindustry_order = ["大模型与生成式 AI", "具身智能与机器人", "芯片与算力", "储能与新能源", "创新药与医疗器械", "新材料与先进制造", "软件与数字服务"]
    return {"industries": ranked(industry_counts, industry_order), "subIndustries": ranked(subindustry_counts, subindustry_order), "sampleSize": len(disclosed), "windowDays": 30}


def _news_items(root: ET.Element, category: str, source_name: str, industry: str | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = _clean_text(item.findtext("title"))
        link = _clean_text(item.findtext("link"))
        # Bing News wraps the publisher URL in `url=...`; expose the real
        # article URL to the browser instead of the Bing redirect page.
        query_url = parse_qs(urlparse(link).query).get("url", [""])[0]
        link = query_url or link
        if not title or not link:
            continue
        source = _clean_text(item.findtext("source"))
        if not source:
            for child in item:
                if child.tag.rsplit("}", 1)[-1].lower() == "source":
                    source = _clean_text(child.text)
                    break
        source = source or source_name
        published = _clean_text(item.findtext("pubDate"))
        summary = _clean_text(item.findtext("description"))
        funding_amount, funding_round = _extract_funding_fields(title, summary)
        resolved_industry = _infer_investment_industry(title, summary, industry) if category == "investment" else industry
        items.append({
            "id": _item_id(category, title, link),
            "title": title,
            "summary": summary[:360],
            "url": link,
            "source": source,
            "publishedAt": published,
            "category": category,
            "industry": resolved_industry,
            "fundingAmount": funding_amount,
            "fundingRound": funding_round,
        })
    return items


def _arxiv_items(root: ET.Element, category: str, source_name: str) -> list[dict[str, Any]]:
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    items: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", ns):
        title = _clean_text(entry.findtext("atom:title", default="", namespaces=ns))
        link_node = entry.find("atom:link[@rel='alternate']", ns) or entry.find("atom:link", ns)
        link = (link_node.get("href") if link_node is not None else "") or ""
        if not title or not link:
            continue
        authors = [_clean_text(node.findtext("atom:name", default="", namespaces=ns)) for node in entry.findall("atom:author", ns)]
        published = _clean_text(entry.findtext("atom:published", default="", namespaces=ns))
        summary = _clean_text(entry.findtext("atom:summary", default="", namespaces=ns))
        items.append({
            "id": _item_id(category, title, link),
            "title": title,
            "summary": summary[:360],
            "url": link,
            "source": source_name,
            "publishedAt": published,
            "authors": authors[:5],
            "category": category,
        })
    return items


TECHNOLOGY_CATEGORIES = ["全部", "Agent", "具身智能", "大模型", "生成式 AI", "端侧模型", "多智能体", "AI 安全"]

SOURCE_IMAGE_URLS = {
    "arXiv": "https://upload.wikimedia.org/wikipedia/commons/b/bc/ArXiv_logo_2022.svg",
    "GitHub": "https://github.githubassets.com/assets/GitHub-Mark-ea2971cee799.png",
    "Hugging Face": "https://huggingface.co/front/assets/huggingface_logo-noborder.svg",
    "OpenAlex": "https://www.google.com/s2/favicons?domain=openalex.org&sz=128",
    "Hacker News": "https://news.ycombinator.com/y18.svg",
    "Tavily": "https://avatars.githubusercontent.com/u/135604139?s=128&v=4",
}

TECHNOLOGY_SOURCES = [
    {"id": "arxiv", "name": "arXiv", "description": "最新科研成果", "url": "https://arxiv.org/", "logoUrl": SOURCE_IMAGE_URLS["arXiv"]},
    {"id": "github", "name": "GitHub", "description": "热门开源项目", "url": "https://github.com/trending", "logoUrl": SOURCE_IMAGE_URLS["GitHub"]},
    {"id": "huggingface", "name": "Hugging Face", "description": "模型与数据集", "url": "https://huggingface.co/models", "logoUrl": SOURCE_IMAGE_URLS["Hugging Face"]},
    {"id": "openalex", "name": "OpenAlex", "description": "跨学科研究趋势", "url": "https://openalex.org/", "logoUrl": SOURCE_IMAGE_URLS["OpenAlex"]},
    {"id": "hackernews", "name": "Hacker News", "description": "科技社区热点", "url": "https://news.ycombinator.com/", "logoUrl": SOURCE_IMAGE_URLS["Hacker News"]},
    {"id": "tavily", "name": "Tavily", "description": "实时搜索与信息补充", "url": "https://tavily.com/", "logoUrl": SOURCE_IMAGE_URLS["Tavily"]},
]

def _technology_item(source: str, title: str, summary: str, url: str, *, kind: str, tags: list[str], metric: str = "", primary_category: str | None = None, image_url: str | None = None) -> dict[str, Any]:
    text = f"{title} {summary} {' '.join(tags)}".lower()
    topic_terms = {
        "人工智能": ("artificial intelligence", " ai ", "agent", "智能体", "llm", "language model", "模型"),
        "机器人": ("robot", "robotics", "机器人", "embodied", "具身", "autonomous"),
        "量子科技": ("quantum", "量子"),
        "生物医疗": ("bio", "biomedical", "medical", "health", "医疗", "生物"),
        "新能源": ("energy", "battery", "电池", "solar", "renewable", "储能"),
        "新材料": ("material", "materials", "chemistry", "化学", "新材料"),
    }
    inferred = [name for name, terms in topic_terms.items() if any(term in text for term in terms)]
    ai_subcategory = None
    if primary_category in {"人工智能", "机器人"} or "人工智能" in inferred or "机器人" in inferred:
        if any(term in text for term in ("multi-agent", "multi agent", "多智能体")):
            ai_subcategory = "多智能体"
        elif any(term in text for term in ("embodied", "具身", "robot", "robotics", "机器人")):
            ai_subcategory = "具身智能"
        elif any(term in text for term in ("edge", "on-device", "端侧", "mobile", "coreml", "whisperkit")):
            ai_subcategory = "端侧模型"
        elif any(term in text for term in ("safety", "alignment", "red team", "安全对齐")):
            ai_subcategory = "AI 安全"
        elif any(term in text for term in ("generative", "生成式", "diffusion", "text generation")):
            ai_subcategory = "生成式 AI"
        elif any(term in text for term in ("agent", "智能体", "tool use", "workflow")):
            ai_subcategory = "Agent"
        else:
            ai_subcategory = "大模型"
    return {
        "id": _item_id("technology-frontier", title, url),
        "title": title,
        "summary": _clean_text(summary)[:360],
        "url": url,
        "source": source,
        "imageUrl": image_url or SOURCE_IMAGE_URLS.get(source),
        "kind": kind,
        "tags": list(dict.fromkeys([*tags, *inferred])),
        "primaryCategory": primary_category or (inferred[0] if inferred else None),
        "subCategory": ai_subcategory,
        "metric": metric,
        "publishedAt": datetime.now(timezone.utc).isoformat(),
    }


def _build_technology_trends(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Calculate trend scores from the currently fetched source records.

    The labels are a stable vocabulary for the UI, while the score and order
    come from this refresh's titles, summaries, tags and source metrics.
    """
    vocabulary = {
        "AI Agent": ("agent", "智能体", "multi-agent", "tool use", "workflow", "autogpt", "coding agent"),
        "具身智能": ("具身", "embodied", "robot", "robotics", "机器人", "autonomous"),
        "量子计算": ("quantum", "量子"),
        "端侧模型": ("edge", "on-device", "端侧", "mobile", "coreml", "whisperkit", "small language model"),
        "脑机接口": ("brain-computer", "脑机", "neural interface", "bci", "neural"),
        "生成式 AI": ("generative", "生成式", "llm", "language model", "diffusion", "transformer", "text generation"),
        "开源生态": ("github", "open source", "开源", "repository", "repo", "community"),
        "模型与数据": ("model", "模型", "dataset", "数据集", "embedding", "inference"),
    }
    raw_scores: dict[str, float] = {name: 0.0 for name in vocabulary}
    for item in items:
        text = " ".join([str(item.get("title", "")), str(item.get("summary", "")), *[str(tag) for tag in item.get("tags", [])]]).lower()
        source_weight = {"GitHub": 1.0, "Hugging Face": 1.1, "OpenAlex": 1.25, "Hacker News": 0.9}.get(item.get("source", ""), 1.0)
        metric_text = str(item.get("metric", ""))
        metric_numbers = [int(value.replace(",", "")) for value in re.findall(r"\d[\d,]*", metric_text)]
        metric_weight = 1.0 + min((metric_numbers[0] / 100000) if metric_numbers else 0.0, 2.0)
        for name, terms in vocabulary.items():
            matches = sum(1 for term in terms if term.lower() in text)
            if matches:
                raw_scores[name] += matches * source_weight * metric_weight
    ranked = sorted(raw_scores.items(), key=lambda entry: entry[1], reverse=True)
    non_zero = [entry for entry in ranked if entry[1] > 0]
    if not non_zero:
        return []
    maximum = non_zero[0][1]
    return [{"name": name, "score": max(12, round(value / maximum * 100))} for name, value in non_zero[:5]]


def _recent_window() -> tuple[str, int]:
    since = datetime.now(timezone.utc) - timedelta(days=30)
    return since.strftime("%Y-%m-%d"), int(since.timestamp())


async def _fetch_github() -> list[dict[str, Any]]:
    since, _ = _recent_window()
    async with httpx.AsyncClient(timeout=12, headers={"Accept": "application/vnd.github+json", "User-Agent": "RoadwiseAI/1.0"}) as client:
        topics = ["artificial intelligence", "robotics", "quantum computing", "biomedical", "renewable energy", "new materials"]
        responses = await asyncio.gather(*[client.get("https://api.github.com/search/repositories", params={"q": f"{topic} pushed:>={since}", "sort": "stars", "order": "desc", "per_page": 3}) for topic in topics], return_exceptions=True)
    records: dict[str, dict[str, Any]] = {}
    topic_labels = {"artificial intelligence": "人工智能", "robotics": "机器人", "quantum computing": "量子科技", "biomedical": "生物医疗", "renewable energy": "新能源", "new materials": "新材料"}
    for topic, response in zip(topics, responses):
        if isinstance(response, Exception):
            continue
        response.raise_for_status()
        for item in response.json().get("items", []):
            item["_topic"] = topic_labels[topic]
            records[f"{item.get('full_name', '')}:{topic}"] = item
    return [_technology_item("GitHub", item.get("full_name", "开源项目"), item.get("description", "热门开源项目"), item.get("html_url", "https://github.com"), kind="OPEN SOURCE", tags=["开源", "GitHub", item.get("_topic", "")], metric=f"★ {item.get('stargazers_count', 0):,}", primary_category=item.get("_topic"), image_url=f"https://opengraph.githubassets.com/1/{item.get('full_name')}" if item.get("full_name") else item.get("owner", {}).get("avatar_url")) for item in list(records.values())[:8]]


async def _fetch_arxiv() -> list[dict[str, Any]]:
    since, _ = _recent_window()
    arxiv_since = since.replace("-", "") + "0000"
    arxiv_until = datetime.now(timezone.utc).strftime("%Y%m%d2359")
    url = "http://export.arxiv.org/api/query"
    topics = [
        ('all:"AI agent"', "Agent"),
        ('all:embodied', "具身智能"),
        ('all:"large language model"', "大模型"),
        ('all:"generative AI"', "生成式 AI"),
        ('all:"edge AI"', "端侧模型"),
        ('all:"multi-agent"', "多智能体"),
        ('all:"AI safety"', "AI 安全"),
    ]
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "RoadwiseAI/1.0"}) as client:
        responses = await asyncio.gather(*[client.get(url, params={"search_query": f'{query} AND submittedDate:[{arxiv_since} TO {arxiv_until}]', "start": 0, "max_results": 3, "sortBy": "submittedDate", "sortOrder": "descending"}) for query, _ in topics], return_exceptions=True)
    records: dict[str, dict[str, Any]] = {}
    topic_terms = {
        "Agent": ("agent", "智能体"),
        "具身智能": ("embodied", "具身"),
        "大模型": ("large language model", "llm", "foundation model"),
        "生成式 AI": ("generative", "diffusion", "生成式"),
        "端侧模型": ("edge", "on-device", "端侧"),
        "多智能体": ("multi-agent", "multi agent"),
        "AI 安全": ("ai safety", "alignment", "red team"),
    }

    def relevance(item: dict[str, Any], topic: str) -> int:
        text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
        return sum(term in text for term in topic_terms[topic])

    for (_, topic_label), response in zip(topics, responses):
        if isinstance(response, Exception):
            continue
        response.raise_for_status()
        for item in _arxiv_items(ET.fromstring(response.content), "technology", "arXiv"):
            item["_topic"] = topic_label
            existing = records.get(item["url"])
            if not existing or relevance(item, topic_label) > relevance(existing, existing.get("_topic", topic_label)):
                records[item["url"]] = item
    return [_technology_item("arXiv", item["title"], item.get("summary", ""), item["url"], kind="RESEARCH", tags=["论文", "arXiv", "人工智能", item.get("_topic", "")], metric="最新研究", primary_category="人工智能") for item in list(records.values())[:24]]


async def _fetch_huggingface() -> list[dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(days=30)
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": "RoadwiseAI/1.0"}) as client:
        response = await client.get("https://huggingface.co/api/models", params={"sort": "lastModified", "direction": "-1", "limit": 8})
        response.raise_for_status()
        payload = response.json()
    return [_technology_item("Hugging Face", item.get("id", "模型"), "社区热度较高的模型，可进入模型卡查看任务、许可证和下载信息。", f"https://huggingface.co/{item.get('id', '')}", kind="MODEL", tags=["模型", item.get("pipeline_tag") or "AI"], metric=f"↓ {item.get('downloads', 0):,}") for item in payload if item.get("id") and item.get("lastModified") and datetime.fromisoformat(item["lastModified"].replace("Z", "+00:00")) >= since]


async def _fetch_openalex() -> list[dict[str, Any]]:
    since, _ = _recent_window()
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": "RoadwiseAI/1.0"}) as client:
        params = {"search": "artificial intelligence robotics quantum biomedical energy materials", "filter": f"from_publication_date:{since}", "sort": "cited_by_count:desc", "per-page": 8}
        contact = os.getenv("OPENALEX_EMAIL", "").strip()
        if contact:
            params["mailto"] = contact
        response = await client.get("https://api.openalex.org/works", params=params)
        response.raise_for_status()
        payload = response.json()
    items = []
    for work in payload.get("results", []):
        title = work.get("title") or "研究成果"
        items.append(_technology_item("OpenAlex", title, "跨学科研究成果，可查看作者、期刊和开放获取信息。", work.get("id") or "https://openalex.org/", kind="RESEARCH", tags=["研究", "OpenAlex"], metric=f"被引 {work.get('cited_by_count', 0):,}"))
    return items


async def _fetch_hackernews() -> list[dict[str, Any]]:
    _, since_timestamp = _recent_window()
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": "RoadwiseAI/1.0"}) as client:
        topics = ["AI", "robotics", "quantum", "biomedical", "renewable energy", "materials"]
        responses = await asyncio.gather(*[client.get("https://hn.algolia.com/api/v1/search", params={"query": topic, "tags": "story", "numericFilters": f"created_at_i>={since_timestamp}", "hitsPerPage": 3}) for topic in topics], return_exceptions=True)
    records: dict[str, dict[str, Any]] = {}
    topic_labels = {"AI": "人工智能", "robotics": "机器人", "quantum": "量子科技", "biomedical": "生物医疗", "renewable energy": "新能源", "materials": "新材料"}
    for topic, response in zip(topics, responses):
        if isinstance(response, Exception):
            continue
        response.raise_for_status()
        for item in response.json().get("hits", []):
            item["_topic"] = topic_labels[topic]
            records[f"{item.get('objectID', '')}:{topic}"] = item
    return [_technology_item("Hacker News", item.get("title", "社区讨论"), "科技社区正在讨论的技术话题，可进一步追踪原文和评论。", item.get("url") or f"https://news.ycombinator.com/item?id={item.get('objectID', '')}", kind="COMMUNITY", tags=["社区", "趋势", item.get("_topic", "")], metric=f"▲ {item.get('points', 0)}", primary_category=item.get("_topic")) for item in list(records.values())[:8] if item.get("title")]


async def _fetch_tavily() -> list[dict[str, Any]]:
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Tavily 未调用：后端未配置 TAVILY_API_KEY")
    async with httpx.AsyncClient(timeout=15, headers={"Content-Type": "application/json", "User-Agent": "RoadwiseAI/1.0"}) as client:
        response = await client.post("https://api.tavily.com/search", json={"api_key": api_key, "query": "AI robotics quantum biomedical renewable energy new materials technology", "topic": "news", "time_range": "month", "search_depth": "basic", "max_results": 8, "include_answer": False})
        response.raise_for_status()
        payload = response.json()
    return [_technology_item("Tavily", item.get("title", "科技新闻"), item.get("content", "实时技术搜索结果。"), item.get("url", "https://tavily.com"), kind="COMMUNITY", tags=["科技新闻", "实时搜索"], metric="实时") for item in payload.get("results", []) if item.get("title") and item.get("url")]


async def list_technology_frontier(force_refresh: bool = False) -> dict[str, Any]:
    cache_key = "technology-frontier"
    now = time.time()
    cached = _cache.get(cache_key)
    if cached and not force_refresh and now - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]
    async with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and not force_refresh and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
        fetchers = [_fetch_arxiv(), _fetch_github(), _fetch_huggingface(), _fetch_openalex(), _fetch_hackernews(), _fetch_tavily()]
        results = await asyncio.gather(*fetchers, return_exceptions=True)
        source_names = ["arXiv", "GitHub", "Hugging Face", "OpenAlex", "Hacker News", "Tavily"]
        source_batches: list[list[dict[str, Any]]] = [[] for _ in source_names]
        errors: list[str] = []
        for index, (source_name, result) in enumerate(zip(source_names, results)):
            if isinstance(result, Exception):
                errors.append(str(result))
                if source_name in _technology_source_cache:
                    source_batches[index] = _technology_source_cache[source_name]
            else:
                source_batches[index] = result
                if result:
                    _technology_source_cache[source_name] = result
        items: list[dict[str, Any]] = []
        # arXiv is queried separately for every AI subcategory, so preserve
        # that complete category coverage first, then add a small sample from
        # each other provider.
        if source_batches:
            items.extend(source_batches[0][:24])
        for batch in source_batches[1:]:
            items.extend(batch[:8])
        unique_items: dict[str, dict[str, Any]] = {}
        for item in items:
            key = _clean_text(item.get("title")).lower() or item.get("url", "")
            unique_items[key] = item
        items = list(unique_items.values())[:64]
        trends = _build_technology_trends(items)
        payload = {
            "categories": TECHNOLOGY_CATEGORIES,
            "featured": items[0] if items else None,
            "trends": trends,
            "items": items,
            "sources": TECHNOLOGY_SOURCES,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "cacheTtlSeconds": CACHE_TTL_SECONDS,
            "errors": errors,
            "notice": "数据由 FastAPI 在服务端聚合 arXiv、GitHub、Hugging Face、OpenAlex、Hacker News 等公开接口后返回；前端不直接保存或调用外部 API Key。",
        }
        _cache[cache_key] = (now, payload)
        return payload


async def _fetch_feed(category: str, feed: dict[str, str]) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": "RoadwiseAI/1.0"}) as client:
        response = await client.get(feed["url"])
        response.raise_for_status()
    root = ET.fromstring(response.content)
    return _news_items(root, category, feed["name"], feed.get("industry"))


async def list_opportunities(category: OpportunityCategory, force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    cached = _cache.get(category)
    if cached and not force_refresh and now - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    async with _cache_lock:
        cached = _cache.get(category)
        if cached and not force_refresh and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
        results = await asyncio.gather(*[_fetch_feed(category, feed) for feed in FEED_CONFIGS[category]], return_exceptions=True)
        items: list[dict[str, Any]] = []
        errors: list[str] = []
        for result in results:
            if isinstance(result, Exception):
                errors.append(str(result))
            else:
                items.extend(result)
        unique = {item["id"]: item for item in items}
        if not unique and errors and cached:
            stale_payload = dict(cached[1])
            stale_payload["errors"] = errors
            stale_payload["stale"] = True
            return stale_payload
        payload = {
            "category": category,
            "items": list(unique.values())[:300 if category == "investment" else 30],
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "cacheTtlSeconds": CACHE_TTL_SECONDS,
            "sources": [feed["name"] for feed in FEED_CONFIGS[category]],
            "industries": sorted({feed.get("industry") for feed in FEED_CONFIGS[category] if feed.get("industry")}),
            "heatmap": _investment_heatmap(list(unique.values())) if category == "investment" else {"industries": [], "subIndustries": [], "sampleSize": 0, "windowDays": 30},
            "errors": errors,
            "stale": False,
        }
        _cache[category] = (now, payload)
        return payload
