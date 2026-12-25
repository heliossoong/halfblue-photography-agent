"""How the user's shooting preference changes the actions in a plan."""
from __future__ import annotations

import re

BEGINNER = "新手模式"
ADVANCED = "进阶模式"
PRO = "专业模式"
MODES = (BEGINNER, ADVANCED, PRO)
LEGACY_LEVEL = {BEGINNER: "初阶", ADVANCED: "中阶", PRO: "高阶"}
PHONE_PRESETS = ("夜景", "人像", "长曝光")

DIFFICULTY_HELP = (
    "新手模式优先用自动档。"
    "进阶模式可选半自动档（光圈优先、快门优先、程序自动）或手机预设（夜景、人像等）。"
    "专业模式可用设备支持的所有档位。先看拍摄目标，只在效果有明显收益时增加操作。"
)

def display_shooting_mode(gear) -> str:
    mode = gear.shooting_mode
    if mode in PHONE_PRESETS:
        return f"{mode}模式"
    body = gear.primary
    if body and mode in ("A", "S"):
        native = {"A": "Av", "S": "Tv"}[mode]
        if re.search(rf"\b{native}\b", body.facts.get("拍摄模式", "")):
            return native
    return mode
