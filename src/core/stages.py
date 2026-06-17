"""阶段配置 — 单一来源真相

所有与「项目阶段」相关的常量都集中在这里：
- STAGE_ORDER: 阶段顺序（澄清 → 需求 → 架构 → 最终 Prompt）
- STAGE_CONFIRMATION_MAP: artifact_type → confirmed_phase_name 映射
- ARTIFACT_LABELS: artifact_type → 中文显示标签
- STAGE_PROMPTS: artifact_type -> (产生活跃句, 引导 LLM 下一步做什么的指令)

★ 加新阶段（如 design_doc）时只改这一个文件：
1. STAGE_ORDER 末尾追加
2. STAGE_CONFIRMATION_MAP 加键值对
3. ARTIFACT_LABELS 加中文标签
4. STAGE_PROMPTS 加 (产生活跃句, 引导句) 元组
"""
from __future__ import annotations

STAGE_ORDER = ["requirements", "architecture", "final_prompt"]

# artifact_type → confirmed_phase_name
STAGE_CONFIRMATION_MAP = {
    "requirements": "requirements",
    "architecture": "architecture",
    "final_prompt": "final_prompt",
}

# artifact_type → 中文显示标签（前端 + LLM 上下文都用）
ARTIFACT_LABELS = {
    "requirements": "需求分析",
    "architecture": "架构设计",
    "final_prompt": "项目 Prompt",
}

STAGE_PROMPTS = {
    "requirements": {
        "active_phrase": "进行需求分析",
        "next_action": (
            "在对话流中直接输出完整的需求分析 Markdown，"
            "然后用 ask_user 请用户确认需求。"
        ),
    },
    "architecture": {
        "active_phrase": "进行架构设计",
        "next_action": (
            "在对话流中直接输出完整的架构设计 Markdown，"
            "然后用 ask_user 请用户确认架构。"
        ),
    },
    "final_prompt": {
        "active_phrase": "整合最终 Prompt",
        "next_action": "调用 generate_final_prompt() 生成最终项目 Prompt。**只调一次**，完成后结束本轮。",
    },
}


def build_dynamic_workflow_prompt(state) -> str:
    """根据 state 动态生成当前阶段的工作流指令

    核心思路：不再告诉 LLM「按 1-7 步执行」，而是告诉 LLM「你现在该做第 X 步」。
    - 上一个阶段已 confirmed → 当前应该做的下一阶段
    - 当前阶段已有 artifact 但未 confirmed → 等用户确认，不要重复保存
    - 全部完成 → 结束
    """
    artifacts = state.artifacts or {}
    confirmed = set(state.confirmed_phases or [])

    current_stage = None
    for stage in STAGE_ORDER:
        if stage not in confirmed:
            current_stage = stage
            break

    if current_stage is None:
        return "✅ 所有阶段已完成。请回复用户告知项目已结束，**不要再调用任何工具**。"

    cfg = STAGE_PROMPTS[current_stage]
    label = ARTIFACT_LABELS[current_stage]

    # 当前阶段的 artifact 是否已写入但未确认（典型"等用户确认"状态）
    has_artifact = bool(artifacts.get(current_stage))

    lines = [
        f"## 当前阶段：{label}",
        f"你现在正在 **{cfg['active_phrase']}**。",
        "",
    ]

    if has_artifact:
        # artifact 已存但用户未确认 → 等用户回复
        lines.extend([
            f"本阶段的 {label} 已经在上文输出并保存，**不要再重新输出**、**不要重复调 update_artifact**。",
            "你应该等用户确认。如果用户在对话里给了反馈，直接根据反馈调整并调 update_artifact 覆盖更新。",
        ])
    else:
        # artifact 还没存 → LLM 该流式输出
        lines.extend([
            f"请用 Markdown 流式输出完整的{label}，最后一步：",
            f"> {cfg['next_action']}",
        ])

    # 下一阶段预告（让 LLM 知道大方向）
    idx = STAGE_ORDER.index(current_stage)
    if idx + 1 < len(STAGE_ORDER):
        next_stage = STAGE_ORDER[idx + 1]
        next_label = ARTIFACT_LABELS[next_stage]
        lines.append("")
        lines.append(f"完成后下一步将进入：**{next_label}**。")
    else:
        lines.append("")
        lines.append("完成后整个工作流结束。")

    return "\n".join(lines)

