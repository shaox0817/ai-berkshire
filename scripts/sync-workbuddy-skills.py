#!/usr/bin/env python3
"""Generate WorkBuddy skills from AI Berkshire Claude command files.

Source of truth: `skills/*.md` (same canonical source used by
`sync-codex-skills.py`). Codex-only hand-written packages that have no
`skills/*.md` source are adapted from `codex-skills/`, mirroring the
convention documented in AGENTS.md.

Target: `.workbuddy/skills/<name>/SKILL.md` by default (project-level WorkBuddy
skills). Use `--dest` to install elsewhere, e.g. `~/.workbuddy/skills` for
user-level skills available across all projects.

Usage:
    python3 scripts/sync-workbuddy-skills.py
    python3 scripts/sync-workbuddy-skills.py --check
    python3 scripts/sync-workbuddy-skills.py --dest ~/.workbuddy/skills
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLAUDE_SKILLS = ROOT / "skills"
CODEX_SKILLS = ROOT / "codex-skills"
DEFAULT_DEST = ROOT / ".workbuddy" / "skills"

# Codex-only hand-written packages: no same-named `skills/*.md` source exists.
CODEX_ONLY_SOURCES = ["investment-memo-craft"]

# WorkBuddy has no `$ARGUMENTS` substitution; inline the placeholder meaning.
ARG_PLACEHOLDER = "【本次请求的标的／行业／主题】"

# Trigger-oriented descriptions. WorkBuddy picks a skill by its `description`,
# so each one must say what the skill does AND when to use it.
DESCRIPTIONS: dict[str, str] = {
    "bottleneck-hunter": (
        "AI Berkshire 投研 skill：供应链瓶颈猎手。当用户要围绕某个超级趋势（如 AI 算力、"
        "能源转型、先进制造）扫描全球产业链的瓶颈环节、寻找卡脖子环节的套利机会时使用。"
    ),
    "deep-company-series": (
        "AI Berkshire 投研 skill：看懂XX公司深度长文系列。当用户要为某家上市公司撰写"
        "《看懂XX公司》系列深度长文（3-8 篇，用于公众号/视频号公开发布），或需要按严格"
        "事实核查标准改写既有财经长文时使用。"
    ),
    "dyp-ask": (
        "AI Berkshire 投研 skill：段永平问答。当用户希望以段永平（大道至简/大道行思）的"
        "思维方式回答投资、生意或人生问题，需要角色扮演段永平本人作答时使用。"
    ),
    "earnings-review": (
        "AI Berkshire 投研 skill：财报精读。当用户要精读某家公司的财报/季报等一手资料、"
        "核查关键科目、做业绩超预期或不及预期归因时使用。"
    ),
    "earnings-team": (
        "AI Berkshire 投研 skill：财报精读团队。当用户要以多角色团队方式解读财报并产出"
        "可直接发布的公众号文章时使用（多位大师并行解读 + 编辑润色 + 读者评审把关）。"
    ),
    "era-alpha": (
        "AI Berkshire 投研 skill：时代α捕手。当用户要识别某个高增长行业/方向中真正有定价权、"
        "有壁垒、能持续跑赢同行的 α 企业，并按「建立认知地图→自问核心问题→全方位验证→"
        "持有到拐点」四步法给出介入与退出纪律时使用。"
    ),
    "financial-data": (
        "AI Berkshire 投研 skill：财务数据获取与交叉验证规范。当研究涉及企业财务数据、"
        "需要执行双源交叉验证、误差标记与来源等级规范时使用。所有财务数据类研究的强制前置规范。"
    ),
    "income-investment": (
        "AI Berkshire 投研 skill：收益型投资分析。当用户分析分红型/收益型标的的分配可持续性、"
        "股息率、覆盖率、派息政策与分红增长机会时使用。"
    ),
    "industry-funnel": (
        "AI Berkshire 投研 skill：行业漏斗筛选。当用户要从全市场逐层筛选某个行业、"
        "最终精选出 3 家终选标的时使用（漏斗式价值投资精选流程）。"
    ),
    "industry-research": (
        "AI Berkshire 投研 skill：行业投资研究。当用户要对某个行业做系统化产业链投资研究时使用"
        "（产业链全景扫描 + 大师框架下的个股分析）。"
    ),
    "investment-checklist": (
        "AI Berkshire 投研 skill：巴菲特价值投资买入前 Checklist。当用户在买入前需要逐项"
        "核验巴菲特式价值投资检查清单时使用。"
    ),
    "investment-research": (
        "AI Berkshire 投研 skill：投资研究综合分析框架。当用户要对某个标的做系统化投资研究分析、"
        "需要巴菲特-芒格-段永平-李录多视角综合判断时使用。"
    ),
    "investment-team": (
        "AI Berkshire 投研 skill：投研团队多角色并行分析。当用户要以真正的多 Agent 并行"
        "研究团队形式完成一份完整投研分析（多角色分工协作）时使用。"
    ),
    "management-deep-dive": (
        "AI Berkshire 投研 skill：管理层纵深研究。当用户要深入研究某公司管理层的诚信、能力、"
        "资本配置记录与激励结构时使用（买股票就是买人）。"
    ),
    "news-pulse": (
        "AI Berkshire 投研 skill：公司新闻脉搏。当某只股票出现股价异动、用户想快速归因"
        "「为什么涨/跌」并梳理最新公司事件、监管政策、行业对手与市场情绪时使用。"
        "这是情报快速响应而非深度投研。"
    ),
    "portfolio-review": (
        "AI Berkshire 投研 skill：组合管理。当用户要审视与优化自己的投资组合（持仓结构、"
        "集中度、再平衡、换股取舍），从「研究公司」转向「管理组合」时使用。"
    ),
    "private-company-research": (
        "AI Berkshire 投研 skill：未上市公司研究。当用户要研究无法从公开财报获取数据的"
        "未上市公司（如蚂蚁集团、小红书、SpaceX、Stripe）时使用，多 Agent 并行深度研究框架。"
    ),
    "quality-screen": (
        "AI Berkshire 投研 skill：去劣筛选。当用户想快速排除非一流公司、或对某个行业/指数"
        "成分股批量做去劣筛选时使用（7 条硬指标 + 豁免规则，宁可漏网不可误杀）。"
    ),
    "thesis-drift": (
        "AI Berkshire 投研 skill：投资论文漂移检测。当用户要检验持仓标的的投资论文是否发生漂移、"
        "区分「事实变化」与「措辞变化」时使用。"
    ),
    "thesis-tracker": (
        "AI Berkshire 投研 skill：投资论文追踪。当用户需要在买入后持续追踪投资论文、"
        "执行买入后纪律系统（跟踪指标、触发条件复核、论文状态更新）时使用。"
    ),
    "wechat-article": (
        "AI Berkshire 投研 skill：微信公众号文章。当用户要产出一篇可直接发布的微信公众号"
        "深度文章时使用（作者-编辑-读者三 Agent 协作）。"
    ),
    "investment-memo-craft": (
        "AI Berkshire 投研 skill：研究报告写作与排版规范。当要创建、改写、修订或审阅"
        "公司/行业/基金研究报告时使用，尤其适用于需要财务严谨性、商业机制可读性、"
        "逆向思考、估值到行动的指引、投资者分类建议与克制排版的长文 Markdown 研报。"
    ),
}

ADAPTER_NOTE = """## WorkBuddy adapter note

本 skill 由 `skills/{source}` 生成，Claude Code / Codex / WorkBuddy 共用同一份 canonical workflow。

- 源文件中的 `$ARGUMENTS` 指用户本次请求里提到的标的、行业或主题；本文已内联为「本次请求的标的／行业／主题」。
- 源文件若提到 Task / Agent / WebSearch / Bash / Read / Write 等工具，在 WorkBuddy 中使用对应能力：多 Agent 场景用 Agent 工具，联网检索用 WebSearch / WebFetch，本地命令用 Bash，文件读写用 Read / Write / Edit。
- 使用本仓库 `tools/` 下的共享工具。优先在仓库根目录以 `python3 tools/financial_rigor.py ...` 形式运行；若当前工作目录不在仓库内，先定位实际 checkout 路径，不要假设固定的用户主目录路径。
- 开始研究前先运行 `date` 确认当天日期，以此作为「最新」数据（价格、市值、最新披露）的基准，并在报告开头标注数据截止日。不要用训练数据推测当前日期。
- 遵守 `AGENTS.md` 的研究质量规则：财务数据交叉验证、估值与计算使用精确算术工具、明确标注低置信结论与来源缺口。
- 本 skill 仅供学习与研究使用，不构成投资建议。
"""

CODEX_ONLY_NOTE = """## WorkBuddy adapter note

本 skill 由手写的 Codex 专用包 `codex-skills/investment-memo-craft/SKILL.md` 适配而来，WorkBuddy 与 Codex 共用同一份写作与排版规范。

- 使用本仓库 `tools/` 下的共享工具。优先在仓库根目录以 `python3 tools/financial_rigor.py ...` 形式运行；若当前工作目录不在仓库内，先定位实际 checkout 路径，不要假设固定的用户主目录路径。
- 开始研究前先运行 `date` 确认当天日期，并在报告开头标注数据截止日。
- 遵守 `AGENTS.md` 的研究质量规则，并在把报告视为可发布前运行 `python3 tools/report_audit.py ...`。
- 本 skill 仅供学习与研究使用，不构成投资建议。
"""

CODEX_ONLY_REPLACEMENTS = [
    (
        "Turn investment research into a decision-ready Codex research report.",
        "Turn investment research into a decision-ready research report.",
    ),
    (
        "This is a Codex-only hand-written skill kept under `codex-skills/` for simple "
        "installation. Do not add a same-named `skills/investment-memo-craft.md` source "
        "unless intentionally adopting this workflow for Claude Code too.",
        "本 skill 源文件为 `codex-skills/investment-memo-craft/SKILL.md`（手写的 Codex 专用包）。"
        "不要新增同名的 `skills/investment-memo-craft.md`，除非有意把该工作流也纳入 Claude Code。",
    ),
]


def split_frontmatter(text: str) -> tuple[str | None, str]:
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text
    return text[4:end], text[end + 5 :].lstrip("\n")


def extra_frontmatter_keys(existing: str | None) -> str:
    """Keep source frontmatter keys other than name/description/agent_created."""
    if not existing:
        return ""
    drop = {"name", "description", "agent_created"}
    kept: list[str] = []
    keeping = False
    for line in existing.splitlines():
        key_match = re.match(r"^([A-Za-z_][\w-]*):", line)
        if key_match:
            keeping = key_match.group(1) not in drop
        elif line.strip() and not line.startswith((" ", "\t")):
            keeping = False
        if keeping:
            kept.append(line)
    return "\n".join(kept).rstrip()


def yaml_quote(value: str) -> str:
    value = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{value}"'


def frontmatter(name: str, description: str, existing: str | None) -> str:
    lines = [f"name: {name}", f"description: {yaml_quote(description)}"]
    extras = extra_frontmatter_keys(existing)
    if extras:
        lines.append(extras)
    lines.append("agent_created: true")
    return "---\n" + "\n".join(lines) + "\n---\n\n"


def first_heading(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def description_for(name: str, source_name: str, body: str) -> str:
    if name in DESCRIPTIONS:
        return DESCRIPTIONS[name]
    title = first_heading(body, name)
    return (
        f"AI Berkshire 投研 skill：{title}。"
        f"源文件 `skills/{source_name}`，在需要执行该工作流时使用。"
    )


def normalize_body(body: str) -> str:
    return body.replace("$ARGUMENTS", ARG_PLACEHOLDER).rstrip() + "\n"


def render_from_claude(source: Path) -> tuple[str, str]:
    name = source.stem
    text = source.read_text(encoding="utf-8")
    existing, body = split_frontmatter(text)
    body = normalize_body(body)
    content = (
        frontmatter(name, description_for(name, source.name, body), existing)
        + ADAPTER_NOTE.format(source=source.name)
        + "\n"
        + body
    )
    return name, content


def render_codex_only(source_dir: Path) -> tuple[str, str]:
    name = source_dir.name
    text = (source_dir / "SKILL.md").read_text(encoding="utf-8")
    existing, body = split_frontmatter(text)
    for old, new in CODEX_ONLY_REPLACEMENTS:
        body = body.replace(old, new)
    body = normalize_body(body)
    content = (
        frontmatter(name, description_for(name, f"{name}.md", body), existing)
        + CODEX_ONLY_NOTE
        + "\n"
        + body
    )
    return name, content


def build_skills() -> dict[str, str]:
    skills: dict[str, str] = {}
    for source in sorted(CLAUDE_SKILLS.glob("*.md")):
        name, content = render_from_claude(source)
        skills[name] = content
    for name in CODEX_ONLY_SOURCES:
        source_dir = CODEX_SKILLS / name
        if not source_dir.is_dir():
            raise SystemExit(f"Missing Codex-only source package: {source_dir}")
        generated_name, content = render_codex_only(source_dir)
        skills[generated_name] = content
    return skills


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify generated skills are current without writing files.",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=DEFAULT_DEST,
        help=f"Install target directory (default: {DEFAULT_DEST}).",
    )
    args = parser.parse_args()

    dest = args.dest.expanduser()
    if not dest.is_absolute():
        dest = (ROOT / dest).resolve()

    skills = build_skills()

    if args.check:
        stale: list[str] = []
        for name, content in sorted(skills.items()):
            target = dest / name / "SKILL.md"
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                stale.append(str(target))
        if stale:
            print("WorkBuddy skills are out of date:")
            for path in stale:
                print(f"  {path}")
            raise SystemExit(1)
        print(f"Checked {len(skills)} WorkBuddy skills in {dest}")
        return

    if not dest.exists() and dest == DEFAULT_DEST:
        dest.mkdir(parents=True, exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)

    for name, content in sorted(skills.items()):
        target_dir = dest / name
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "SKILL.md").write_text(content, encoding="utf-8")

    print(f"Generated {len(skills)} WorkBuddy skills in {dest}")
    print("Restart WorkBuddy (or reload the session) to pick up new skills.")


if __name__ == "__main__":
    main()
