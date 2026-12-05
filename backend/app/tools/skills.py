"""内置 Skill 与外部 Skill 的注册中心。"""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    instructions: str


BUILTIN_SKILLS = [
    Skill(
        "project_create",
        "制定项目计划，拆分阶段和任务",
        "必须先阅读并提炼所有可读附件；从用户需求和附件事实判断项目类型，必须输出 projectType，且只能是“个人项目”“创业项目”“企业项目”之一，同时输出 typeReason。用户明确说“创业/商业/市场验证”，或材料涉及商业计划书、商业模式、产品、平台、资产管理、融资、客户付费时优先判断为创业项目；明确说“企业内部/SOP/组织流程”时判断为企业项目；只有个人研究、学习或个人工具才判断为个人项目。必须输出具体的 projectName 和 80-160字、最多3句的 summary 项目简介，只说明要解决的问题、面向对象、实施路径或预期产出；禁止把文件名、题号、长背景和完整材料分析塞进 summary。附件不为空时，attachments 必须逐个给出基于原文的 summary，不能只复述文件名。按实施顺序输出 stages，每阶段给出目的和可单独验收的具体任务。引用材料时说明依据；未知的日期、负责人或验收指标标记待确认。缺少项目目标时先询问，stages 返回 null。",
    ),
    Skill("project_edit", "调整项目阶段、任务和优先级", "根据现有计划和用户指令修改指定阶段、任务或执行顺序，保留其他内容和阶段 ID。输出完整更新后的 stages，并概述改动。缺少计划或具体修改内容时先询问，stages 返回 null。"),
    Skill("project_review", "结合项目进度和成果材料进行评审", "先确认本轮评审对象。有新附件且未指定其他对象时，直接评审新附件。只有明确提供了项目进度时，才按目标和验收要求评审完成情况。指出材料的具体依据、证据缺口、风险和优先行动；证据不足时 score 返回 null。"),
    Skill("web-search", "联网检索公开网页、新闻和资料并返回来源", "涉及最新信息或用户明确要求搜索时调用 web_search；回答必须列出来源链接并区分检索事实与推断。"),
    Skill("roadwise-data", "查询 Roadwise 技术前沿、资本风向和赛事机会数据", "涉及产品内数据、趋势、筛选或行业分布时调用 roadwise_data；不要编造接口没有返回的记录。"),
]

EXTERNAL_SKILLS: dict[str, dict[str, Any]] = {
    "grill-me": {"name": "grill-me", "description": "以严格审查方式挑战项目假设、方案和实施风险", "instructions": "按严格审查结构输出：重述、最强版本、假设、风险、反驳问题、自我挑战、结论和下一步。以代码、日志和配置为证据。", "enabled": True},
}


def list_skills() -> list[dict[str, Any]]:
    return [{"name": item.name, "description": item.description, "source": "builtin", "enabled": True} for item in BUILTIN_SKILLS] + [
        {**item, "source": "external"} for item in EXTERNAL_SKILLS.values()
    ]


def skill_context(skill_names: list[str] | None = None) -> str:
    selected = skill_names or [item.name for item in BUILTIN_SKILLS]
    all_items = {item.name: item for item in BUILTIN_SKILLS}
    external = EXTERNAL_SKILLS
    return "\n".join(
        f"Skill {name}: {(all_items[name].description + '. ' + all_items[name].instructions) if name in all_items else external[name]['description'] + '. ' + external[name]['instructions']}"
        for name in selected if name in all_items or name in external
    )
