#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
计算机学院 2025-2026 学年综合测评细则（结构化）与计算引擎

总分 M = A×20% + B×70% + C×10%
  A = A1 + A2 - A3（下限 0），A1 ≤ 30（基础分 20），A2 ≤ 70
  B = 学习成绩（学分加权平均分，含小学期按学分加权合并）
  C = C1 + C2 + C3 + C4，C1 ≤ 40，C2 ≤ 20，C3 ≤ 20，C4 ≤ 20
排名：按 M 降序；M 相同按 B 降序；两者都相同则并列。
本模块只含纯函数，不依赖数据库，便于测试。
"""

from typing import Dict, List, Any, Optional, Iterable

RULE_VERSION = "2025-2026-计算机学院"

WEIGHTS = {"A": 0.2, "B": 0.7, "C": 0.1}

A1_BASE = 20.0
CAPS = {"A1": 30.0, "A2": 70.0, "C1": 40.0, "C2": 20.0, "C3": 20.0, "C4": 20.0}
B_RANGE = (0.0, 100.0)
CATEGORIES = ["A1", "A2", "A3", "C1", "C2", "C3", "C4"]

PUBLICITY_DAYS = 3

# ---------------------------------------------------------------------------
# 结构化细则条目：code -> 规则
# score: 固定分；range: 区间分（由审核人在区间内给定）；per: 按次/学时计分
# group: 同一 group 内只取最高分（"同类取最高"）
# ---------------------------------------------------------------------------
RULE_ITEMS: Dict[str, Dict[str, Any]] = {
    # A1 思想品德基础分及加分（基础分 20，上限 30）
    "A1_MODEL_TRAINEE": {"cat": "A1", "name": "军训标兵", "score": 2},
    "A1_BLOOD_DONATION": {"cat": "A1", "name": "无偿献血", "score": 1},
    "A1_MORAL_STYLE": {"cat": "A1", "name": "道德风尚奖", "score": 1},

    # A2 荣誉称号、集体荣誉、宿舍、学生干部（上限 70）
    "A2_HONOR_NATIONAL": {"cat": "A2", "name": "个人荣誉称号-国家级", "score": 10},
    "A2_HONOR_PROVINCE": {"cat": "A2", "name": "个人荣誉称号-省级", "score": 8},
    "A2_HONOR_CITY": {"cat": "A2", "name": "个人荣誉称号-市级", "score": 6},
    "A2_HONOR_SCHOOL": {"cat": "A2", "name": "个人荣誉称号-校级", "score": 5},
    "A2_CLASS_NATIONAL": {"cat": "A2", "name": "先进班集体-国家级", "score": 15, "group": "A2_CLASS"},
    "A2_CLASS_PROVINCE": {"cat": "A2", "name": "先进班集体-省级", "score": 5, "group": "A2_CLASS"},
    "A2_CLASS_CITY": {"cat": "A2", "name": "先进班集体-市级", "score": 3, "group": "A2_CLASS"},
    "A2_CLASS_SCHOOL": {"cat": "A2", "name": "先进班集体-校级", "score": 2, "group": "A2_CLASS"},
    "A2_DORM_85_90": {"cat": "A2", "name": "校文明宿舍评比 85-90 分", "score": 3, "group": "A2_DORM"},
    "A2_DORM_91": {"cat": "A2", "name": "校文明宿舍评比 ≥91 分", "score": 5, "group": "A2_DORM"},
    "A2_DORM_AWARD": {"cat": "A2", "name": "获评文明宿舍", "score": 10, "group": "A2_DORM"},
    "A2_CADRE_CLASS_MAIN": {"cat": "A2", "name": "班级主要干部（班长/团支书）", "score": 5, "group": "A2_CADRE"},
    "A2_CADRE_CLASS": {"cat": "A2", "name": "班级其他干部", "score": 4, "group": "A2_CADRE"},
    "A2_CADRE_DEPT_MAIN": {"cat": "A2", "name": "院系学生组织主要干部", "score": 6, "group": "A2_CADRE"},
    "A2_CADRE_DEPT": {"cat": "A2", "name": "院系学生组织其他干部", "score": 4, "group": "A2_CADRE"},
    "A2_CADRE_ASSISTANT": {"cat": "A2", "name": "辅导员/班主任助理", "score": 4, "group": "A2_CADRE"},
    "A2_CADRE_SCHOOL_MAIN": {"cat": "A2", "name": "校级学生组织主要干部", "score": 8, "group": "A2_CADRE"},
    "A2_CADRE_SCHOOL": {"cat": "A2", "name": "校级学生组织其他干部", "score": 5, "group": "A2_CADRE"},

    # A3 扣分项（扣分值以正数记录）
    "A3_PROBATION": {"cat": "A3", "name": "留校察看处分", "score": 30, "group": "A3_PUNISH"},
    "A3_DEMERIT": {"cat": "A3", "name": "记过处分", "score": 25, "group": "A3_PUNISH"},
    "A3_SERIOUS_WARNING": {"cat": "A3", "name": "严重警告处分", "score": 20, "group": "A3_PUNISH"},
    "A3_WARNING": {"cat": "A3", "name": "警告处分", "score": 15, "group": "A3_PUNISH"},
    "A3_DORM_61_74": {"cat": "A3", "name": "宿舍评比 61-74 分", "score": 5, "group": "A3_DORM"},
    "A3_DORM_40_60": {"cat": "A3", "name": "宿舍评比 40-60 分", "score": 10, "group": "A3_DORM"},
    "A3_DORM_BELOW_40": {"cat": "A3", "name": "宿舍评比 40 分以下", "score": 20, "group": "A3_DORM"},
    "A3_ABSENT_CLASS": {"cat": "A3", "name": "旷课（每学时）", "per": 0.5},
    "A3_ABSENT_EVENING": {"cat": "A3", "name": "旷晚自习（每次）", "per": 0.5},
    "A3_CRITICISM": {"cat": "A3", "name": "通报批评", "per": 10},
    "A3_PE_LATE": {"cat": "A3", "name": "体育训练迟到（每次）", "per": 0.3},
    "A3_PE_ABSENT": {"cat": "A3", "name": "体育训练旷训（每次）", "per": 0.5},
    "A3_GAMES_LATE": {"cat": "A3", "name": "运动会观众迟到（每次）", "per": 0.3},
    "A3_GAMES_ABSENT": {"cat": "A3", "name": "运动会观众缺席（每次）", "per": 0.5},
    "A3_PE_FESTIVAL_ABSENT": {"cat": "A3", "name": "体育节旷赛（每次）", "per": 3},

    # C2 体育竞技（上限 20）
    "C2_NATIONAL": {"cat": "C2", "name": "体育竞赛-国家级", "range": [15, 20]},
    "C2_PROVINCE": {"cat": "C2", "name": "体育竞赛-省级", "range": [10, 14]},
    "C2_CITY": {"cat": "C2", "name": "体育竞赛-市级", "range": [5, 9]},
    "C2_SCHOOL": {"cat": "C2", "name": "体育竞赛-校级", "range": [4, 8]},
    "C2_SCHOOL_TEAM": {"cat": "C2", "name": "校运动队队员", "range": [3, 5]},
    "C2_FITNESS_GOOD": {"cat": "C2", "name": "体质健康测试良好及以上", "score": 2},
    "C2_PHALANX": {"cat": "C2", "name": "运动会方队/开幕式表演等", "score": 4},
    "C2_SCHOOL_GAME_RANK": {"cat": "C2", "name": "校级比赛名次（第1名6.5，每降一名-0.5）", "rank_base": 6.5, "rank_step": 0.5, "participate": 1},
    "C2_COLLEGE_GAME_RANK": {"cat": "C2", "name": "院级比赛名次（第1名5，每降一名-1）", "rank_base": 5, "rank_step": 1, "participate": 0.5},
    "C2_PE_FESTIVAL_FINISH": {"cat": "C2", "name": "体育节完赛", "score": 4},

    # C3 文化艺术与素养（上限 20）
    "C3_ART_NATIONAL": {"cat": "C3", "name": "文艺竞赛-国家级", "awards": {"一等奖": 20, "二等奖": 17, "三等奖": 15}},
    "C3_ART_PROVINCE": {"cat": "C3", "name": "文艺竞赛-省级", "awards": {"一等奖": 14, "二等奖": 12, "三等奖": 10}},
    "C3_ART_CITY": {"cat": "C3", "name": "文艺竞赛-市级", "awards": {"一等奖": 9, "二等奖": 7, "三等奖": 5}},
    "C3_ART_SCHOOL": {"cat": "C3", "name": "文艺竞赛-校级", "awards": {"一等奖": 4, "二等奖": 3, "三等奖": 2}},
    "C3_ART_COLLEGE": {"cat": "C3", "name": "文艺竞赛-院级", "awards": {"一等奖": 3, "二等奖": 2, "三等奖": 1}},
    "C3_SCHOOL_ACTIVITY": {"cat": "C3", "name": "校级活动参与（每次）", "per": 0.5, "sub_cap": 10, "group": "C3_SCHOOL_ACT"},
    "C3_COLLEGE_ACTIVITY": {"cat": "C3", "name": "院级活动参与（每次）", "per": 0.5, "sub_cap": 4, "group": "C3_COLLEGE_ACT"},
    "C3_CET4": {"cat": "C3", "name": "大学英语四级", "score": 10},
    "C3_CET6": {"cat": "C3", "name": "大学英语六级", "score": 10},
    "C3_CERT": {"cat": "C3", "name": "计算机二级等职业资格证书（取最高）", "score": 5, "group": "C3_CERT"},

    # C4 创新创业（上限 20）
    "C4_NATIONAL": {"cat": "C4", "name": "创新创业-国家级", "range": [15, 20]},
    "C4_PROVINCE": {"cat": "C4", "name": "创新创业-省级", "range": [10, 14]},
    "C4_CITY": {"cat": "C4", "name": "创新创业-市级", "range": [5, 9]},
    "C4_SCHOOL": {"cat": "C4", "name": "创新创业-校级", "range": [2, 4]},
    "C4_ECHUANG": {"cat": "C4", "name": "入驻 e 创空间", "range": [3, 5]},
    "C4_LICENSE": {"cat": "C4", "name": "取得营业执照", "range": [2, 3]},
}

# C1 科技竞赛分值表：类别 -> 级别 -> 奖项 -> 分
C1_COMPETITION_TABLE: Dict[str, Dict[str, Dict[str, float]]] = {
    "A": {
        "国家级": {"特等奖": 40, "一等奖": 30, "二等奖": 25, "三等奖": 20},
        "省级": {"特等奖": 25, "一等奖": 20, "二等奖": 15, "三等奖": 10},
        "市级": {"特等奖": 15, "一等奖": 12, "二等奖": 10, "三等奖": 8},
        "校级": {"一等奖": 10, "二等奖": 8, "三等奖": 6},
        "院级": {"一等奖": 8, "二等奖": 6, "三等奖": 4},
    },
    "B": {
        "国家级": {"特等奖": 35, "一等奖": 25, "二等奖": 20, "三等奖": 15},
        "省级": {"特等奖": 20, "一等奖": 15, "二等奖": 10, "三等奖": 8},
        "市级": {"特等奖": 12, "一等奖": 10, "二等奖": 8, "三等奖": 6},
        "校级": {"一等奖": 8, "二等奖": 6, "三等奖": 4},
        "院级": {"一等奖": 6, "二等奖": 4, "三等奖": 2},
    },
}
# 论文/专利/软著：按作者排序取值 [第1, 第2, 第3及以后]
C1_PAPER_TABLE: Dict[str, List[float]] = {
    "SCI/EI论文或发明专利": [40, 24, 12],
    "核心期刊或文艺作品": [20, 12, 6],
    "实用新型/外观专利/软著/普通期刊": [6, 4, 2],
}
C1_PROJECT_TABLE: Dict[str, float] = {"国家级": 20, "省级": 10, "市厅级": 8, "校级": 8}
# 团队成员按排名折算：第1名 100%、第2名 60%、第3名 30%、其后 10%
AUTHOR_RATIO = [1.0, 0.6, 0.3]
AUTHOR_RATIO_REST = 0.1


def author_ratio(order: Optional[int]) -> float:
    if not order or order <= 1:
        return 1.0
    if order <= len(AUTHOR_RATIO):
        return AUTHOR_RATIO[order - 1]
    return AUTHOR_RATIO_REST


def _r(x: float, nd: int = 4) -> float:
    return round(float(x) + 0.0, nd)


def score_rule_item(code: str, *, value: Optional[float] = None, count: Optional[float] = None,
                    award: Optional[str] = None, rank: Optional[int] = None) -> float:
    """按细则条目计算单项得分。range 条目需由审核人给定 value（校验在区间内）。"""
    rule = RULE_ITEMS.get(code)
    if rule is None:
        raise ValueError(f"未知细则条目: {code}")
    if "score" in rule:
        s = float(rule["score"])
    elif "range" in rule:
        lo, hi = rule["range"]
        if value is None:
            raise ValueError(f"{rule['name']} 需给定区间分 {lo}-{hi}")
        if not (lo <= float(value) <= hi):
            raise ValueError(f"{rule['name']} 分值 {value} 不在区间 {lo}-{hi}")
        s = float(value)
    elif "per" in rule:
        s = float(rule["per"]) * float(count or 0)
    elif "awards" in rule:
        if award not in rule["awards"]:
            raise ValueError(f"{rule['name']} 无奖项 {award}")
        s = float(rule["awards"][award])
    elif "rank_base" in rule:
        if rank:
            s = max(float(rule["participate"]), float(rule["rank_base"]) - (int(rank) - 1) * float(rule["rank_step"]))
        else:
            s = float(rule["participate"])
    else:
        s = float(value or 0)
    if "sub_cap" in rule:
        s = min(s, float(rule["sub_cap"]))
    return _r(s)


def c1_competition_score(category: str, level: str, award: str, order: Optional[int] = None) -> float:
    try:
        base = C1_COMPETITION_TABLE[category][level][award]
    except KeyError:
        raise ValueError(f"C1 竞赛分值表无此组合: {category}/{level}/{award}")
    return _r(base * author_ratio(order))


def c1_paper_score(kind: str, order: Optional[int] = None) -> float:
    vals = C1_PAPER_TABLE.get(kind)
    if vals is None:
        raise ValueError(f"C1 论文/专利类型未知: {kind}")
    idx = 0 if not order or order <= 1 else min(order, 3) - 1
    return float(vals[idx])


def c1_project_score(level: str, order: Optional[int] = None) -> float:
    if level not in C1_PROJECT_TABLE:
        raise ValueError(f"C1 项目级别未知: {level}")
    return _r(C1_PROJECT_TABLE[level] * author_ratio(order))


def aggregate_category(items: Iterable[Dict[str, Any]]) -> float:
    """items: [{score, group?}]；同 group 取最高，其余累加（未封顶）。"""
    groups: Dict[str, float] = {}
    total = 0.0
    for it in items:
        s = float(it.get("score") or 0)
        g = it.get("group")
        if g:
            groups[g] = max(groups.get(g, 0.0), s)
        else:
            total += s
    return _r(total + sum(groups.values()))


def cap(cat: str, v: float) -> float:
    v = max(0.0, float(v or 0))
    if cat in CAPS:
        v = min(v, CAPS[cat])
    return _r(v)


def compute_student(a1: float, a2: float, a3: float, b: float,
                    c1: float, c2: float, c3: float, c4: float) -> Dict[str, float]:
    """输入各分项原始值（A1 已含基础分），按细则封顶并计算加权与总分 M。"""
    A1, A2 = cap("A1", a1), cap("A2", a2)
    A3 = _r(max(0.0, float(a3 or 0)))
    A = _r(max(0.0, A1 + A2 - A3))
    B = _r(min(max(float(b or 0), B_RANGE[0]), B_RANGE[1]))
    C1, C2, C3, C4 = cap("C1", c1), cap("C2", c2), cap("C3", c3), cap("C4", c4)
    C = _r(C1 + C2 + C3 + C4)
    aw, bw, cw = A * WEIGHTS["A"], B * WEIGHTS["B"], C * WEIGHTS["C"]
    return {
        "a1": A1, "a2": A2, "a3": A3, "a_total": A, "a_weighted": _r(aw),
        "b": B, "b_weighted": _r(bw),
        "c1": C1, "c2": C2, "c3": C3, "c4": C4, "c_total": C, "c_weighted": _r(cw),
        "total": _r(aw + bw + cw),
    }


def rank_students(rows: List[Dict[str, Any]], total_key: str = "total", b_key: str = "b") -> List[Dict[str, Any]]:
    """M 降序、B 降序；二者都相同并列（竞赛排名 1,1,3）。就地写入 ranking 并返回排序结果。"""
    def key(r):
        return (round(float(r.get(total_key) or 0), 4), round(float(r.get(b_key) or 0), 4))
    ordered = sorted(rows, key=key, reverse=True)
    prev, prev_rank = None, 0
    for i, r in enumerate(ordered, 1):
        k = key(r)
        r["ranking"] = prev_rank if k == prev else i
        prev, prev_rank = k, r["ranking"]
    return ordered


def validate_result(raw: Dict[str, Any], computed: Dict[str, float], tol: float = 0.01) -> List[Dict[str, str]]:
    """返回告警列表 [{level, code, message}]。raw 为上传原值（可含 a_total/total 等人工值）。"""
    alerts: List[Dict[str, str]] = []

    def add(level, code, msg):
        alerts.append({"level": level, "code": code, "message": msg})

    for cat in ["A1", "A2", "C1", "C2", "C3", "C4"]:
        v = raw.get(cat.lower())
        if v is not None and float(v) > CAPS[cat] + 1e-9:
            add("warning", "OVER_CAP", f"{cat}={v} 超过上限 {CAPS[cat]}，已按上限计")
        if v is not None and float(v) < 0:
            add("error", "NEGATIVE", f"{cat}={v} 为负数")
    a1 = raw.get("a1")
    if a1 is not None and float(a1) < A1_BASE - 1e-9 and float(raw.get("a3") or 0) == 0:
        add("info", "A1_BELOW_BASE", f"A1={a1} 低于基础分 {A1_BASE}")
    b = raw.get("b")
    if b is None:
        add("error", "B_MISSING", "缺少学习成绩 B")
    elif not (B_RANGE[0] <= float(b) <= B_RANGE[1]):
        add("error", "B_RANGE", f"B={b} 不在 0-100")
    if raw.get("a1") is not None and float(raw.get("a1") or 0) + float(raw.get("a2") or 0) - float(raw.get("a3") or 0) < 0:
        add("info", "A_FLOOR", "A1+A2-A3 < 0，A 按 0 计")
    for k, ck in [("a_total", "a_total"), ("b_weighted", "b_weighted"), ("c_total", "c_total"), ("total", "total")]:
        if raw.get(k) is not None and abs(float(raw[k]) - computed[ck]) > tol:
            add("warning", "MISMATCH", f"{k} 人工值 {raw[k]} 与系统计算 {computed[ck]} 不一致")
    return alerts


def rules_as_dict() -> Dict[str, Any]:
    return {
        "version": RULE_VERSION, "weights": WEIGHTS, "a1_base": A1_BASE, "caps": CAPS,
        "b_range": B_RANGE, "publicity_days": PUBLICITY_DAYS,
        "formula": "M = A×20% + B×70% + C×10%；A = max(0, A1+A2-A3)；C = C1+C2+C3+C4",
        "ranking": "按 M 降序；M 相同按 B 降序；均相同并列",
        "items": RULE_ITEMS, "c1_competition": C1_COMPETITION_TABLE,
        "c1_paper": C1_PAPER_TABLE, "c1_project": C1_PROJECT_TABLE,
        "author_ratio": AUTHOR_RATIO + [AUTHOR_RATIO_REST],
    }
