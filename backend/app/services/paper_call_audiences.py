"""Eligibility notes checked against the linked call for the listed edition."""

NO_DEGREE_REQUIREMENT_LISTED = "官方征稿未注明学历要求"

# The date is the deadline as displayed in Shanghai, guarding against reused URLs.
CEPR_AUDIENCES = {
    ("cepr-12th-european-workshop-household-finance", "2026-12-10"): "家庭金融研究者；普通投稿未注明学历，全体作者均为博士生可走免投稿费通道",
    ("fourteenth-cepr-economic-history-symposium", "2026-12-11"): "经济史研究者；提交者须到场报告，征稿未注明学历要求",
    ("central-banking-research-workshop", "2026-12-12"): "央行相关领域研究者；特别欢迎亚洲央行的青年研究人员",
    ("5th-bocconi-cepr-finance-workshop-banking-and-corporate-finance", "2026-12-16"): NO_DEGREE_REQUIREMENT_LISTED,
    ("2nd-fyi-workshop-publishing-top-macro-finance-journals", "2026-12-19"): "面向博士后及未获终身教职的助理教授",
    ("european-research-workshop-international-trade-erwit-2027", "2027-01-04"): "国际贸易研究者；优先考虑近期未在本研讨会报告过的作者",
    ("banking-regulation-and-market-based-finance-interconnectedness-risk-migration-and-regulatory", "2027-01-05"): NO_DEGREE_REQUIREMENT_LISTED,
    ("international-seminar-trade-isot-3rd-edition", "2027-01-11"): NO_DEGREE_REQUIREMENT_LISTED,
    ("34th-cepr-european-summer-symposium-international-macroeconomics-essim", "2027-01-11"): "宏观经济研究者；报告人须现场参会，征稿未注明学历要求",
    ("cepr-public-economics-annual-symposium-2027", "2027-01-13"): "公共经济学研究者；征稿未注明学历要求",
    ("imt-lucca-cepr-workshop-machine-learning-economics", "2027-02-01"): NO_DEGREE_REQUIREMENT_LISTED,
    ("rfberlin-cepr-annual-1", "2027-02-01"): "劳动经济学研究者；面向不同职业阶段，征稿未注明学历要求",
    ("luiss-cepr-finance-workshop-2027", "2027-02-02"): "金融研究者；投稿人须报告入选论文，征稿未注明学历要求",
    ("9th-european-conference-financial-intermediation-and-corporate-finance", "2027-02-16"): "提交者须为报告人，每位报告人限投一篇；征稿未注明学历要求",
    ("subjective-expectations-and-reality-what-have-we-learned-and-whats-next", "2027-03-01"): NO_DEGREE_REQUIREMENT_LISTED,
}

CCF_MAIN_CALLS_2027 = {
    "RSS": ("https://roboticsconference.org/information/cfp/", NO_DEGREE_REQUIREMENT_LISTED),
    "CPAL": ("https://cpal.cc/call_for_papers/", NO_DEGREE_REQUIREMENT_LISTED),
    "ICAPS": ("https://icaps27.icaps-conference.org/calls/cfp", NO_DEGREE_REQUIREMENT_LISTED),
    "CVC": ("https://saiconference.com/CVC/CallforPapers", NO_DEGREE_REQUIREMENT_LISTED),
    "IntelliSys": ("https://saiconference.com/IntelliSys/CallforPapers", NO_DEGREE_REQUIREMENT_LISTED),
    "ICML": ("https://icml.cc/Conferences/2027/CallForPapers", "官方征稿未注明学历要求，作者须遵守投稿数量及互惠审稿规则"),
    "GECCO": ("https://gecco-2027.sigevo.org/call-for-papers", NO_DEGREE_REQUIREMENT_LISTED),
    "COLT": ("https://learningtheory.org/colt2027/cfp.html", "普通投稿未注明学历；最佳学生论文奖要求主要贡献者为全日制学生"),
    "IJCNN": ("https://ijcnn.org/2027/authors/call-for-papers", "面向神经网络相关研究者；征稿未注明学历要求"),
    "IEEE CEC": ("https://ieeecec.org/2027/authors/call-for-papers", "面向演化计算相关研究者；征稿未注明学历要求"),
    "ICDAR": ("https://icdar2027.org/call-for-papers", NO_DEGREE_REQUIREMENT_LISTED),
    "ECAF": ("https://2027.ecafconference.org/callForPapers", NO_DEGREE_REQUIREMENT_LISTED),
    "ECAI": ("https://ecai2027.org/calls/main-track.html", "面向 AI 研究人员；征稿未注明学历要求"),
    "ICMLA": ("https://www.icmla-conference.org/icmla27/callforpapers.html", "面向研究人员和从业者；征稿未注明学历要求"),
}

# These requirements apply to specific submission tracks, not the whole conference.
CCF_TRACK_CALLS_2027 = {
    ("AAMAS", "AAAI fast track"): ("https://warwick.ac.uk/fac/sci/dcs/aamas2027/calls/call-for-aaai-fast-track/", "仅限 AAAI 2027 主技术赛道未录用论文，所有人工评审评分须至少 5 分"),
    ("COLING", "Commitment deadline"): ("https://2027.coling-iccl.org/calls/main_conference_papers/", "须持有符合要求的 ARR 评审结果，提交长篇研究论文"),
    ("NAACL", "NAACL commitment"): ("https://2027.naacl.org/calls/main_conference_papers/", "须持有符合要求的 ARR 评审及元评审结果"),
    ("ICPR", "All dates tentative; March 1 is paper registration"): ("https://www.icpr2027.com/web/cfp", "线上会面向学生、学界和业界研究者；未细分学生阶段"),
    ("ACL", "ARR Submission"): ("https://2027.aclweb.org/calls/main/", "主会论文须通过 ARR 投稿和评审；征稿未注明学历要求"),
}


def ccf_audience_2027(acronym: str, track: str) -> tuple[str, str] | None:
    for (name, prefix), note in CCF_TRACK_CALLS_2027.items():
        if acronym == name and track.startswith(prefix):
            return note
    if track == "投稿截止" or (acronym, track) in {
        ("CVC", "Round 2"), ("IntelliSys", "Round 2"), ("ICDAR", "Conference track"),
    } or any(acronym == name and track.startswith(prefix) for name, prefix in (
        ("RSS", "Stage 1:"), ("COLT", "Expected rebuttal"),
        ("ECAF", "Regular full research papers"), ("ICMLA", "Main Conference Papers"),
    )):
        return CCF_MAIN_CALLS_2027.get(acronym)
    return None
