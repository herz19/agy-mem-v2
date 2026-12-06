"""Core inventory, token estimation, and toggle logic for Antigravity Skill Switchboard."""
from __future__ import annotations

import datetime
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

from agy_mem.switchboard import guides_data

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,127}$")
RECENT_WINDOW_SECONDS = 48 * 3600

PAIRED_RULES: dict[str, str] = {
    "ponytail-pruner": "ponytail.md",
    "senior-audit": "senior-skills.md",
    "quick-arena": "quick-arena.md",
    "graphify": "graphify.md",
    "headroom": "headroom.md",
    "task-observer": "task-observer.md",
}

CORE_IDS: frozenset[str] = frozenset({
    "arena",
    "claude-mem",
    "ponytail-pruner",
    "senior-audit",
    "quick-arena",
    "graphify",
    "headroom",
    "task-observer",
    "github-private-only",
    "find-skills",
    "skill-orchestrator",
    "agy-mem",
})

ARABIC_TITLES: dict[str, tuple[str, str]] = {
    "arena": (
        "بطولة التحكيم الكاملة — Arena (24 استراتيجية)",
        "تصفية 24 استراتيجية عبر 6 محاور (24 -> 8 -> 3 -> 1) بأمر /arena أو /arena <عدد> وإخراج الحل الفائز كـ diff",
    ),
    "agent-skills": ("حزمة هندسة البرمجيات (Addy Osmani)", "تضم 26 مهارة تطوير واختبار وجودة وأمان + 5 وكلاء فرعيين + 10 أوامر"),
    "ruflo-pack": ("حزمة سرب الوكلاء Ruflo / Claude Flow", "تضم مهارة ruflo + 40 مهارة فرعية + 86 وكيلاً + خادم MCP بـ 394 أداة"),
    "vercel-plugin": ("إضافة Vercel الرسمية (Skills + MCP)", "تضم 40 مهارة لـ Next.js وAI SDK وVercel + 3 وكلاء + خادم Vercel MCP"),
    "gdocs": ("إضافة مستندات Google Docs", "قراءة وإنشاء وتعديل وتنسيق ومشاركة مستندات Google Docs مباشرة"),
    "gsheets": ("إضافة جداول Google Sheets", "قراءة وكتابة وتنسيق وتحليل جداول Google Sheets والرسوم البيانية"),
    "gemini-api": ("إضافة Gemini API الرسمية", "بناء تطبيقات وتدفقات Gemini Interactions وLive API وGenie 4"),
    "claude-mem": ("ذاكرة Antigravity الدائمة (Antigravity Mem)", "تذكّر قرارات وأعطال ومحادثات Antigravity تلقائياً عبر جميع أجهزتك بدون Claude Code"),
    "github-private-only": ("حماية خصوصية مستودعات GitHub", "إجبار إنشاء ورفع المستودعات كـ Private فقط ومنع النشر العام"),
    "mistake-guard": ("حارس الأخطاء والمراجعة الأسبوعية (Mistake Guard)", "تطبيق 6 حواجز وقائية دائمة وفحص ميزانية الأخطاء وتضخم المهارات أسبوعياً"),
    "gas-sheets-engineering": ("هندسة Google Apps Script وSheets", "بناء وتدقيق أتمتة Sheets وForms وBOQ وتقارير الواتساب دون أخطاء DataValidation"),
    "device-net-ops": ("عمليات الأجهزة والشبكات (Windows / Android / Router)", "فحص وضبط آمن لإعدادات ويندوز وADB والراوتر مع خطط تراجع مسبقة"),
    "humanizer": ("تطبيع الصياغة والأسلوب (Humanizer)", "تنقية النصوص والتقارير العربية والإنجليزية من عبارات الذكاء الاصطناعي النمطية"),
    "google-skills": ("كتالوج مهارات جوجل الرسمية (Google Skills)", "مهارة موحّدة تفتح 219 مهارة رسمية لـ Google Cloud وFirebase وAds وWorkspace"),
    "agent-reach": ("قراءة منصات الويب والتواصل (Agent Reach)", "مهارة موحّدة للقراءة والبحث عبر 14 منصة (YouTube، X، Reddit، GitHub...)"),
    "reverse-engineer-anything": ("الهندسة العكسية الشاملة (REA)", "تحليل وهندسة عكسية للبرامج وتطبيقات الويب والأندرويد والفيرموير"),
    "craft-anything": ("تحليل وإعادة بناء البرامج (Craft Anything)", "فحص البرامج والتطبيقات المبنية (EXE/APK/Electron/WASM/Web) بالوثائق والأدلة عبر Rust"),
    "ponytail-pruner": ("تقليص السياق والتعديلات الدقيقة (Ponytail)", "فرض الاختصار وتعديلات Unified Diff المباشرة وتوفير التوكنز"),
    "senior-audit": ("مدقق معايير البرمجة الـ 24 (Senior Audit)", "تطبيق TDD وفحص الحدود والأمان وتشغيل senior_auditor.py"),
    "quick-arena": ("التحكيم السريع متعدد المسارات (Quick Arena)", "مقارنة 3 استراتيجيات (البساطة/الأداء/التحمل) للمشاكل الحرجة وأمر /arena"),
    "graphify": ("خريطة الكود المعرفية (Graphify)", "بناء رسم بياني هيكلي للمشاريع (graphify-out/) ومخططات Graph Delta"),
    "headroom": ("ضغط النواتج الكبيرة (Headroom AI)", "ضغط اللوقات وملفات JSON الضخمة (>200 سطر) مع إمكانية الاسترجاع"),
    "task-observer": ("مراقب تطوير المهارات (Task Observer)", "رصد التصحيحات والأنماط المتكررة لاقتراح تحسين المهارات بموافقتك"),
    "stryker": ("اختبار الطفرات البرمجية (StrykerJS)", "قياس كفاءة اختبارات JS/TS بحقن أخطاء مقصودة وكشف الاختبارات الضعيفة"),
    "mobile-mcp": ("أتمتة واختبار تطبيقات الجوال (Mobile MCP)", "التحكم واختبار أجهزة ومحاكيات Android وiOS عبر MCP"),
    "adapt-gemini-plan": ("مراجعة وتكييف خطط Gemini", "تدقيق خطط Gemini الخارجية على الكود الفعلي وتعديلها قبل التنفيذ"),
    "gemini-plan-exec-review": ("سير عمل التخطيط والتنفيذ والمراجعة (3 وكلاء)", "تخطيط Gemini ← تنفيذ Antigravity ← مراجعة Gemini حتى 3 جولات"),
    "opencode-master": ("المشرف على OpenCode (عزل كامل)", "تفويض المهام لـ OpenCode ومراجعة التعديلات وإصلاح الأخطاء بدون مشاركة محادثات"),
    "find-skills": ("الباحث عن المهارات (Find Skills)", "البحث في فهرس skills.sh وتثبيت مهارات جديدة عند الطلب"),
    "skill-orchestrator": (
        "منسّق المهارات التلقائي (Skill Orchestrator)",
        "تفعيل المهارات الثانوية عند الحاجة فقط وتعطيل غير المستخدم منها بعد الجلسة مع حماية النواة",
    ),
    "pdf": ("معالجة ملفات PDF", "قراءة الجداول ودمج وتقسيم وتدوير وتعبئة نماذج PDF"),
    "pdf-ocr-extraction": ("استخراج النصوص بالمسح الضوئي (PDF OCR)", "تحويل ملفات PDF الممسوحة ضوئياً إلى نصوص قابلة للقراءة"),
    "docx": ("معالجة مستندات Word (DOCX)", "إنشاء وقراءة وتعديل التقارير والمستندات بصيغة .docx و.dotx"),
    "xlsx": ("معالجة جداول Excel (XLSX)", "قراءة وتنسيق وبناء وتصحيح المعادلات في جداول البيانات"),
    "markitdown": ("محوّل المستندات والروابط إلى Markdown (MarkItDown)", "تحويل PDF/Office/صور/صوت/HTML/YouTube وروابط URI إلى Markdown منظّم"),
    "anatomy": ("الرسوم التفاعلية الأيزومترية (Anatomy)", "بناء رسوم SVG أيزومترية تفاعلية وشروحات تقنية مع WebGL وتصدير PDF"),
    "deploy-to-vercel": ("النشر السريع على Vercel", "نشر المواقع والتطبيقات على Vercel وإنشاء روابط المعاينة والإنتاج"),
    "frontend-design": ("تصميم الواجهات المتقنة (Frontend Design)", "توجيه التصميم البصري والخطوط والهوية الاحترافية للواجهات بعيداً عن القوالب النمطية"),
    "playwright-testing": ("اختبارات E2E بـ Playwright", "بناء اختبارات نهاية لنهاية عبر المتصفحات مع Page Objects وCI/CD"),
    "svg-animation": ("تحريك رسوم SVG (SVG Animation)", "رسم المسارات والتحويل الشكلي والحركة على المسار عبر CSS وSMIL وGSAP"),
    "threejs-animation": ("تحريك Three.js (Animation)", "تحريك الإطارات المفتاحية والهياكل العظمية ودمج المقاطع في WebGL/WebGPU"),
    "threejs-fundamentals": ("أساسيات Three.js (Scene & Camera)", "إعداد المشهد والكاميرا والمُصيّر وحلقة الحركة والتحويلات في Three.js"),
    "threejs-geometry": ("هندسة Three.js (Geometry & Instancing)", "بناء الأشكال والنصوص ثلاثية الأبعاد والـ BufferGeometry والـ InstancedMesh"),
    "threejs-interaction": ("تفاعل Three.js (Raycasting & Controls)", "التقاط النقرات بالـ Raycasting وضبط الكاميرا والسحب وGizmos في 3D"),
    "threejs-lighting": ("إضاءة Three.js (Lighting & Shadows)", "أنواع الإضاءة والظلال وخرائط HDR والـ Light Probes وأداء الإضاءة"),
    "threejs-materials": ("خامات Three.js (PBR & TSL Materials)", "تخصيص خامات PBR وToon وBlending والنسخ المكافئة في WebGPU/TSL"),
    "vitest": ("اختبارات الوحدة السريعة (Vitest)", "كتابة اختبارات الوحدة والـ Mocking والتغطية والـ Fixtures لبيئة Vite"),
    "web-design-guidelines": ("تدقيق جودة واجهات الويب (UI/UX Audit)", "مراجعة الواجهات وإمكانية الوصول وتجربة المستخدم وفق إرشادات Web Interface"),
    "zod": ("التحقق من المخططات بـ Zod", "بناء مخططات z.object والتحقق الآمن safeParse واستنتاج الأنواع z.infer"),
    "builtin-pack": ("المهارات المدمجة في Antigravity", "حزمة مهارات النظام الافتراضية (Swarm، Plugin، Workflows، UI، Automation)"),
}

MCP_ARABIC_TITLES: dict[str, tuple[str, str]] = {
    "claude-mem": (
        "خادم MCP لذاكرة Antigravity (Antigravity Mem)",
        "خادم أدوات حفظ واسترجاع ذاكرة Antigravity ومزامنتها عبر الأجهزة (بدون Claude Code)",
    ),
    "rea": (
        "خادم MCP للهندسة العكسية (REA)",
        "خادم تحليل البرامج وتطبيقات الويب والأندرويد والفيرموير — أضخم مستهلك أدوات",
    ),
    "mobile-mcp": (
        "خادم MCP لأتمتة الجوال (Mobile MCP)",
        "خادم التحكم واختبار أجهزة ومحاكيات Android وiOS",
    ),
    "headroom": (
        "خادم MCP لضغط السياق (Headroom)",
        "خادم ضغط واسترجاع المخرجات واللوقات الكبيرة عبر MCP",
    ),
    "claude-flow": (
        "خادم MCP لنظام Ruflo / Claude Flow",
        "خادم تنسيق السرب والوكلاء والذاكرة المتجهة",
    ),
    "craft-anything": (
        "خادم MCP لـ Craft Anything (Rust Engine)",
        "خادم التحليل العكسي وبناء المشاريع بـ 30 أداة نواة (تتوسع بالطلب عبر list_toolsets حتى ~320 أداة)",
    ),
    "markitdown": (
        "خادم MCP لـ MarkItDown (تحويل المستندات)",
        "خادم خفيف بأداة واحدة convert_to_markdown(uri) لتحويل الملفات والروابط إلى Markdown",
    ),
}

RULE_ARABIC_TITLES: dict[str, tuple[str, str]] = {
    "global-agents": (
        "القاعدة الأم للنظام (AGENTS.md)",
        "التعليمات العالمية الإلزامية لكل المحادثات (البداية المباشرة، الذاكرة، Graph Delta، والجودة)",
    ),
    "graphify": (
        "قاعدة خرائط الكود الدائمة (graphify.md)",
        "بناء واستعلام وتحديث خرائط المعرفة graphify-out/ في مشاريع الكود قبل البحث اليدوي",
    ),
    "ponytail": (
        "قاعدة الاختصار وتقليص السياق (ponytail.md)",
        "تطبيق صيغة Unified Diff وسقف الجمل التوضيحية تلقائياً في كل محادثة",
    ),
    "senior-skills": (
        "قاعدة معايير البرمجة الـ 24 (senior-skills.md)",
        "فرض بروتوكول المطور الأول (TDD، فحص الحدود، لا أخطاء صامتة، وsenior_auditor) دائماً",
    ),
    "quick-arena": (
        "قاعدة التحكيم السريع (quick-arena.md)",
        "تشغيل مقارنة من 3 مسارات تلقائياً عند وجود تزامن أو قرار معماري حساس",
    ),
    "private-repos": (
        "قاعدة خصوصية GitHub القديمة (private-repos.md)",
        "نسخة قديمة مستقلة لفرض Private — مغطّاة حالياً عبر plugin:github-private-only",
    ),
    "skill-orchestrator": (
        "قاعدة منسّق المهارات القديمة (skill-orchestrator.md)",
        "توجيه تلقائي قديم لتفعيل المهارات عبر orchestrator_core.py في كل جلسة",
    ),
    "task-observer": (
        "قاعدة رصد التصحيحات (task-observer.md)",
        "رصد التصحيحات المتكررة واقتراح تحديث المهارات — مغطّاة حالياً عبر mistake-guard",
    ),
    "headroom": (
        "قاعدة ضغط المخرجات الكبيرة (headroom.md)",
        "ضغط المخرجات >200 سطر عبر mcp:headroom عند توفر الخادم",
    ),
}


def validate_kind(kind: str) -> str:
    """Validate supported toggle target kinds."""
    if kind not in {"skill", "plugin", "mcp", "rule"}:
        raise ValueError(f"Unsupported item kind: {kind!r}")
    return kind


def validate_item_id(item_id: str) -> str:
    """Validate skill or plugin identifier against traversal or injection."""
    if not isinstance(item_id, str) or not SAFE_ID_RE.fullmatch(item_id) or ".." in item_id:
        raise ValueError(f"Invalid item identifier: {item_id!r}")
    if "/" in item_id or "\\" in item_id:
        raise ValueError(f"Path separators are not allowed in identifier: {item_id!r}")
    return item_id


def _ensure_contained(base_dir: Path, target_dir: Path) -> Path:
    if target_dir.name in ("", ".", "..") or ".." in target_dir.parts:
        raise ValueError(f"Path escapes allowed directory: {target_dir}")
    resolved_base = base_dir.resolve()
    is_link = target_dir.is_symlink() or (
        callable(getattr(target_dir, "is_junction", None)) and target_dir.is_junction()
    )
    if is_link:
        resolved_parent = target_dir.parent.resolve()
        if not resolved_parent.is_relative_to(resolved_base):
            raise ValueError(f"Path escapes allowed directory: {target_dir}")
        return resolved_parent / target_dir.name
    resolved_target = target_dir.resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise ValueError(f"Path escapes allowed directory: {target_dir}")
    return resolved_target


def _parse_frontmatter(skill_md: Path) -> tuple[str, str, int]:
    """Extract name, description, and frontmatter byte size from SKILL.md."""
    if not skill_md.is_file():
        return skill_md.parent.name, "", 0
    txt = skill_md.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\s*\n(.*?)\n---", txt, re.S)
    if not m:
        return skill_md.parent.name, "", len(skill_md.parent.name.encode("utf-8"))
    fm = m.group(1)
    fm_bytes = len(fm.encode("utf-8"))
    nm = re.search(r"^name:\s*(.+)$", fm, re.M)
    name = nm.group(1).strip().strip("\"'") if nm else skill_md.parent.name

    desc_lines: list[str] = []
    in_desc = False
    for line in fm.splitlines():
        if re.match(r"^description:\s*", line):
            rest = re.sub(r"^description:\s*", "", line).strip()
            if rest in (">-", ">", "|", "|-"):
                in_desc = True
            else:
                desc_lines.append(rest.strip("\"'"))
                in_desc = True
        elif in_desc:
            if re.match(r"^[A-Za-z0-9_-]+:\s*", line):
                break
            desc_lines.append(line.strip())
    desc = " ".join(x for x in desc_lines if x).strip()
    return name, desc, fm_bytes


def _read_json_safe(path: Path) -> dict[str, Any]:
    """Read a JSON file into a dict; raise ValueError if unreadable or malformed."""
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _read_config_plugin_overrides(gemini_root: Path) -> dict[str, bool]:
    """Read read-only UI overrides from ~/.gemini/config/config.json."""
    cfg_path = gemini_root / "config" / "config.json"
    if not cfg_path.is_file():
        return {}
    data = _read_json_safe(cfg_path)
    plugins = data.get("plugins")
    if not isinstance(plugins, dict):
        return {}
    overrides: dict[str, bool] = {}
    for k, v in plugins.items():
        if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("enabled"), bool):
            overrides[k] = v["enabled"]
    return overrides


def _extract_wrapper_children(gemini_root: Path, skill_dir: Path) -> tuple[int, list[str], int]:
    """Return (sub_count, sub_names, extra_mcp_tools) for mega-wrapper skills."""
    name = skill_dir.name
    if name == "google-skills":
        cat = skill_dir / "references" / "catalog.md"
        if cat.is_file():
            txt = cat.read_text(encoding="utf-8", errors="replace")
            names = re.findall(r"^- \*\*([^\*]+)\*\* — ", txt, re.M)
            tot_m = re.search(r"^Total skills:\s*(\d+)", txt, re.M)
            cnt = int(tot_m.group(1)) if tot_m else len(names)
            return cnt, names, 0
    elif name == "ruflo":
        cat = skill_dir / "references" / "catalog.md"
        sub_names: list[str] = []
        if cat.is_file():
            txt = cat.read_text(encoding="utf-8", errors="replace")
            sub_names = re.findall(r"^- \*\*([^\*]+)\*\* — ", txt, re.M)
        cf_dir = gemini_root / "antigravity" / "mcp" / "claude-flow"
        mcp_tools = len(list(cf_dir.glob("*.json"))) if cf_dir.is_dir() else 394
        return len(sub_names), sub_names, mcp_tools
    elif name == "agent-reach":
        sm = skill_dir / "SKILL.md"
        if sm.is_file():
            txt = sm.read_text(encoding="utf-8", errors="replace")
            ch = re.findall(r"^\|\s*([a-z0-9_-]+)\s*\|\s*(?:default|optional|experimental)\s*\|", txt, re.M)
            return len(ch), ch, 0
    elif name == "reverse-engineer-anything":
        rea_dir = gemini_root.parent / ".claude" / "skills" / "rea"
        if rea_dir.is_dir():
            sub = sorted(p.parent.name for p in rea_dir.rglob("SKILL.md"))
            return len(sub), sub, 0
    return 0, [], 0


def _inspect_plugin(gemini_root: Path, pdir: Path, in_disabled_shelf: bool, ui_overrides: dict[str, bool]) -> dict[str, Any]:
    """Build summary card dict for one plugin directory."""
    manifest_path = pdir / "plugin.json"
    manifest = _read_json_safe(manifest_path) if manifest_path.is_file() else {}
    dirname = pdir.name
    manifest_disabled = bool(manifest.get("disabled", False))
    ui_override = ui_overrides.get(dirname)

    if in_disabled_shelf:
        enabled = False
    elif ui_override is not None:
        enabled = ui_override
    else:
        enabled = not manifest_disabled

    skill_files = sorted(pdir.glob("skills/*/SKILL.md"))
    sub_names: list[str] = []
    fm_bytes = 0
    extra_mcp_tools = 0
    for sf in skill_files:
        _, _, b = _parse_frontmatter(sf)
        fm_bytes += b
        sub_names.append(sf.parent.name)
        if sf.parent.name == "ruflo":
            _, ruflo_subs, ruflo_mcp = _extract_wrapper_children(gemini_root, sf.parent)
            extra_mcp_tools += ruflo_mcp
            sub_names.extend(f"sub:{x}" for x in ruflo_subs)

    agent_files = sorted(pdir.glob("agents/*.md"))
    mcp_path = pdir / "mcp_config.json"
    mcp_servers: list[str] = []
    if mcp_path.is_file():
        mcp_data = _read_json_safe(mcp_path)
        mcp_servers = sorted((mcp_data.get("mcpServers") or {}).keys())
        if extra_mcp_tools == 0 and mcp_servers:
            mcp_cache_root = gemini_root / "antigravity" / "mcp"
            for srv in mcp_servers:
                for cand_name in (f"{dirname}_{srv}", srv):
                    cdir = mcp_cache_root / cand_name
                    if cdir.is_dir():
                        extra_mcp_tools += sum(1 for f in cdir.glob("*.json") if f.is_file())
                        break

    rules_exist = (pdir / "rules").is_dir() and any((pdir / "rules").glob("*.md"))
    hooks_exist = (pdir / "hooks.json").is_file()

    ar_title, ar_desc = ARABIC_TITLES.get(dirname, (manifest.get("displayName") or dirname, manifest.get("description") or ""))
    if dirname == "claude-mem":
        ar_title = "خُطّاف ملف MEMORY.md القديم (claude-mem Plugin)"
        ar_desc = "خُطّاف PowerShell اختياري لملف MEMORY.md في المشاريع — منفصل عن خادم mcp:claude-mem وخطّاف config/hooks.json النشطين"
    sub_count = len(skill_files)
    if dirname == "ruflo-pack":
        # Show bundled ruflo sub-skills count clearly alongside main skill
        sub_count = max(1, len(sub_names) - 1)

    category = "bundle" if sub_count > 1 or mcp_servers else ("core" if dirname in CORE_IDS else "bundle")
    return {
        "id": f"plugin:{dirname}",
        "key": dirname,
        "kind": "plugin",
        "title": ar_title,
        "technical_name": manifest.get("displayName") or dirname,
        "summary": ar_desc,
        "enabled": enabled,
        "read_only": False,
        "category": category,
        "is_core": dirname in CORE_IDS,
        "is_protected": True,
        "sub_count": sub_count,
        "sub_items": sub_names,
        "agent_count": len(agent_files),
        "mcp_servers": mcp_servers,
        "mcp_tools_est": extra_mcp_tools,
        "has_rule": rules_exist,
        "has_hooks": hooks_exist,
        "frontmatter_bytes": fm_bytes,
        "tokens_est": fm_bytes // 4,
        "ui_override": ui_override,
        "in_disabled_shelf": in_disabled_shelf,
        "added_at": 0.0,
        "added_date": None,
        "is_recent": False,
    }


def _inspect_skill(
    gemini_root: Path,
    sdir: Path,
    enabled: bool,
    now_ts: float | None = None,
    recent_window_sec: float = RECENT_WINDOW_SECONDS,
) -> dict[str, Any]:
    """Build summary card dict for one top-level skill directory."""
    sm = sdir / "SKILL.md"
    name, desc, fm_bytes = _parse_frontmatter(sm)
    dirname = sdir.name
    sub_count, sub_names, extra_mcp_tools = _extract_wrapper_children(gemini_root, sdir)
    paired_rule = PAIRED_RULES.get(dirname)
    has_rule = False
    if paired_rule:
        has_rule = (gemini_root / "config" / "rules" / paired_rule).is_file() or (
            gemini_root / "config" / "rules_disabled" / paired_rule
        ).is_file()

    ar_title, ar_desc = ARABIC_TITLES.get(dirname, (name, desc[:150]))
    if dirname in CORE_IDS:
        category = "core"
    elif sub_count >= 5:
        category = "bundle"
    else:
        category = "tool"

    ref_time = time.time() if now_ts is None else now_ts
    try:
        added_at = sm.stat().st_mtime if sm.is_file() else sdir.stat().st_mtime
    except OSError:
        added_at = 0.0
    added_date = datetime.datetime.fromtimestamp(added_at).strftime("%Y-%m-%d") if added_at > 0 else None
    is_recent = bool(added_at > 0 and (ref_time - added_at) <= recent_window_sec)

    return {
        "id": f"skill:{dirname}",
        "key": dirname,
        "kind": "skill",
        "title": ar_title,
        "technical_name": name,
        "summary": ar_desc,
        "enabled": enabled,
        "read_only": False,
        "category": category,
        "is_core": dirname in CORE_IDS,
        "is_protected": dirname in CORE_IDS,
        "sub_count": sub_count,
        "sub_items": sub_names,
        "agent_count": 0,
        "mcp_servers": ["claude-flow"] if extra_mcp_tools else [],
        "mcp_tools_est": extra_mcp_tools,
        "has_rule": has_rule,
        "paired_rule": paired_rule,
        "has_hooks": False,
        "frontmatter_bytes": fm_bytes,
        "tokens_est": fm_bytes // 4,
        "ui_override": None,
        "in_disabled_shelf": not enabled,
        "added_at": added_at,
        "added_date": added_date,
        "is_recent": is_recent,
    }


def _inspect_builtin_pack(gemini_root: Path) -> dict[str, Any] | None:
    """Summarize all built-in system skills into a single read-only card."""
    b_dir = gemini_root / "antigravity" / "builtin" / "skills"
    if not b_dir.is_dir():
        return None
    sub_names: list[str] = []
    fm_bytes = 0
    for d in sorted(b_dir.iterdir(), key=lambda p: p.name.lower()):
        sm = d / "SKILL.md"
        if d.is_dir() and sm.is_file():
            _, _, b = _parse_frontmatter(sm)
            fm_bytes += b
            sub_names.append(d.name)
    if not sub_names:
        return None
    ar_title, ar_desc = ARABIC_TITLES["builtin-pack"]
    return {
        "id": "builtin:builtin-pack",
        "key": "builtin-pack",
        "kind": "builtin",
        "title": ar_title,
        "technical_name": "Antigravity Built-in Skills",
        "summary": ar_desc,
        "enabled": True,
        "read_only": True,
        "category": "builtin",
        "is_core": True,
        "is_protected": True,
        "sub_count": len(sub_names),
        "sub_items": sub_names,
        "agent_count": 0,
        "mcp_servers": [],
        "mcp_tools_est": 0,
        "has_rule": False,
        "has_hooks": False,
        "frontmatter_bytes": fm_bytes,
        "tokens_est": fm_bytes // 4,
        "ui_override": None,
        "in_disabled_shelf": False,
        "added_at": 0.0,
        "added_date": None,
        "is_recent": False,
    }


def _read_mcp_doc(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Read an mcp_config.json file and return (raw_doc, mcpServers map)."""
    if not path.is_file():
        return {}, {}
    doc = _read_json_safe(path)
    raw_map = doc.get("mcpServers")
    if not isinstance(raw_map, dict):
        return doc, {}
    clean_map = {k: v for k, v in raw_map.items() if isinstance(k, str) and isinstance(v, dict)}
    return doc, clean_map


def _write_mcp_doc(path: Path, raw_doc: dict[str, Any], servers: dict[str, dict[str, Any]]) -> None:
    """Persist an mcpServers map cleanly while preserving top-level doc keys."""
    path.parent.mkdir(parents=True, exist_ok=True)
    out = dict(raw_doc)
    out["mcpServers"] = servers
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _cached_mcp_tools(gemini_root: Path, server_name: str) -> tuple[list[str], int]:
    """Return cached tool schema names and total JSON byte size for one MCP server."""
    mcp_dir = gemini_root / "antigravity" / "mcp" / server_name
    if not mcp_dir.is_dir():
        return [], 0
    files = sorted((p for p in mcp_dir.glob("*.json") if p.is_file()), key=lambda p: p.name.lower())
    return [p.stem for p in files], sum(p.stat().st_size for p in files)


def _inspect_mcp_server(gemini_root: Path, server_name: str, entry: dict[str, Any], enabled: bool) -> dict[str, Any]:
    """Build summary card dict for one standalone MCP server entry."""
    tool_names, schema_bytes = _cached_mcp_tools(gemini_root, server_name)
    has_url = isinstance(entry.get("url") or entry.get("serverUrl"), str)
    transport = "http" if has_url else "stdio"
    cmd = str(entry.get("command") or "")
    is_path_cmd = bool(cmd and (Path(cmd).is_absolute() or "/" in cmd or "\\" in cmd))
    command_missing = bool(not has_url and is_path_cmd and not Path(cmd).exists())
    ar_title, ar_desc = MCP_ARABIC_TITLES.get(
        server_name,
        (f"خادم MCP: {server_name}", "خادم أدوات خارجي عبر بروتوكول Model Context Protocol"),
    )
    return {
        "id": f"mcp:{server_name}",
        "key": server_name,
        "kind": "mcp",
        "title": ar_title,
        "technical_name": server_name,
        "summary": ar_desc,
        "enabled": enabled,
        "read_only": False,
        "category": "mcp",
        "is_core": server_name == "claude-mem",
        "is_protected": True,
        "sub_count": len(tool_names),
        "sub_items": tool_names,
        "agent_count": 0,
        "mcp_servers": [server_name],
        "mcp_tools_est": len(tool_names),
        "mcp_schema_bytes": schema_bytes,
        "mcp_schema_tokens_est": schema_bytes // 4,
        "transport": transport,
        "command_missing": command_missing,
        "has_rule": False,
        "has_hooks": False,
        "frontmatter_bytes": 0,
        "tokens_est": 0,
        "ui_override": None,
        "in_disabled_shelf": not enabled,
        "added_at": 0.0,
        "added_date": None,
        "is_recent": False,
    }


def _scan_mcp_servers(gemini_root: Path) -> list[dict[str, Any]]:
    """Collect active and disabled standalone MCP server cards from global config."""
    _, active_map = _read_mcp_doc(gemini_root / "config" / "mcp_config.json")
    _, disabled_map = _read_mcp_doc(gemini_root / "config" / "mcp_config_disabled.json")
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for name in sorted(active_map, key=str.lower):
        entry = active_map[name]
        seen.add(name)
        cards.append(_inspect_mcp_server(gemini_root, name, entry, enabled=not bool(entry.get("disabled", False))))
    for name in sorted(disabled_map, key=str.lower):
        if name in seen:
            continue
        cards.append(_inspect_mcp_server(gemini_root, name, disabled_map[name], enabled=False))
    return cards


def _with_guide(card: dict[str, Any]) -> dict[str, Any]:
    """Attach structured Arabic usage guide and concise trigger badge to a card."""
    guide = guides_data.build_guide_for_card(card)
    card["trigger_label"] = guide["trigger_label"]
    card["guide"] = {
        "activation": guide["activation"],
        "purpose": guide["purpose"],
        "how_to_use": guide["how_to_use"],
        "best_practice": guide["best_practice"],
    }
    return card


def _scan_plugins(gemini_root: Path, ui_overrides: dict[str, bool]) -> list[dict[str, Any]]:
    """Collect inspected plugin cards across active and disabled plugin shelves."""
    cards: list[dict[str, Any]] = []
    seen_plugins: set[str] = set()
    for shelf, in_disabled in [(gemini_root / "config" / "plugins", False), (gemini_root / "config" / "plugins_disabled", True)]:
        if shelf.is_dir():
            for pdir in sorted(shelf.iterdir(), key=lambda p: p.name.lower()):
                if pdir.is_dir() and pdir.name not in seen_plugins and ((pdir / "plugin.json").is_file() or (pdir / "skills").is_dir()):
                    seen_plugins.add(pdir.name)
                    cards.append(_inspect_plugin(gemini_root, pdir, in_disabled, ui_overrides))
    return cards


def _parse_rule_meta(path: Path) -> tuple[str, str, int]:
    """Extract description and raw byte size from an Always-On or AGENTS.md rule file."""
    if not path.is_file():
        return "", "", 0
    raw = path.read_bytes()
    txt = raw.decode("utf-8", errors="replace")
    desc = ""
    m = re.match(r"^---\s*\n(.*?)\n---", txt, re.S)
    if m:
        dm = re.search(r"^description:\s*(.+)$", m.group(1), re.M)
        if dm:
            desc = dm.group(1).strip().strip("\"'")
    if not desc:
        for line in txt.splitlines():
            clean = line.strip().lstrip("#").strip()
            if clean and not clean.startswith("---"):
                desc = clean[:160]
                break
    return txt, desc, len(raw)


def _inspect_rule_file(
    rule_key: str,
    rule_path: Path,
    *,
    enabled: bool,
    read_only: bool,
    rule_scope: str,
    owner_plugin: str | None = None,
    owner_title: str | None = None,
    technical_name: str | None = None,
) -> dict[str, Any]:
    """Build summary + detail card dict for a global, standalone, or plugin-owned rule."""
    text, desc, raw_bytes = _parse_rule_meta(rule_path)
    default_title = (
        f"قاعدة إضافة {owner_title or owner_plugin}"
        if rule_scope == "plugin"
        else f"قاعدة دائمة: {rule_path.stem}"
    )
    ar_title, ar_summary = RULE_ARABIC_TITLES.get(rule_key, (default_title, desc or default_title))
    if rule_scope == "plugin" and owner_plugin:
        ar_summary = f"قاعدة مدمجة داخل إضافة {owner_title or owner_plugin} (تعمل وتُطفأ مع الإضافة)"

    return {
        "id": f"rule:{rule_key}",
        "key": rule_key,
        "kind": "rule",
        "rule_scope": rule_scope,
        "owner_plugin": owner_plugin,
        "title": ar_title,
        "technical_name": technical_name or rule_path.name,
        "summary": ar_summary,
        "enabled": enabled,
        "read_only": read_only,
        "category": "rule",
        "is_core": True,
        "is_protected": True,
        "sub_count": 0,
        "sub_items": [],
        "agent_count": 0,
        "mcp_servers": [],
        "mcp_tools_est": 0,
        "has_rule": True,
        "has_hooks": False,
        "frontmatter_bytes": 0,
        "rule_bytes": raw_bytes,
        "tokens_est": raw_bytes // 4,
        "ui_override": None,
        "in_disabled_shelf": not enabled,
        "added_at": 0.0,
        "added_date": None,
        "is_recent": False,
        "content": text,
    }


def _scan_rules(gemini_root: Path, plugin_cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect global AGENTS.md, standalone Always-On rules, and plugin-owned rule files."""
    cards: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    agents_md = gemini_root / "AGENTS.md"
    if agents_md.is_file():
        seen_keys.add("global-agents")
        cards.append(
            _inspect_rule_file(
                "global-agents",
                agents_md,
                enabled=True,
                read_only=True,
                rule_scope="global",
                technical_name="AGENTS.md",
            )
        )

    for shelf, enabled in [(gemini_root / "config" / "rules", True), (gemini_root / "config" / "rules_disabled", False)]:
        if shelf.is_dir():
            for rfile in sorted(shelf.glob("*.md"), key=lambda p: p.name.lower()):
                if rfile.is_file() and rfile.stem not in seen_keys:
                    seen_keys.add(rfile.stem)
                    cards.append(
                        _inspect_rule_file(
                            rfile.stem,
                            rfile,
                            enabled=enabled,
                            read_only=False,
                            rule_scope="standalone",
                            technical_name=rfile.name,
                        )
                    )

    for pcard in plugin_cards:
        pkey = str(pcard.get("key") or "")
        shelf_name = "plugins_disabled" if pcard.get("in_disabled_shelf") else "plugins"
        rdir = gemini_root / "config" / shelf_name / pkey / "rules"
        if rdir.is_dir():
            for rfile in sorted(rdir.glob("*.md"), key=lambda p: p.name.lower()):
                if not rfile.is_file():
                    continue
                comp_key = f"{pkey}--{rfile.stem}"
                if comp_key in seen_keys:
                    continue
                seen_keys.add(comp_key)
                cards.append(
                    _inspect_rule_file(
                        comp_key,
                        rfile,
                        enabled=bool(pcard.get("enabled")),
                        read_only=True,
                        rule_scope="plugin",
                        owner_plugin=pkey,
                        owner_title=str(pcard.get("title") or pkey),
                        technical_name=f"plugins/{pkey}/rules/{rfile.name}",
                    )
                )

    return cards


def build_inventory(gemini_root: Path, recent_window_sec: float = RECENT_WINDOW_SECONDS) -> dict[str, Any]:
    """Collect rolled-up parent cards and live token metrics."""
    now_ts = time.time()
    ui_overrides = _read_config_plugin_overrides(gemini_root)
    items: list[dict[str, Any]] = []

    plugin_cards = _scan_plugins(gemini_root, ui_overrides)
    items.extend(plugin_cards)

    seen_skills: set[str] = set()
    for shelf, enabled in [(gemini_root / "config" / "skills", True), (gemini_root / "config" / "skills_disabled", False)]:
        if shelf.is_dir():
            for sdir in sorted(shelf.iterdir(), key=lambda p: p.name.lower()):
                if sdir.is_dir() and sdir.name not in seen_skills and (sdir / "SKILL.md").is_file():
                    seen_skills.add(sdir.name)
                    items.append(_inspect_skill(gemini_root, sdir, enabled, now_ts=now_ts, recent_window_sec=recent_window_sec))

    mcp_cards = _scan_mcp_servers(gemini_root)
    items.extend(mcp_cards)

    rule_cards = _scan_rules(gemini_root, plugin_cards)
    items.extend(rule_cards)

    builtin_card = _inspect_builtin_pack(gemini_root)
    if builtin_card is not None:
        items.append(builtin_card)

    for card in items:
        _with_guide(card)

    active_bytes = sum(x["frontmatter_bytes"] for x in items if x["enabled"])
    saved_bytes = sum(x["frontmatter_bytes"] for x in items if not x["enabled"])
    active_count = sum(1 for x in items if x["enabled"])
    disabled_count = sum(1 for x in items if not x["enabled"])
    active_mcp_tools = sum(x["mcp_tools_est"] for x in items if x["enabled"])
    saved_mcp_tools = sum(x["mcp_tools_est"] for x in items if not x["enabled"])
    mcp_active = sum(1 for x in mcp_cards if x["enabled"])
    plugins_active = sum(1 for x in plugin_cards if x["enabled"])
    rules_active = sum(1 for x in rule_cards if x["enabled"])
    rules_active_bytes = sum(x["rule_bytes"] for x in rule_cards if x["enabled"])
    rules_saved_bytes = sum(x["rule_bytes"] for x in rule_cards if not x["enabled"])
    recent_items = [x for x in items if x.get("is_recent")]
    recent_active_bytes = sum(x["frontmatter_bytes"] for x in recent_items if x["enabled"])

    # Sort: bundles/plugins first, then MCP servers, core, rules, tools, and builtin
    order = {"bundle": 0, "mcp": 1, "core": 2, "rule": 3, "tool": 4, "builtin": 5}
    items.sort(key=lambda x: (order.get(x["category"], 9), not x["enabled"], x["key"]))

    # Strip full sub_items, guide body, and rule content from summary payload; /api/details returns them
    summary_items = [{k: v for k, v in x.items() if k not in {"sub_items", "guide", "content"}} for x in items]
    return {
        "stats": {
            "total_cards": len(items),
            "active_cards": active_count,
            "disabled_cards": disabled_count,
            "active_bytes": active_bytes,
            "active_tokens": active_bytes // 4,
            "saved_bytes": saved_bytes,
            "saved_tokens": saved_bytes // 4,
            "active_extra_mcp_tools": active_mcp_tools,
            "saved_extra_mcp_tools": saved_mcp_tools,
            "mcp_total": len(mcp_cards),
            "mcp_active": mcp_active,
            "mcp_disabled": len(mcp_cards) - mcp_active,
            "plugins_total": len(plugin_cards),
            "plugins_active": plugins_active,
            "plugins_disabled": len(plugin_cards) - plugins_active,
            "rules_total": len(rule_cards),
            "rules_active": rules_active,
            "rules_disabled": len(rule_cards) - rules_active,
            "rules_active_tokens": rules_active_bytes // 4,
            "rules_saved_tokens": rules_saved_bytes // 4,
            "recent_cards": len(recent_items),
            "recent_active_cards": sum(1 for x in recent_items if x["enabled"]),
            "recent_active_tokens": recent_active_bytes // 4,
        },
        "items": summary_items,
    }


def _find_item_card(gemini_root: Path, kind: str, item_id: str) -> dict[str, Any]:
    """Locate and inspect a single plugin, skill, builtin pack, MCP server, or rule."""
    validate_item_id(item_id)
    if kind not in {"skill", "plugin", "builtin", "mcp", "rule"}:
        raise ValueError(f"Unsupported kind: {kind!r}")
    if kind == "mcp":
        for card in _scan_mcp_servers(gemini_root):
            if card["key"] == item_id:
                return card
        raise FileNotFoundError(f"MCP server not found: {item_id}")
    ui_overrides = _read_config_plugin_overrides(gemini_root)
    if kind == "rule":
        plugin_cards = _scan_plugins(gemini_root, ui_overrides)
        for card in _scan_rules(gemini_root, plugin_cards):
            if card["key"] == item_id:
                return card
        raise FileNotFoundError(f"Rule not found: {item_id}")
    if kind == "builtin" and item_id == "builtin-pack":
        card = _inspect_builtin_pack(gemini_root)
        if not card:
            raise FileNotFoundError("builtin-pack not found")
        return card
    if kind == "plugin":
        for shelf, in_dis in [(gemini_root / "config" / "plugins", False), (gemini_root / "config" / "plugins_disabled", True)]:
            cand = shelf / item_id
            if cand.is_dir():
                _ensure_contained(shelf, cand)
                return _inspect_plugin(gemini_root, cand, in_dis, ui_overrides)
        raise FileNotFoundError(f"Plugin not found: {item_id}")

    for shelf, en in [(gemini_root / "config" / "skills", True), (gemini_root / "config" / "skills_disabled", False)]:
        cand = shelf / item_id
        if cand.is_dir():
            _ensure_contained(shelf, cand)
            return _inspect_skill(gemini_root, cand, en)
    raise FileNotFoundError(f"Skill not found: {item_id}")


def get_item_details(gemini_root: Path, kind: str, item_id: str) -> dict[str, Any]:
    """Return full Arabic usage guide and sub-skill/tool list for a single parent card."""
    return _with_guide(_find_item_card(gemini_root, kind, item_id))


def _dir_freshness_mtime(directory: Path, marker: str) -> float:
    """Return marker file mtime (or directory mtime) to decide which duplicate copy is newer."""
    marker_path = directory / marker
    try:
        return marker_path.stat().st_mtime if marker_path.is_file() else directory.stat().st_mtime
    except OSError:
        return 0.0


def _remove_dir_safe(target: Path) -> None:
    """Remove a directory, symlink, or Windows junction safely."""
    if target.is_symlink() or target.is_junction():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def _move_dir_clean(src: Path, dst: Path) -> None:
    """Move a skill or plugin directory safely, expanding junctions if present."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink() or src.is_junction():
        shutil.copytree(src.resolve(), dst)
        src.unlink()
    else:
        shutil.move(str(src), str(dst))


def _move_or_dedup_dir(src_root: Path, src_dir: Path, dst_root: Path, dst_dir: Path, marker: str) -> None:
    """Move src_dir to dst_dir; if both exist, keep the newer copy at dst_dir and delete src_dir."""
    _ensure_contained(src_root, src_dir)
    if not dst_dir.exists():
        _move_dir_clean(src_dir, dst_dir)
        return
    _ensure_contained(dst_root, dst_dir)
    if _dir_freshness_mtime(src_dir, marker) >= _dir_freshness_mtime(dst_dir, marker):
        _remove_dir_safe(dst_dir)
        _move_dir_clean(src_dir, dst_dir)
    else:
        _remove_dir_safe(src_dir)


def _move_rule_file_between_shelves(
    active_dir: Path,
    disabled_dir: Path,
    filename: str,
    enable: bool,
) -> bool:
    """Move a standalone rule file cleanly between rules/ and rules_disabled/, keeping newer on collision."""
    active_rule = _ensure_contained(active_dir, active_dir / filename)
    disabled_rule = _ensure_contained(disabled_dir, disabled_dir / filename)
    if not active_rule.is_file() and not disabled_rule.is_file():
        return False

    if enable and disabled_rule.is_file():
        active_dir.mkdir(parents=True, exist_ok=True)
        if not active_rule.exists() or disabled_rule.stat().st_mtime > active_rule.stat().st_mtime:
            shutil.move(str(disabled_rule), str(active_rule))
        else:
            disabled_rule.unlink()
        return True

    if not enable and active_rule.is_file():
        disabled_dir.mkdir(parents=True, exist_ok=True)
        if not disabled_rule.exists() or active_rule.stat().st_mtime >= disabled_rule.stat().st_mtime:
            shutil.move(str(active_rule), str(disabled_rule))
        else:
            active_rule.unlink()
        return True

    return True


def _toggle_paired_rule(gemini_root: Path, skill_id: str, enable: bool) -> str | None:
    """Keep paired always-on rule in sync with its standalone skill (deduplicating if both exist)."""
    rule_name = PAIRED_RULES.get(skill_id)
    if not rule_name:
        return None
    moved = _move_rule_file_between_shelves(
        gemini_root / "config" / "rules",
        gemini_root / "config" / "rules_disabled",
        rule_name,
        enable,
    )
    return rule_name if moved else None


def _toggle_rule_file(gemini_root: Path, item_id: str, enable: bool) -> dict[str, Any]:
    """Enable or disable a standalone rule .md file without allowing edits to read-only rules."""
    active_dir = gemini_root / "config" / "rules"
    disabled_dir = gemini_root / "config" / "rules_disabled"
    filename = f"{item_id}.md"

    ui_overrides = _read_config_plugin_overrides(gemini_root)
    plugin_cards = _scan_plugins(gemini_root, ui_overrides)
    for card in _scan_rules(gemini_root, plugin_cards):
        if card["key"] == item_id and card.get("read_only"):
            raise PermissionError(f"Read-only rule cannot be toggled independently: {item_id}")

    if not _move_rule_file_between_shelves(active_dir, disabled_dir, filename, enable):
        raise FileNotFoundError(f"Rule file not found: {item_id}")

    return {
        "id": f"rule:{item_id}",
        "enabled": enable,
        "mode": "rule_file_move",
    }


def _move_mcp_entry(active_path: Path, disabled_path: Path, server_name: str, enable: bool) -> bool:
    """Move a single MCP server entry cleanly between active and disabled config files."""
    act_doc, act_map = _read_mcp_doc(active_path)
    dis_doc, dis_map = _read_mcp_doc(disabled_path)
    if server_name not in act_map and server_name not in dis_map:
        return False

    if enable:
        entry = dict(dis_map.pop(server_name, None) or act_map.get(server_name, {}))
        entry.pop("disabled", None)
        act_map[server_name] = entry
    else:
        entry = dict(act_map.pop(server_name, None) or dis_map.get(server_name, {}))
        entry.pop("disabled", None)
        dis_map[server_name] = entry

    _write_mcp_doc(active_path, act_doc, act_map)
    if dis_map:
        _write_mcp_doc(disabled_path, dis_doc, dis_map)
    elif disabled_path.exists():
        disabled_path.unlink()
    return True


def _toggle_mcp_server(gemini_root: Path, server_name: str, enable: bool) -> dict[str, Any]:
    """Enable or disable a standalone MCP server while mirroring any legacy antigravity entry."""
    moved_cfg = _move_mcp_entry(
        gemini_root / "config" / "mcp_config.json",
        gemini_root / "config" / "mcp_config_disabled.json",
        server_name,
        enable,
    )
    moved_ag = _move_mcp_entry(
        gemini_root / "antigravity" / "mcp_config.json",
        gemini_root / "antigravity" / "mcp_config_disabled.json",
        server_name,
        enable,
    )
    if not moved_cfg and not moved_ag:
        raise FileNotFoundError(f"MCP server not found: {server_name}")
    return {
        "id": f"mcp:{server_name}",
        "enabled": enable,
        "mirrored_antigravity": moved_ag,
        "mode": "mcp_config_shelf",
    }


def toggle_item(gemini_root: Path, kind: str, item_id: str, enable: bool) -> dict[str, Any]:
    """Enable or disable a standalone skill, plugin, or MCP server without editing config.json."""
    validate_kind(kind)
    validate_item_id(item_id)

    if kind == "mcp":
        return _toggle_mcp_server(gemini_root, item_id, enable)

    if kind == "rule":
        return _toggle_rule_file(gemini_root, item_id, enable)

    if kind == "skill":
        active_root = gemini_root / "config" / "skills"
        disabled_root = gemini_root / "config" / "skills_disabled"
        active_dir = active_root / item_id
        disabled_dir = disabled_root / item_id
        if not active_dir.exists() and not disabled_dir.exists():
            raise FileNotFoundError(f"Skill directory not found: {item_id}")

        if enable and disabled_dir.exists():
            _move_or_dedup_dir(disabled_root, disabled_dir, active_root, active_dir, "SKILL.md")
        elif not enable and active_dir.exists():
            _move_or_dedup_dir(active_root, active_dir, disabled_root, disabled_dir, "SKILL.md")

        synced_rule = _toggle_paired_rule(gemini_root, item_id, enable)
        return {
            "id": f"skill:{item_id}",
            "enabled": enable,
            "synced_rule": synced_rule,
            "mode": "folder_move",
        }

    # Plugin toggle: prefer manifest `disabled` when config.json has no override,
    # otherwise fall back cleanly to plugins_disabled/ without touching config.json.
    active_root = gemini_root / "config" / "plugins"
    disabled_root = gemini_root / "config" / "plugins_disabled"
    active_dir = active_root / item_id
    disabled_dir = disabled_root / item_id
    if not active_dir.exists() and not disabled_dir.exists():
        raise FileNotFoundError(f"Plugin directory not found: {item_id}")

    ui_overrides = _read_config_plugin_overrides(gemini_root)
    override = ui_overrides.get(item_id)

    if enable:
        if override is False:
            return {
                "id": f"plugin:{item_id}",
                "enabled": False,
                "ui_override": False,
                "blocked_by_override": True,
                "mode": "blocked_by_config_override",
            }
        if disabled_dir.exists():
            _move_or_dedup_dir(disabled_root, disabled_dir, active_root, active_dir, "plugin.json")
        manifest_path = active_dir / "plugin.json"
        if manifest_path.is_file():
            manifest = _read_json_safe(manifest_path)
            if "disabled" in manifest:
                manifest.pop("disabled", None)
                manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        mode = "folder_move+manifest"
        actual_enabled = True if override is None else override
        return {
            "id": f"plugin:{item_id}",
            "enabled": actual_enabled,
            "ui_override": override,
            "blocked_by_override": False,
            "mode": mode,
        }

    # Disabling plugin
    if override is True and active_dir.exists():
        _move_or_dedup_dir(active_root, active_dir, disabled_root, disabled_dir, "plugin.json")
        return {
            "id": f"plugin:{item_id}",
            "enabled": False,
            "ui_override": override,
            "mode": "folder_move_override",
        }

    target_dir = active_dir if active_dir.exists() else disabled_dir
    manifest_path = target_dir / "plugin.json"
    if manifest_path.is_file():
        manifest = _read_json_safe(manifest_path)
        manifest["disabled"] = True
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return {
            "id": f"plugin:{item_id}",
            "enabled": False,
            "ui_override": override,
            "mode": "manifest_disabled",
        }

    if active_dir.exists():
        _move_or_dedup_dir(active_root, active_dir, disabled_root, disabled_dir, "plugin.json")
    return {
        "id": f"plugin:{item_id}",
        "enabled": False,
        "ui_override": override,
        "mode": "folder_move",
    }
