"""Only named actions may be dispatched. Planner registration is opt-in."""

import re

PLANNERS = {}
ACTIONS = {
    "check",
    "repair",
    "bronze",
    "stone",
    "smooth",
    "focus",
    "scene",
    "history",
    "generate",
    "material",
}


def register_planner(name, callback):
    if name not in ("LOCAL", "CLOUD") or not callable(callback):
        raise ValueError("Unknown planner")
    PLANNERS[name] = callback


def resolve(text, engine="RULES"):
    text = text.strip().lower()
    if not text or re.search(
        r"删除|清空|移除|覆盖|替换|上传|支付|运行脚本|执行代码|不要|取消|禁止|不修|delete|overwrite|exec|python",
        text,
    ):
        raise ValueError("不执行删除、覆盖、脚本或含否定的指令")
    if engine != "RULES":
        if engine not in PLANNERS:
            raise ValueError("该大模型适配器尚未配置，请使用本地规则")
        result = PLANNERS[engine](text)
        if not isinstance(result, str) or result not in ACTIONS:
            raise ValueError("指令超出允许范围")
        return result
    rules = [
        ("repair", r"修复|补面|修补|补洞|repair"),
        ("check", r"检查|检测|分析选中|评估|inspect"),
        ("bronze", r"青铜|古铜|bronze"),
        ("stone", r"石材|石灰岩|大理石|stone"),
        ("smooth", r"平滑|柔化|smooth"),
        ("focus", r"聚焦|居中查看|focus"),
        ("scene", r"场景|有哪些物体|scene"),
        ("history", r"历史|history"),
        ("generate", r"生成|建模|generate"),
        ("material", r"材质预览|查看材质"),
    ]
    hits = [action for action, pattern in rules if re.search(pattern, text)]
    if len(hits) != 1:
        raise ValueError("请每次指定一个动作，如「检测选中模型」")
    return hits[0]
