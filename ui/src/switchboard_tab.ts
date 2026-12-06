import type { App } from "@modelcontextprotocol/ext-apps";

export type UiLang = "en" | "ar";
type SbSubView = "auto" | "manual";
type DecisionFilter = "all" | "activate" | "cleanup" | "manual";
type PluginFilter = "all" | "enabled" | "disabled";
type ManagedFilter = "all" | "pending" | "used" | "disabled" | "pinned";
type ManualFilter =
  | "all"
  | "recent"
  | "enabled"
  | "disabled"
  | "plugin"
  | "rule"
  | "bundle"
  | "mcp"
  | "core"
  | "tool";

export interface SbCard {
  id: string;
  key: string;
  kind: "skill" | "plugin" | "mcp" | "rule" | "builtin" | string;
  rule_scope?: string | null;
  owner_plugin?: string | null;
  title: string;
  technical_name?: string;
  summary: string;
  enabled: boolean;
  read_only?: boolean;
  category?: string;
  is_core?: boolean;
  is_protected?: boolean;
  sub_count?: number;
  sub_items?: string[];
  agent_count?: number;
  mcp_servers?: string[];
  mcp_tools_est?: number;
  mcp_schema_tokens_est?: number;
  transport?: string;
  command_missing?: boolean;
  has_rule?: boolean;
  has_hooks?: boolean;
  tokens_est?: number;
  ui_override?: boolean | null;
  added_at?: number;
  added_date?: string | null;
  is_recent?: boolean;
  trigger_label?: string;
  protection_reason?: string;
  is_used_in_session?: boolean;
  is_pinned?: boolean;
  will_cleanup?: boolean;
  last_reason?: string;
  last_action?: string;
  content?: string;
  guide?: {
    trigger_label?: string;
    activation?: string;
    purpose?: string;
    how_to_use?: string;
    best_practice?: string;
  };
}

interface SbDecision {
  id: string;
  ts?: number;
  iso_time?: string;
  actor?: string;
  action?: string;
  skill?: string;
  title?: string;
  source?: string;
  query?: string;
  reason?: string;
  tokens_delta?: number;
}

interface SbInventoryStats {
  total_cards: number;
  active_cards: number;
  disabled_cards: number;
  active_tokens: number;
  saved_tokens: number;
  active_extra_mcp_tools?: number;
  saved_extra_mcp_tools?: number;
  mcp_total?: number;
  mcp_active?: number;
  plugins_total?: number;
  plugins_active?: number;
  rules_total?: number;
  rules_active?: number;
  rules_active_tokens?: number;
  rules_saved_tokens?: number;
  recent_cards?: number;
}

interface SbStatusPayload {
  policy?: {
    auto_cleanup_enabled?: boolean;
    last_cleanup_at?: string | null;
    pinned_skills?: string[];
    session_used_skills?: string[];
  };
  catalog_index?: {
    exists?: boolean;
    total_skills?: number;
    ranked_skills?: number;
    updated_at?: string;
  };
  summary?: {
    protected_count?: number;
    managed_total?: number;
    managed_active?: number;
    managed_disabled?: number;
    used_this_session?: number;
    pending_cleanup_count?: number;
    pending_cleanup_tokens?: number;
    total_decisions?: number;
  };
  protected_items?: SbCard[];
  managed_skills?: SbCard[];
  decisions?: SbDecision[];
  inventory?: {
    stats?: SbInventoryStats;
    items?: SbCard[];
  };
}

interface FindLocalItem {
  id: string;
  key: string;
  skill?: string;
  kind: string;
  activate_target?: string;
  title: string;
  technical_name?: string;
  summary?: string;
  trigger_label?: string;
  usage_tip?: string;
  enabled: boolean;
  is_protected?: boolean;
  is_pinned?: boolean;
  ui_override?: boolean | null;
  tokens_est?: number;
  read_only?: boolean;
}

interface FindRemoteItem {
  pkg: string;
  package?: string;
  skill: string;
  source?: string;
  installs?: string;
  is_official?: boolean;
  url?: string;
}

interface FindPayload {
  query: string;
  local: FindLocalItem[];
  remote: FindRemoteItem[];
  remote_error?: string | null;
  catalog_source?: string;
  catalog_info?: { exists?: boolean; total_skills?: number };
}

interface LiveSkillState {
  exists: boolean;
  kind: string;
  enabled: boolean;
  read_only: boolean;
  is_protected: boolean;
  is_pinned: boolean;
  ui_override?: boolean | null;
  title?: string;
  tokens_est?: number;
}

export interface SwitchboardBadgeSummary {
  decisionsCount: number;
  pendingCount: number;
  activeCards: number;
  totalCards: number;
}

export interface SwitchboardTabDeps {
  app: App;
  getLang: () => UiLang;
  isVisible?: () => boolean;
  setStatus: (msg: string) => void;
  escapeHtml: (text: string) => string;
  errorDetail: (err: unknown) => string;
  toolResultError: (res: {
    isError?: boolean;
    structuredContent?: unknown;
    content?: unknown;
  }) => string | null;
  onActiveCountChanged?: (activeCount: number) => void;
  onBadgeSummaryChanged?: (summary: SwitchboardBadgeSummary) => void;
}

export interface SwitchboardTabController {
  ensureLoaded: () => Promise<void>;
  loadStatus: (opts?: { silent?: boolean }) => Promise<void>;
  setLang: (lang: UiLang) => void;
  setSubView: (view: "auto" | "manual") => void;
}

interface QuickChip {
  q: string;
  ar: string;
  en: string;
}

const QUICK_CHIPS: QuickChip[] = [
  { q: "arena", ar: "تحكيم /arena", en: "Arena /arena" },
  { q: "تدقيق", ar: "تدقيق كود", en: "Code Audit" },
  { q: "graphify", ar: "خريطة كود", en: "Code Graph" },
  { q: "أخطاء", ar: "أخطاء أسبوعية", en: "Mistake Guard" },
  { q: "شيت", ar: "شيت / GAS", en: "Sheets / GAS" },
  { q: "كهرباء", ar: "كهرباء", en: "Electrical" },
  { q: "صياغة", ar: "صياغة نص", en: "Humanizer" },
  { q: "قواعد", ar: "القواعد Rules", en: "Rules" },
  { q: "pdf", ar: "pdf", en: "PDF" },
];

interface SbCopy {
  liveSyncText: string;
  liveSyncingText: string;
  directNote: string;
  policyTitle: string;
  policyEnabled: string;
  policyDisabled: string;
  lastCleanupPrefix: string;
  cleanupPreview: (count: number, tokens: number) => string;
  cleanupNowBtn: string;
  kpiProtected: string;
  kpiProtectedHint: string;
  kpiManagedActive: string;
  kpiManagedHint: (disabled: number) => string;
  kpiUsedSession: string;
  kpiUsedHint: string;
  kpiDecisions: string;
  kpiDecisionsHint: string;
  findTitle: string;
  findSub: string;
  catalogReady: (total: number) => string;
  catalogMissing: string;
  syncCatalog: string;
  findQueryLabel: string;
  findReasonLabel: string;
  findQueryPh: string;
  findReasonPh: string;
  quickLabel: string;
  findBtn: string;
  findLiveBtn: string;
  findEmptyTitle: string;
  findEmptyBody: string;
  findSearching: string;
  localResultsHeading: (n: number) => string;
  localNoMatches: (q: string) => string;
  remoteIndexHeading: string;
  remoteCliHeading: string;
  remoteNoMatches: string;
  remoteErrorPrefix: string;
  usageTipLabel: string;
  activateBtn: string;
  deactivateBtn: string;
  enableMcpBtn: string;
  enableLocalBtn: string;
  installedActiveLabel: string;
  readyNowLabel: string;
  installActivateBtn: string;
  decisionsTitle: string;
  decisionsSub: string;
  reasonPrefix: string;
  noReasonNote: string;
  queryTag: (q: string) => string;
  feedFilters: Record<DecisionFilter, string>;
  actionLabels: Record<string, string>;
  sourceLabels: Record<string, string>;
  pluginsTitle: string;
  pluginsSub: string;
  pluginsCount: (active: number, total: number) => string;
  pluginFilters: Record<PluginFilter, string>;
  pluginSearchPh: string;
  protectedTitle: string;
  protectedSub: string;
  protectedCount: (n: number) => string;
  managedTitle: string;
  managedSub: string;
  managedCount: (active: number, total: number) => string;
  managedFilters: Record<ManagedFilter, string>;
  managedSearchPh: string;
  lastReasonLabel: string;
  noReasonYet: string;
  pinBtn: string;
  unpinBtn: string;
  pinnedActiveBadge: string;
  pinnedDisabledBadge: string;
  pendingBadge: string;
  usedBadge: string;
  manActiveCard: string;
  manMcpHint: (active: number, total: number) => string;
  manDisabledCard: string;
  manDisabledHint: string;
  manTokensCard: string;
  manSavedSkills: (n: number) => string;
  manRulesLine: (active: number, total: number, activeTok: number, savedTok: number) => string;
  manMcpToolsCard: string;
  manMcpToolsActive: (n: number) => string;
  manSearchPh: string;
  manFilters: Record<ManualFilter, string>;
  manualNoticeHtml: string;
  recentHeading: string;
  otherHeading: string;
  enableAllRecent: string;
  disableAllRecent: string;
  recentMeta: (active: number, total: number, tok: number) => string;
  detailsBtn: string;
  detailsRuleBtn: string;
  detailsToolsBtn: (n: number) => string;
  detailsSubBtn: (n: number) => string;
  closeBtn: string;
  guideActivation: string;
  guidePurpose: string;
  guideHowToUse: string;
  guideBestPractice: string;
  ruleContentHeading: string;
  subItemsHeading: (isMcp: boolean, count: number) => string;
  stateOn: string;
  stateOff: string;
  stateReadOnly: string;
  stateBuiltin: string;
  stateLocked: string;
  statePluginOn: string;
  statePluginOff: string;
  kindCore: string;
  kindPlugin: string;
  kindSkill: string;
  kindRule: string;
  kindMcp: string;
  kindBuiltin: string;
  cmdMissingBadge: string;
  officialBadge: string;
  installsSuffix: string;
  loadingStatus: string;
  loadedStatus: (active: number, total: number) => string;
  emptyItems: string;
}

const SB_COPY: Record<UiLang, SbCopy> = {
  ar: {
    liveSyncText: "متزامن · كل 6ث",
    liveSyncingText: "تحديث حيّ…",
    directNote: "ربط مباشر MCP · بدون سيرفر خارجي",
    policyTitle: "إطفاء المهارات الفرعية غير المستخدمة تلقائياً بعد كل جلسة",
    policyEnabled: "التنظيف التلقائي مفعّل — تُطفأ المهارات الفرعية غير المستخدمة بعد الجلسة.",
    policyDisabled: "التنظيف اليدوي فقط — تبقى المهارات نشطة حتى تطفئها.",
    lastCleanupPrefix: "آخر تنظيف: ",
    cleanupPreview: (c, tok) =>
      `${c.toLocaleString("en-US")} مهارة فرعية ستُطفأ · توفير ~${tok.toLocaleString("en-US")} توكن`,
    cleanupNowBtn: "تنظيف غير المستخدم الآن",
    kpiProtected: "المهارات الجوهرية المحمية",
    kpiProtectedHint: "محمية ضد الإطفاء التلقائي",
    kpiManagedActive: "المهارات الفرعية النشطة",
    kpiManagedHint: (d) => `${d.toLocaleString("en-US")} مطفأة حالياً`,
    kpiUsedSession: "المستخدمة بهذه الجلسة",
    kpiUsedHint: "تبقى نشطة أثناء العمل",
    kpiDecisions: "إجمالي القرارات المسجّلة",
    kpiDecisionsHint: "تشغيل · تنزيل · تنظيف · يدوي",
    findTitle: "ابحث وفعّل أو نزّل مع تسجيل السبب",
    findSub: "يبحث محلياً أولاً ثم في فهرس أسماء skills.sh (بدون نت)، ولا ينزّل إلا ما تختاره.",
    catalogReady: (n) => `فهرس skills.sh: ${n.toLocaleString("en-US")} مهارة`,
    catalogMissing: "فهرس skills.sh: غير منزّل",
    syncCatalog: "تحديث فهرس الأسماء",
    findQueryLabel: "اسم المهارة أو المجال",
    findReasonLabel: "سبب الاختيار (اختياري — يظهر في سجل القرارات)",
    findQueryPh: "ابحث عن مهارة أساسية أو مطفأة أو قاعدة أو Plugin أو MCP أو من skills.sh…",
    findReasonPh: "سبب الاختيار — مثلاً: فحص أخطاء بايثون…",
    quickLabel: "بحث سريع:",
    findBtn: "بحث Find-Skills",
    findLiveBtn: "بحث حيّ skills.sh",
    findEmptyTitle: "ابدأ بكتابة اسم مهارة أو مجال عمل في الأعلى",
    findEmptyBody:
      "يعرض المهارات الأساسية والمطفأة والقواعد والـ Plugins والـ MCPs مع طريقة الاستخدام العملية وفهرس skills.sh.",
    findSearching: "جارٍ البحث محلياً وفي فهرس skills.sh…",
    localResultsHeading: (n) => `موجودة على جهازك (${n})`,
    localNoMatches: (q) => `لا توجد عناصر محلية مطابقة للبحث «${q}».`,
    remoteIndexHeading: "فهرس skills.sh المحلي (بحث فوري بالأسماء فقط)",
    remoteCliHeading: "نتائج skills.sh المباشرة",
    remoteNoMatches: "لا توجد نتائج إضافية في فهرس skills.sh لهذا البحث.",
    remoteErrorPrefix: "تعذّر جلب نتائج skills.sh: ",
    usageTipLabel: "الاستخدام العملي:",
    activateBtn: "تشغيل",
    deactivateBtn: "إطفاء",
    enableMcpBtn: "تشغيل MCP",
    enableLocalBtn: "تشغيل المحلي",
    installedActiveLabel: "مثبّتة وشغّالة",
    readyNowLabel: "جاهزة الآن",
    installActivateBtn: "تنزيل وتفعيل",
    decisionsTitle: "سجل قرارات Find-Skills — ماذا اختار؟ ماذا أطفأ؟ ولماذا؟",
    decisionsSub: "تسجيل زمني فوري لكل تفعيل أو تنزيل أو تنظيف أو تبديل يدوي.",
    reasonPrefix: "السبب:",
    noReasonNote: "لم يُذكر سبب إضافي.",
    queryTag: (q) => `البحث: ${q}`,
    feedFilters: {
      all: "الكل",
      activate: "تفعيل وتنزيل",
      cleanup: "تنظيف الجلسة",
      manual: "يدوي وحماية",
    },
    actionLabels: {
      install: "تم التنزيل",
      sync_catalog: "تحديث الفهرس",
      cleanup_disable: "إطفاء بعد الجلسة",
      cleanup: "تنظيف الجلسة",
      pin: "تثبيت حماية",
      unpin: "إلغاء الحماية",
      policy: "تحديث السياسة",
      enable: "تم التشغيل",
      activate: "تم التشغيل",
      keep_active: "إبقاء نشطة",
      disable: "تم الإطفاء",
      user_enable: "تبديل يدوي · تشغيل",
      user_disable: "تبديل يدوي · إطفاء",
    },
    sourceLabels: {
      "skills.sh": "skills.sh",
      policy: "سياسة",
      local: "محلي",
    },
    pluginsTitle: "الإضافات (Plugins) — تشغيل وإطفاء يدوي",
    pluginsSub: "محمية ضد التنظيف التلقائي؛ التبديل اليدوي هنا ينعكس على المحادثات الجديدة.",
    pluginsCount: (a, tot) => `${a.toLocaleString("en-US")} مفعّلة من ${tot.toLocaleString("en-US")}`,
    pluginFilters: { all: "الكل", enabled: "مفعّلة", disabled: "مطفأة" },
    pluginSearchPh: "ابحث عن إضافة Plugin…",
    protectedTitle: "المحمية والجوهريّة (لا يطفئها التنظيف التلقائي — وتحكم يدوي كامل)",
    protectedSub: "المهارات الجوهرية والقواعد وخوادم MCP محمية ضد الإطفاء التلقائي ويمكنك تبديلها يدوياً.",
    protectedCount: (n) => `${n.toLocaleString("en-US")} عنصر محمي`,
    managedTitle: "المهارات الفرعية الخاضعة للتحكم التلقائي",
    managedSub: "تُشغّل عند الحاجة وتُطفأ بعد الجلسة — ويمكنك تثبيت أي مهارة لحمايتها دائماً.",
    managedCount: (a, tot) => `${a.toLocaleString("en-US")} نشطة من ${tot.toLocaleString("en-US")}`,
    managedFilters: {
      all: "الكل",
      pending: "ستُطفأ بعد الجلسة",
      used: "مستخدمة بالجلسة",
      disabled: "مطفأة",
      pinned: "مثبّتة بحماية",
    },
    managedSearchPh: "تصفية المهارات الفرعية…",
    lastReasonLabel: "آخر سبب:",
    noReasonYet: "لا يوجد سبب مسجّل بعد — تُدار تلقائياً حسب الحاجة.",
    pinBtn: "تثبيت",
    unpinBtn: "مثبّتة",
    pinnedActiveBadge: "مثبّتة بحماية (شغّالة)",
    pinnedDisabledBadge: "مثبّتة بحماية (مطفأة)",
    pendingBadge: "ستُطفأ بعد الجلسة",
    usedBadge: "مستخدمة بالجلسة",
    manActiveCard: "المفعّلة (مهارات + MCP)",
    manMcpHint: (a, tot) => `تشمل ${a} من ${tot} خوادم MCP`,
    manDisabledCard: "المطفأة (معزولة عن السياق)",
    manDisabledHint: "محفوظة بدون استهلاك توكنز",
    manTokensCard: "توكنز المهارات النشطة (~Skills)",
    manSavedSkills: (tok) => `موفّر من المهارات: ~${tok.toLocaleString("en-US")} توكن`,
    manRulesLine: (a, tot, at, st) =>
      `القواعد Rules: ${a}/${tot} (~${at.toLocaleString("en-US")} نشطة · موفّر ~${st.toLocaleString("en-US")})`,
    manMcpToolsCard: "أدوات MCP الموفّرة حالياً",
    manMcpToolsActive: (n) => `أدوات MCP النشطة: ${n.toLocaleString("en-US")}`,
    manSearchPh: "ابحث باسم المهارة أو القاعدة أو Plugin أو MCP (مثل: arena، rea، rules)…",
    manFilters: {
      all: "الكل",
      recent: "المضافة حديثاً",
      enabled: "المفعّلة فقط",
      disabled: "المطفأة فقط",
      plugin: "الإضافات Plugins",
      rule: "القواعد Rules",
      bundle: "الحزم الكبيرة (تضم عدة مهارات)",
      mcp: "خوادم MCP",
      core: "الأساسية",
      tool: "الأدوات والمستندات",
    },
    manualNoticeHtml:
      "تبديل أي <strong>Plugin</strong> يحترم قفل <code>config.json</code>، وتبديل أي <strong>Skill</strong> أو <strong>Rule</strong> أو <strong>MCP</strong> ينقلها بأمان إلى <code>skills_disabled/</code> أو <code>rules_disabled/</code> أو <code>mcp_config_disabled.json</code>.",
    recentHeading: "المهارات المضافة حديثاً",
    otherHeading: "بقية المهارات والحزم والقواعد وMCP",
    enableAllRecent: "تشغيل الكل",
    disableAllRecent: "إطفاء الكل",
    recentMeta: (a, tot, tok) => `${a}/${tot} شغّالة · ~${tok.toLocaleString("en-US")} توكن`,
    detailsBtn: "الشرح وكيف تستخدمها",
    detailsRuleBtn: "الشرح ومحتوى القاعدة",
    detailsToolsBtn: (n) => `الشرح والأدوات (${n})`,
    detailsSubBtn: (n) => `الشرح والمحتويات (${n})`,
    closeBtn: "إغلاق",
    guideActivation: "طريقة التفعيل",
    guidePurpose: "الغرض",
    guideHowToUse: "طريقة الاستخدام",
    guideBestPractice: "أفضل ممارسة",
    ruleContentHeading: "محتوى ملف القاعدة",
    subItemsHeading: (isMcp, c) => (isMcp ? `أدوات MCP (${c})` : `المحتويات الفرعية (${c})`),
    stateOn: "شغّالة",
    stateOff: "مطفأة",
    stateReadOnly: "نظام · قراءة فقط",
    stateBuiltin: "مدمجة",
    stateLocked: "مقفلة من Antigravity",
    statePluginOn: "شغّالة (عبر Plugin)",
    statePluginOff: "مطفأة (عبر Plugin)",
    kindCore: "جوهرية",
    kindPlugin: "Plugin",
    kindSkill: "Skill",
    kindRule: "Rule",
    kindMcp: "MCP",
    kindBuiltin: "مدمجة",
    cmdMissingBadge: "المسار غير موجود على هذا الجهاز",
    officialBadge: "رسمية",
    installsSuffix: "تثبيت",
    loadingStatus: "جارٍ تحميل لوحة المهارات…",
    loadedStatus: (a, tot) => `لوحة المهارات جاهزة (${a} مفعّلة من أصل ${tot}).`,
    emptyItems: "لا توجد عناصر مطابقة للتصفية الحالية.",
  },
  en: {
    liveSyncText: "Synced · 6s",
    liveSyncingText: "Syncing…",
    directNote: "Direct MCP bridge · zero external daemon",
    policyTitle: "Auto-disable unused secondary skills after each session",
    policyEnabled: "Auto-cleanup enabled — unused secondary skills turn off after sessions.",
    policyDisabled: "Manual hold — secondary skills remain active until disabled.",
    lastCleanupPrefix: "Last cleanup: ",
    cleanupPreview: (c, tok) =>
      `${c.toLocaleString("en-US")} secondary skill(s) to clean · saves ~${tok.toLocaleString("en-US")} tok`,
    cleanupNowBtn: "Cleanup Unused Now",
    kpiProtected: "Protected Core",
    kpiProtectedHint: "Immune to auto-cleanup",
    kpiManagedActive: "Active Managed",
    kpiManagedHint: (d) => `${d.toLocaleString("en-US")} currently disabled`,
    kpiUsedSession: "Used This Session",
    kpiUsedHint: "Kept active during work",
    kpiDecisions: "Total Decisions",
    kpiDecisionsHint: "enable · install · cleanup · manual",
    findTitle: "Find, Activate, or Install with Audit Reason",
    findSub: "Searches local items first, then the offline skills.sh names index — installs only on explicit choice.",
    catalogReady: (n) => `skills.sh index: ${n.toLocaleString("en-US")} skills`,
    catalogMissing: "skills.sh index: not synced",
    syncCatalog: "Sync Catalog Index",
    findQueryLabel: "Skill name or domain",
    findReasonLabel: "Audit reason (optional — shown in Decision Feed)",
    findQueryPh: "Search core/disabled skills, rules, plugins, MCPs, or skills.sh…",
    findReasonPh: "Audit reason — e.g. python bridge unit testing…",
    quickLabel: "Quick:",
    findBtn: "Find Skills",
    findLiveBtn: "Live CLI Search",
    findEmptyTitle: "Enter a skill keyword or domain above",
    findEmptyBody:
      "Surfaces core, disabled, rules, plugins, and MCPs with practical usage tips plus offline skills.sh catalog hits.",
    findSearching: "Searching local items and skills.sh index…",
    localResultsHeading: (n) => `Installed Locally (${n})`,
    localNoMatches: (q) => `No local matches found for "${q}".`,
    remoteIndexHeading: "Offline skills.sh Catalog Index (Names Only)",
    remoteCliHeading: "Live skills.sh Search Results",
    remoteNoMatches: "No additional matches found in skills.sh for this query.",
    remoteErrorPrefix: "skills.sh lookup error: ",
    usageTipLabel: "Usage tip:",
    activateBtn: "Activate",
    deactivateBtn: "Deactivate",
    enableMcpBtn: "Enable MCP",
    enableLocalBtn: "Enable Local",
    installedActiveLabel: "Installed & Active",
    readyNowLabel: "Ready",
    installActivateBtn: "Install & Activate",
    decisionsTitle: "Find-Skills Decision Audit Feed",
    decisionsSub: "Real-time chronological log of activations, installs, cleanups, and manual toggles.",
    reasonPrefix: "Reason:",
    noReasonNote: "No additional reason recorded.",
    queryTag: (q) => `Query: ${q}`,
    feedFilters: {
      all: "All",
      activate: "Activations",
      cleanup: "Cleanup",
      manual: "Manual & Pin",
    },
    actionLabels: {
      install: "Installed",
      sync_catalog: "Catalog Sync",
      cleanup_disable: "Session Cleanup",
      cleanup: "Cleanup",
      pin: "Pinned",
      unpin: "Unpinned",
      policy: "Policy Updated",
      enable: "Enabled",
      activate: "Activated",
      keep_active: "Kept Active",
      disable: "Disabled",
      user_enable: "Manual · Enable",
      user_disable: "Manual · Disable",
    },
    sourceLabels: {
      "skills.sh": "skills.sh",
      policy: "Policy",
      local: "Local",
    },
    pluginsTitle: "Plugins — Safe Manual Control",
    pluginsSub: "Protected from auto-cleanup; manual toggles apply to new conversations.",
    pluginsCount: (a, tot) => `${a.toLocaleString("en-US")} active of ${tot.toLocaleString("en-US")}`,
    pluginFilters: { all: "All", enabled: "Enabled", disabled: "Disabled" },
    pluginSearchPh: "Search plugins…",
    protectedTitle: "Protected Core, Rules & MCP Busbar",
    protectedSub: "Immune to post-session auto-cleanup; toggle manually anytime.",
    protectedCount: (n) => `${n.toLocaleString("en-US")} protected`,
    managedTitle: "Managed Secondary Skills",
    managedSub: "Activated on demand and disabled post-session; pin favorites to keep permanently.",
    managedCount: (a, tot) => `${a.toLocaleString("en-US")} active of ${tot.toLocaleString("en-US")}`,
    managedFilters: {
      all: "All",
      pending: "Pending Cleanup",
      used: "Used in Session",
      disabled: "Disabled",
      pinned: "Pinned",
    },
    managedSearchPh: "Filter managed skills…",
    lastReasonLabel: "Last reason:",
    noReasonYet: "No reason logged yet — managed automatically.",
    pinBtn: "Pin",
    unpinBtn: "Pinned",
    pinnedActiveBadge: "Pinned (Active)",
    pinnedDisabledBadge: "Pinned (Disabled)",
    pendingBadge: "Pending cleanup",
    usedBadge: "Used in session",
    manActiveCard: "Active (Skills + MCP)",
    manMcpHint: (a, tot) => `Includes ${a} of ${tot} MCP servers`,
    manDisabledCard: "Disabled (Isolated)",
    manDisabledHint: "Zero prompt token overhead",
    manTokensCard: "Active Skill Tokens (~Skills)",
    manSavedSkills: (tok) => `Saved from skills: ~${tok.toLocaleString("en-US")} tok`,
    manRulesLine: (a, tot, at, st) =>
      `Rules: ${a}/${tot} (~${at.toLocaleString("en-US")} active · saved ~${st.toLocaleString("en-US")})`,
    manMcpToolsCard: "Saved MCP Tools",
    manMcpToolsActive: (n) => `Active MCP tools: ${n.toLocaleString("en-US")}`,
    manSearchPh: "Search skills, rules, plugins, or MCP servers (e.g. arena, rea, rules)…",
    manFilters: {
      all: "All",
      recent: "Recently Added",
      enabled: "Enabled Only",
      disabled: "Disabled Only",
      plugin: "Plugins",
      rule: "Rules",
      bundle: "Large Bundles (Multi-Skill)",
      mcp: "MCP Servers",
      core: "Core",
      tool: "Tools & Docs",
    },
    manualNoticeHtml:
      "Plugin toggles respect <code>config.json</code> locks; toggling any standalone <strong>Skill</strong>, <strong>Rule</strong>, or <strong>MCP</strong> moves it safely to <code>skills_disabled/</code>, <code>rules_disabled/</code>, or <code>mcp_config_disabled.json</code>.",
    recentHeading: "Recently Added Skills",
    otherHeading: "All Other Skills, Rules, Bundles & MCP",
    enableAllRecent: "Enable All",
    disableAllRecent: "Disable All",
    recentMeta: (a, tot, tok) => `${a}/${tot} active · ~${tok.toLocaleString("en-US")} tok`,
    detailsBtn: "Guide & Usage",
    detailsRuleBtn: "Guide & Rule Preview",
    detailsToolsBtn: (n) => `Guide & Tools (${n})`,
    detailsSubBtn: (n) => `Guide & Contents (${n})`,
    closeBtn: "Close",
    guideActivation: "Activation",
    guidePurpose: "Purpose",
    guideHowToUse: "How to Use",
    guideBestPractice: "Best Practice",
    ruleContentHeading: "Rule File Content",
    subItemsHeading: (isMcp, c) => (isMcp ? `MCP Tools (${c})` : `Sub-items (${c})`),
    stateOn: "Enabled",
    stateOff: "Disabled",
    stateReadOnly: "System · Read-only",
    stateBuiltin: "Built-in",
    stateLocked: "Locked in Antigravity",
    statePluginOn: "Enabled (via Plugin)",
    statePluginOff: "Disabled (via Plugin)",
    kindCore: "Core",
    kindPlugin: "Plugin",
    kindSkill: "Skill",
    kindRule: "Rule",
    kindMcp: "MCP",
    kindBuiltin: "Built-in",
    cmdMissingBadge: "Binary not found on this PC",
    officialBadge: "Official",
    installsSuffix: "installs",
    loadingStatus: "Loading Skills Hub…",
    loadedStatus: (a, tot) => `Skills Hub ready (${a} active of ${tot}).`,
    emptyItems: "No items match the current filter.",
  },
};

function sbIcon(paths: string, size = 14): string {
  return `<svg class="sb-panel-icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

const ICONS = {
  plug: sbIcon('<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a6 6 0 0 1-12 0V8Z"/>'),
  shield: sbIcon('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/>'),
  bolt: sbIcon('<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>'),
  search: sbIcon('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
  log: sbIcon('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M8 13h8"/><path d="M8 17h5"/>'),
  lock: sbIcon('<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>', 12),
  bulb: sbIcon('<path d="M9 18h6"/><path d="M10 22h4"/><path d="M15.09 14c.18-.98.65-1.74 1.41-2.5A4.65 4.65 0 0 0 18 8 6 6 0 0 0 6 8c0 1 .23 2.23 1.5 3.5A4.61 4.61 0 0 1 8.91 14"/>', 13),
};

export function createSwitchboardTab(deps: SwitchboardTabDeps): SwitchboardTabController {
  let loaded = false;
  let subView: SbSubView = "auto";
  let statusData: SbStatusPayload | null = null;
  let findData: FindPayload | null = null;
  let isFinding = false;
  let isSyncing = false;
  let findQuery = "";
  let findReason = "";
  let decisionFilter: DecisionFilter = "all";
  let pluginFilter: PluginFilter = "all";
  let pluginSearch = "";
  let managedFilter: ManagedFilter = "all";
  let managedSearch = "";
  let manualFilter: ManualFilter = "all";
  let manualSearch = "";
  const busyKeys = new Set<string>();
  let pollTimer: number | null = null;
  let inFlightLoad: Promise<void> | null = null;
  let statusSeq = 0;
  let renderedViewKey = "";

  const copy = (): SbCopy => SB_COPY[deps.getLang()];
  const root = (): HTMLElement | null => document.getElementById("skills-view");
  const currentViewKey = (): string => `${subView}:${deps.getLang()}:${statusSeq}`;

  function syncBadgeSummary(): void {
    const sum = statusData?.summary || {};
    const stats = statusData?.inventory?.stats;
    const decisionsCount = Number(sum.total_decisions ?? (statusData?.decisions || []).length);
    const pendingCount = Number(sum.pending_cleanup_count ?? 0);
    const activeCards = Number(stats?.active_cards ?? sum.managed_active ?? 0);
    const totalCards = Number(stats?.total_cards ?? sum.managed_total ?? 0);
    deps.onActiveCountChanged?.(activeCards);
    deps.onBadgeSummaryChanged?.({
      decisionsCount,
      pendingCount,
      activeCards,
      totalCards,
    });
  }

  async function callSb(
    name: string,
    args: Record<string, unknown>,
    opts?: { silent?: boolean }
  ): Promise<Record<string, unknown> | null> {
    try {
      const res = await deps.app.callServerTool({ name, arguments: args });
      const errMsg = deps.toolResultError(res);
      if (errMsg) {
        if (!opts?.silent) deps.setStatus(`Switchboard (${name}): ${errMsg}`);
        return null;
      }
      return (res.structuredContent as Record<string, unknown>) ?? null;
    } catch (err) {
      if (!opts?.silent) deps.setStatus(`Switchboard (${name}): ${deps.errorDetail(err)}`);
      return null;
    }
  }

  function startAutoPoll(): void {
    if (pollTimer !== null) return;
    pollTimer = window.setInterval(() => {
      if (!loaded) return;
      if (deps.isVisible && !deps.isVisible()) return;
      if (document.visibilityState !== "visible") return;
      if (busyKeys.size > 0 || isFinding || isSyncing) return;

      const dlg = document.getElementById("sb-details-dialog") as HTMLDialogElement | null;
      if (dlg?.open) return;

      const active = document.activeElement;
      const container = root();
      if (
        container &&
        active &&
        container.contains(active) &&
        (active.tagName === "INPUT" || active.tagName === "TEXTAREA")
      ) {
        return;
      }

      void loadStatus({ silent: true });
    }, 6000);
  }

  async function loadStatus(opts?: { silent?: boolean }): Promise<void> {
    const c = copy();
    const silent = Boolean(opts?.silent);
    const task = (async () => {
      if (!silent) {
        deps.setStatus(c.loadingStatus);
      } else {
        isSyncing = true;
        const pill = document.getElementById("sb-live-pill");
        pill?.classList.add("is-syncing");
      }
      try {
        const data = await callSb("app_sb_status", { limit: 80 }, { silent });
        if (!data) return;
        statusData = data as SbStatusPayload;
        loaded = true;
        statusSeq += 1;
        syncBadgeSummary();
        startAutoPoll();
        render();
        if (!silent) {
          const st = statusData.inventory?.stats;
          deps.setStatus(c.loadedStatus(st?.active_cards ?? 0, st?.total_cards ?? 0));
        }
      } finally {
        isSyncing = false;
        const pill = document.getElementById("sb-live-pill");
        pill?.classList.remove("is-syncing");
      }
    })();
    inFlightLoad = task;
    try {
      await task;
    } finally {
      if (inFlightLoad === task) {
        inFlightLoad = null;
      }
    }
  }

  async function runFind(remote = false): Promise<void> {
    const q = findQuery.trim();
    if (!q) return;
    const c = copy();
    isFinding = true;
    render();
    deps.setStatus(c.findSearching);
    try {
      const data = await callSb("app_sb_find", {
        query: q,
        remote,
        local_only: false,
      });
      if (!data) return;
      findData = data as unknown as FindPayload;
      deps.setStatus(
        `${c.localResultsHeading(findData.local?.length ?? 0)} · ${findData.remote?.length ?? 0}`
      );
    } finally {
      isFinding = false;
      render();
    }
  }

  async function runToggle(kind: string, key: string, enable: boolean): Promise<void> {
    const busyId = `${kind}:${key}`;
    if (busyKeys.has(busyId)) return;
    busyKeys.add(busyId);
    render();
    try {
      const res = await callSb("app_sb_toggle", { kind, key, enable, reason: findReason.trim() });
      if (res && res.orchestrator) {
        statusData = res.orchestrator as SbStatusPayload;
        statusSeq += 1;
        syncBadgeSummary();
        const toggleRes = res.result as { blocked_by_override?: boolean } | undefined;
        if (toggleRes?.blocked_by_override) {
          deps.setStatus(copy().stateLocked);
        } else {
          deps.setStatus(`${kind}:${key} -> ${enable ? copy().stateOn : copy().stateOff}`);
        }
        if (findData && findQuery.trim()) {
          await runFind(false);
          return;
        }
      }
    } finally {
      busyKeys.delete(busyId);
      render();
    }
  }

  async function toggleRecentBatch(enable: boolean): Promise<void> {
    const items = statusData?.inventory?.items || [];
    const targets = items.filter(
      (it) =>
        it.is_recent &&
        !it.read_only &&
        !(it.kind === "plugin" && it.ui_override === false) &&
        it.enabled !== enable
    );
    if (targets.length === 0) return;

    busyKeys.add("batch:recent");
    render();
    try {
      let latestOrch: SbStatusPayload | null = null;
      for (const item of targets) {
        const res = await callSb("app_sb_toggle", {
          kind: item.kind,
          key: item.key,
          enable,
          reason: enable ? "تشغيل جماعي للمضاف حديثاً" : "إطفاء جماعي للمضاف حديثاً",
        });
        if (res && res.orchestrator) {
          latestOrch = res.orchestrator as SbStatusPayload;
        }
      }
      if (latestOrch) {
        statusData = latestOrch;
        statusSeq += 1;
        syncBadgeSummary();
      }
      deps.setStatus(
        `${enable ? copy().enableAllRecent : copy().disableAllRecent}: ${targets.length}`
      );
    } finally {
      busyKeys.delete("batch:recent");
      render();
    }
  }

  async function runAction(
    action: string,
    params: Record<string, unknown>,
    busyId?: string
  ): Promise<void> {
    if (busyId && busyKeys.has(busyId)) return;
    if (busyId) {
      busyKeys.add(busyId);
      render();
    }
    try {
      const res = await callSb("app_sb_action", { action, ...params });
      if (res && res.orchestrator) {
        statusData = res.orchestrator as SbStatusPayload;
        statusSeq += 1;
        syncBadgeSummary();
        deps.setStatus(`Switchboard: ${action}`);
        if (
          findData &&
          findQuery.trim() &&
          (action === "activate" || action === "deactivate" || action === "install" || action === "sync_catalog")
        ) {
          await runFind(false);
          return;
        }
      }
    } finally {
      if (busyId) busyKeys.delete(busyId);
      render();
    }
  }

  function lookupLiveSkillState(skillKey: string, kind = "skill"): LiveSkillState | null {
    const items = statusData?.inventory?.items || [];
    const invItem = items.find((i) => i.key === skillKey && (!kind || i.kind === kind));
    if (invItem) {
      let isPinned = false;
      if (kind === "skill") {
        const managed = (statusData?.managed_skills || []).find((m) => m.key === skillKey);
        if (managed) isPinned = Boolean(managed.is_pinned);
      }
      return {
        exists: true,
        kind: invItem.kind || kind || "skill",
        enabled: Boolean(invItem.enabled),
        read_only: Boolean(invItem.read_only),
        is_protected: Boolean(invItem.is_protected || isPinned),
        is_pinned: isPinned,
        ui_override: invItem.ui_override,
        title: invItem.title,
        tokens_est: invItem.tokens_est,
      };
    }
    if (!kind || kind === "skill") {
      const managed = (statusData?.managed_skills || []).find((m) => m.key === skillKey);
      if (managed) {
        return {
          exists: true,
          kind: "skill",
          enabled: Boolean(managed.enabled),
          read_only: Boolean(managed.read_only),
          is_protected: Boolean(managed.is_pinned),
          is_pinned: Boolean(managed.is_pinned),
          ui_override: managed.ui_override,
          title: managed.title,
          tokens_est: managed.tokens_est,
        };
      }
      const prot = (statusData?.protected_items || []).find((p) => p.key === skillKey && p.kind === "skill");
      if (prot) {
        return {
          exists: true,
          kind: "skill",
          enabled: prot.enabled !== false,
          read_only: Boolean(prot.read_only),
          is_protected: true,
          is_pinned: Boolean(prot.is_pinned),
          ui_override: prot.ui_override,
          title: prot.title,
          tokens_est: prot.tokens_est,
        };
      }
    }
    return null;
  }

  async function openDetails(kind: string, key: string): Promise<void> {
    const det = (await callSb("app_sb_details", { kind, id: key })) as SbCard | null;
    if (!det) return;
    const dlg = document.getElementById("sb-details-dialog") as HTMLDialogElement | null;
    if (!dlg) return;

    const c = copy();
    const esc = deps.escapeHtml;
    const guide = det.guide || {};
    const subItems = Array.isArray(det.sub_items) ? det.sub_items : [];
    const ruleText = typeof det.content === "string" ? det.content : "";

    const guideFields: Array<[string, string | undefined]> = [
      [c.guideActivation, guide.activation],
      [c.guidePurpose, guide.purpose || det.summary],
      [c.guideHowToUse, guide.how_to_use],
      [c.guideBestPractice, guide.best_practice],
    ];

    dlg.innerHTML = `
      <div class="sb-modal-head">
        <div>
          <h2 class="sb-modal-title" dir="auto">${esc(det.title || det.key)}</h2>
          <p class="sb-modal-sub">${esc(det.key)} · ${esc(det.technical_name || det.kind)}</p>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" id="sb-modal-close">${esc(c.closeBtn)}</button>
      </div>
      <div class="sb-modal-body">
        <div class="sb-guide-grid">
          ${guideFields
            .filter(([, val]) => Boolean(val && val.trim()))
            .map(
              ([lbl, val]) => `
                <div class="sb-guide-box">
                  <h3>${esc(lbl)}</h3>
                  <p dir="auto">${esc(val || "")}</p>
                </div>
              `
            )
            .join("")}
        </div>
        ${
          ruleText
            ? `<div>
                 <h3 class="section-heading" style="margin-top:0">${esc(c.ruleContentHeading)}</h3>
                 <pre class="sb-rule-pre" dir="ltr">${esc(ruleText)}</pre>
               </div>`
            : ""
        }
        ${
          subItems.length
            ? `<div>
                 <h3 class="section-heading" style="margin-top:0">${esc(c.subItemsHeading(det.kind === "mcp", subItems.length))}</h3>
                 <ul class="sb-sub-list">${subItems.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
               </div>`
            : ""
        }
      </div>
    `;

    dlg.querySelector("#sb-modal-close")?.addEventListener("click", () => dlg.close());
    dlg.onclick = (ev) => {
      if (ev.target === dlg) dlg.close();
    };
    if (typeof dlg.showModal === "function") {
      dlg.showModal();
    }
  }

  function getKindLabel(item: SbCard, c: SbCopy): string {
    if (item.is_pinned) return c.unpinBtn;
    if (item.kind === "mcp") return c.kindMcp;
    if (item.kind === "plugin") return c.kindPlugin;
    if (item.kind === "rule") return c.kindRule;
    if (item.kind === "builtin") return c.kindBuiltin;
    return c.kindCore;
  }

  function buildCardBadges(item: SbCard, c: SbCopy): string[] {
    const esc = deps.escapeHtml;
    const out: string[] = [];

    if (item.is_protected) {
      out.push(`<span class="sb-badge sb-badge-blue">${ICONS.shield}<span>${esc(getKindLabel(item, c))}</span></span>`);
    }
    if (item.is_recent) {
      const dateLbl = item.added_date ? `${c.manFilters.recent} · ${item.added_date}` : c.manFilters.recent;
      out.push(`<span class="sb-badge sb-badge-green">${esc(dateLbl)}</span>`);
    }
    if (item.trigger_label) {
      out.push(`<span class="sb-badge sb-badge-violet">${esc(item.trigger_label)}</span>`);
    }
    if (item.is_pinned) {
      out.push(
        `<span class="sb-badge sb-badge-blue">${esc(item.enabled ? c.pinnedActiveBadge : c.pinnedDisabledBadge)}</span>`
      );
    } else if (item.will_cleanup) {
      out.push(`<span class="sb-badge sb-badge-warn">${esc(c.pendingBadge)}</span>`);
    } else if (item.is_used_in_session) {
      out.push(`<span class="sb-badge sb-badge-green">${esc(c.usedBadge)}</span>`);
    }

    if (item.kind === "rule") {
      if (item.rule_scope === "plugin" && item.owner_plugin) {
        out.push(`<span class="sb-badge">${esc(`Plugin: ${item.owner_plugin}`)}</span>`);
      }
      out.push(`<span class="sb-badge">Rule</span>`);
      if ((item.tokens_est ?? 0) > 0) {
        out.push(`<span class="sb-badge tabular-nums" dir="ltr">~${item.tokens_est} tok</span>`);
      }
      return out;
    }

    if (item.kind === "mcp") {
      out.push(`<span class="sb-badge sb-badge-cyan">MCP</span>`);
      if ((item.mcp_tools_est ?? 0) > 0) {
        out.push(`<span class="sb-badge sb-badge-violet tabular-nums">${item.mcp_tools_est} MCP tools</span>`);
      }
      if ((item.mcp_schema_tokens_est ?? 0) > 0) {
        out.push(
          `<span class="sb-badge tabular-nums" dir="ltr">~${Number(item.mcp_schema_tokens_est).toLocaleString("en-US")} tok</span>`
        );
      }
      if (item.command_missing) {
        out.push(`<span class="sb-badge sb-badge-warn">${esc(c.cmdMissingBadge)}</span>`);
      }
      out.push(`<span class="sb-badge">${item.transport === "http" ? "HTTP" : "Stdio"}</span>`);
      return out;
    }

    if ((item.sub_count ?? 0) > 1) {
      out.push(`<span class="sb-badge sb-badge-violet tabular-nums">${item.sub_count} sub</span>`);
    }
    if ((item.agent_count ?? 0) > 0) {
      out.push(`<span class="sb-badge tabular-nums">${item.agent_count} agents</span>`);
    }
    if ((item.mcp_tools_est ?? 0) > 0) {
      out.push(`<span class="sb-badge sb-badge-warn tabular-nums">${item.mcp_tools_est} MCP</span>`);
    } else if (item.mcp_servers && item.mcp_servers.length > 0) {
      out.push(`<span class="sb-badge">${esc(`MCP: ${item.mcp_servers.join(", ")}`)}</span>`);
    }
    if (item.has_rule) {
      out.push(`<span class="sb-badge sb-badge-warn">Always-On Rule</span>`);
    }
    if (item.has_hooks) {
      out.push(`<span class="sb-badge">Hooks</span>`);
    }
    if (item.kind === "plugin" && item.ui_override === false) {
      out.push(`<span class="sb-badge sb-badge-warn">${esc(c.stateLocked)}</span>`);
    }
    out.push(`<span class="sb-badge">${esc(item.kind === "plugin" ? c.kindPlugin : item.kind === "builtin" ? c.kindBuiltin : c.kindSkill)}</span>`);
    if ((item.tokens_est ?? 0) > 0) {
      out.push(`<span class="sb-badge tabular-nums" dir="ltr">~${item.tokens_est} tok</span>`);
    }
    return out;
  }

  function renderCardHtml(
    item: SbCard,
    options?: { showPin?: boolean; showLastReason?: boolean; orchManagedToggle?: boolean }
  ): string {
    const esc = deps.escapeHtml;
    const c = copy();
    const isLockedOff = item.kind === "plugin" && item.ui_override === false;
    const isReadOnly = Boolean(item.read_only);
    const isBusy = busyKeys.has(item.id) || busyKeys.has(item.key) || busyKeys.has(`orch:${item.key}`);

    const stateLabel = isLockedOff
      ? c.stateLocked
      : item.kind === "rule" && isReadOnly
        ? item.rule_scope === "plugin"
          ? item.enabled
            ? c.statePluginOn
            : c.statePluginOff
          : c.stateReadOnly
        : isReadOnly
          ? c.stateBuiltin
          : item.enabled
            ? c.stateOn
            : c.stateOff;

    const detailsLabel =
      item.kind === "rule"
        ? c.detailsRuleBtn
        : (item.sub_count ?? 0) > 0
          ? item.kind === "mcp"
            ? c.detailsToolsBtn(item.sub_count ?? 0)
            : c.detailsSubBtn(item.sub_count ?? 0)
          : c.detailsBtn;

    const pinBtnHtml =
      options?.showPin && item.kind === "skill"
        ? `<button type="button" class="sb-link-btn ${item.is_pinned ? "is-pinned" : ""}" ${isBusy ? "disabled" : ""}
             data-sb-pin="${esc(item.key)}" data-sb-pinned="${String(!item.is_pinned)}">
             ${ICONS.lock}<span>${esc(item.is_pinned ? c.unpinBtn : c.pinBtn)}</span>
           </button>`
        : "";

    const toggleInputAttrs =
      options?.orchManagedToggle && item.kind === "skill" && !item.is_pinned
        ? `data-sb-orch-toggle="${esc(item.key)}" data-sb-orch-next="${String(!item.enabled)}"`
        : `data-sb-toggle-kind="${esc(item.kind)}" data-sb-toggle-key="${esc(item.key)}"`;

    const reasonHtml = options?.showLastReason
      ? item.last_reason
        ? `<p class="sb-managed-reason" dir="auto"><strong>${esc(c.lastReasonLabel)}</strong> ${esc(item.last_reason)}</p>`
        : `<p class="sb-managed-reason is-empty" dir="auto">${esc(c.noReasonYet)}</p>`
      : "";

    const toneCls = [
      "sb-card",
      item.enabled ? "" : "is-off",
      item.is_pinned ? "is-pinned" : "",
      item.will_cleanup ? "is-pending" : "",
      item.is_recent ? "is-recent" : "",
    ]
      .filter(Boolean)
      .join(" ");

    return `
      <article class="${toneCls}">
        <div class="sb-card-head">
          <div class="sb-card-title-wrap">
            <h3 class="sb-card-title" dir="auto">${esc(item.title || item.key)}</h3>
            <span class="sb-tech-id">${esc(item.key)}</span>
          </div>
          <label class="sb-switch" title="${esc(stateLabel)}">
            <input type="checkbox" ${item.enabled ? "checked" : ""} ${isReadOnly || isBusy || isLockedOff ? "disabled" : ""}
              ${toggleInputAttrs}
              aria-label="${esc(item.title || item.key)}" />
            <span class="sb-slider"></span>
          </label>
        </div>
        <p class="sb-card-summary" dir="auto">${esc(item.summary || "-")}</p>
        <div class="sb-badges">${buildCardBadges(item, c).join("")}</div>
        ${reasonHtml}
        <div class="sb-card-foot">
          <div class="sb-card-foot-actions">
            <button type="button" class="sb-link-btn" data-sb-details-kind="${esc(item.kind)}" data-sb-details-key="${esc(item.key)}">${esc(detailsLabel)}</button>
            ${pinBtnHtml}
          </div>
          <span class="sb-badge">${esc(stateLabel)}</span>
        </div>
      </article>
    `;
  }

  function getActionMeta(d: SbDecision, c: SbCopy): { label: string; badgeCls: string; toneCls: string } {
    const act = String(d.action || "");
    const actor = String(d.actor || "");
    if (act === "install" || act === "sync_catalog") {
      return { label: c.actionLabels[act] || act, badgeCls: "sb-badge-cyan", toneCls: "tone-cyan" };
    }
    if (act === "cleanup_disable" || act === "cleanup") {
      return { label: c.actionLabels[act] || act, badgeCls: "sb-badge-warn", toneCls: "tone-amber" };
    }
    if (act === "pin" || act === "unpin") {
      return { label: c.actionLabels[act] || act, badgeCls: "sb-badge-violet", toneCls: "tone-violet" };
    }
    if (act === "policy") {
      return { label: c.actionLabels.policy, badgeCls: "sb-badge-blue", toneCls: "tone-blue" };
    }
    if (actor === "user" && (act === "enable" || act === "disable")) {
      const k = act === "enable" ? "user_enable" : "user_disable";
      return { label: c.actionLabels[k], badgeCls: "", toneCls: "tone-blue" };
    }
    if (act === "enable" || act === "activate" || act === "keep_active") {
      return { label: c.actionLabels[act] || act, badgeCls: "sb-badge-green", toneCls: "tone-emerald" };
    }
    if (act === "disable") {
      return { label: c.actionLabels.disable, badgeCls: "", toneCls: "" };
    }
    return { label: act || "decision", badgeCls: "sb-badge-blue", toneCls: "tone-blue" };
  }

  function matchesFeedFilter(d: SbDecision): boolean {
    if (decisionFilter === "all") return true;
    const act = String(d.action || "");
    const actor = String(d.actor || "");
    if (decisionFilter === "activate") {
      return (act === "enable" || act === "activate" || act === "keep_active" || act === "install") && actor !== "user";
    }
    if (decisionFilter === "cleanup") {
      return act === "cleanup_disable" || act === "cleanup" || actor === "session-cleanup";
    }
    if (decisionFilter === "manual") {
      return (
        actor === "user" ||
        act === "pin" ||
        act === "unpin" ||
        act === "policy" ||
        act === "sync_catalog" ||
        act === "disable"
      );
    }
    return true;
  }

  function renderFindResultsHtml(c: SbCopy): string {
    const esc = deps.escapeHtml;
    if (isFinding) {
      return `<div class="sb-empty"><strong>${esc(c.findSearching)}</strong></div>`;
    }
    if (!findData) {
      return `<div class="sb-empty"><strong>${esc(c.findEmptyTitle)}</strong>${esc(c.findEmptyBody)}</div>`;
    }

    const locals = findData.local || [];
    const remotes = findData.remote || [];
    const remoteErr = findData.remote_error ? String(findData.remote_error) : "";

    const localRowsHtml = locals.length
      ? locals
          .map((raw) => {
            const key = raw.key || raw.skill || raw.id || "";
            const kind = raw.kind || "skill";
            const activateTarget = raw.activate_target || (kind === "skill" ? key : `${kind}:${key}`);
            const live = lookupLiveSkillState(key, kind);
            const enabled = live ? live.enabled : Boolean(raw.enabled);
            const isReadOnly = live ? live.read_only : Boolean(raw.read_only);
            const isProtected = live ? live.is_protected : Boolean(raw.is_protected || raw.is_pinned);
            const uiOverride = live ? live.ui_override : raw.ui_override;
            const title = (live && live.title) || raw.title || key;
            const tokens = (live && live.tokens_est != null ? live.tokens_est : raw.tokens_est) || 0;
            const isBusy = busyKeys.has(`orch:${activateTarget}`) || busyKeys.has(`${kind}:${key}`);

            const kindBadge =
              kind === "plugin"
                ? c.kindPlugin
                : kind === "mcp"
                  ? c.kindMcp
                  : kind === "rule"
                    ? c.kindRule
                    : isProtected
                      ? c.kindCore
                      : c.kindSkill;

            let actionBtn = "";
            if (kind === "rule") {
              actionBtn = isReadOnly
                ? `<span class="sb-badge sb-badge-blue">${esc(c.stateReadOnly)}</span>`
                : `<button type="button" class="btn ${enabled ? "btn-danger" : "btn-primary"} btn-sm" ${isBusy ? "disabled" : ""}
                     data-sb-toggle-btn-kind="rule" data-sb-toggle-btn-key="${esc(key)}" data-sb-toggle-btn-next="${String(!enabled)}">
                     ${esc(enabled ? c.deactivateBtn : c.activateBtn)}
                   </button>`;
            } else if (kind === "plugin" && uiOverride === false) {
              actionBtn = `<span class="sb-badge sb-badge-warn">${esc(c.stateLocked)}</span>`;
            } else if (enabled && (isProtected || kind !== "skill")) {
              actionBtn = `<span class="sb-badge sb-badge-green">${esc(c.readyNowLabel)}</span>`;
            } else if (enabled) {
              actionBtn = `<button type="button" class="btn btn-danger btn-sm" ${isBusy ? "disabled" : ""}
                data-sb-deactivate="${esc(key)}">${esc(c.deactivateBtn)}</button>`;
            } else if (kind === "mcp") {
              actionBtn = `<button type="button" class="btn btn-primary btn-sm" ${isBusy ? "disabled" : ""}
                data-sb-toggle-btn-kind="mcp" data-sb-toggle-btn-key="${esc(key)}" data-sb-toggle-btn-next="true">
                ${esc(c.enableMcpBtn)}
              </button>`;
            } else if (kind === "plugin") {
              actionBtn = `<button type="button" class="btn btn-primary btn-sm" ${isBusy ? "disabled" : ""}
                data-sb-toggle-btn-kind="plugin" data-sb-toggle-btn-key="${esc(key)}" data-sb-toggle-btn-next="true">
                ${esc(c.activateBtn)}
              </button>`;
            } else {
              actionBtn = `<button type="button" class="btn btn-primary btn-sm" ${isBusy ? "disabled" : ""}
                data-sb-activate="${esc(activateTarget)}">${esc(c.activateBtn)}</button>`;
            }

            return `
              <div class="sb-find-row">
                <div class="sb-find-row-info">
                  <div class="sb-card-title" dir="auto">${esc(title)}</div>
                  <div class="sb-badges">
                    <span class="sb-tech-id">${esc(key)}</span>
                    <span class="sb-badge">${esc(kindBadge)}</span>
                    <span class="sb-badge ${enabled ? "sb-badge-green" : ""}">${esc(enabled ? c.stateOn : c.stateOff)}</span>
                    ${isProtected ? `<span class="sb-badge sb-badge-blue">${esc(c.kindCore)}</span>` : ""}
                    ${raw.trigger_label ? `<span class="sb-badge sb-badge-violet">${esc(raw.trigger_label)}</span>` : ""}
                    ${tokens > 0 ? `<span class="sb-badge tabular-nums" dir="ltr">~${tokens} tok</span>` : ""}
                  </div>
                  ${raw.summary ? `<p class="sb-card-summary" dir="auto">${esc(raw.summary)}</p>` : ""}
                  ${raw.usage_tip ? `<p class="sb-tip-box" dir="auto">${ICONS.bulb} <strong>${esc(c.usageTipLabel)}</strong> ${esc(raw.usage_tip)}</p>` : ""}
                </div>
                <div class="sb-find-row-actions">
                  <button type="button" class="sb-link-btn" data-sb-details-kind="${esc(kind)}" data-sb-details-key="${esc(key)}">
                    ${esc(kind === "rule" ? c.detailsRuleBtn : c.detailsBtn)}
                  </button>
                  ${actionBtn}
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="sb-empty">${esc(c.localNoMatches(findData.query || ""))}</div>`;

    const remoteRowsHtml = remotes.length
      ? remotes
          .slice(0, 15)
          .map((item) => {
            const pkg = item.pkg || item.package || "";
            const skillName = item.skill || pkg.split("@").pop() || pkg;
            const live = lookupLiveSkillState(skillName);
            const isBusy = busyKeys.has(`install:${pkg}`) || busyKeys.has(`orch:${skillName}`);

            let actionBtn = "";
            if (live && live.exists) {
              actionBtn = live.enabled
                ? `<span class="sb-badge sb-badge-green">${esc(c.installedActiveLabel)}</span>`
                : `<button type="button" class="btn btn-primary btn-sm" ${isBusy ? "disabled" : ""} data-sb-activate="${esc(skillName)}">${esc(c.enableLocalBtn)}</button>`;
            } else {
              actionBtn = `<button type="button" class="btn btn-primary btn-sm" ${isBusy || !pkg ? "disabled" : ""} data-sb-install="${esc(pkg)}">${esc(c.installActivateBtn)}</button>`;
            }

            return `
              <div class="sb-find-row">
                <div class="sb-find-row-info">
                  <div class="sb-card-title" dir="ltr">${esc(skillName)}</div>
                  <div class="sb-badges">
                    <span class="sb-tech-id">${esc(pkg)}</span>
                    ${item.installs ? `<span class="sb-badge sb-badge-blue tabular-nums">${esc(item.installs)} ${esc(c.installsSuffix)}</span>` : ""}
                    ${item.is_official ? `<span class="sb-badge sb-badge-green">${esc(c.officialBadge)}</span>` : ""}
                  </div>
                </div>
                <div class="sb-find-row-actions">${actionBtn}</div>
              </div>
            `;
          })
          .join("")
      : remoteErr
        ? ""
        : `<div class="sb-empty">${esc(c.remoteNoMatches)}</div>`;

    const catalogTitle = findData.catalog_source === "local_index" ? c.remoteIndexHeading : c.remoteCliHeading;

    return `
      <div class="sb-find-results">
        <div class="sb-find-group">
          <div class="sb-find-group-head">
            <h3 class="sb-find-group-title">${esc(c.localResultsHeading(locals.length))}</h3>
            <span class="sb-badge sb-badge-green tabular-nums">${locals.length}</span>
          </div>
          <div class="sb-results-list">${localRowsHtml}</div>
        </div>
        <div class="sb-find-group">
          <div class="sb-find-group-head">
            <h3 class="sb-find-group-title">${esc(catalogTitle)}</h3>
            <span class="sb-badge sb-badge-blue tabular-nums">${remotes.length}</span>
          </div>
          ${remoteErr ? `<div class="sb-alert-warn">${esc(c.remoteErrorPrefix + remoteErr)}</div>` : ""}
          <div class="sb-results-list">${remoteRowsHtml}</div>
        </div>
      </div>
    `;
  }

  function renderAutoView(st: SbStatusPayload): string {
    const esc = deps.escapeHtml;
    const c = copy();
    const policy = st.policy || {};
    const sum = st.summary || {};
    const cat = st.catalog_index || {};
    const allItems = st.inventory?.items || [];

    const autoEnabled = Boolean(policy.auto_cleanup_enabled);
    const pendingCount = Number(sum.pending_cleanup_count || 0);
    const pendingTok = Number(sum.pending_cleanup_tokens || 0);
    const catText = cat.exists ? c.catalogReady(Number(cat.total_skills || 0)) : c.catalogMissing;

    const rawDecisions = st.decisions || [];
    const filteredDecisions = rawDecisions.filter(matchesFeedFilter);

    const pluginCards = allItems.filter((it) => it.kind === "plugin");
    const pluginsActive = pluginCards.filter((p) => p.enabled).length;
    const filteredPlugins = pluginCards.filter((p) => {
      if (pluginFilter === "enabled" && !p.enabled) return false;
      if (pluginFilter === "disabled" && p.enabled) return false;
      if (!pluginSearch.trim()) return true;
      const needle = pluginSearch.trim().toLowerCase();
      return `${p.title} ${p.key} ${p.technical_name || ""} ${p.summary}`.toLowerCase().includes(needle);
    });

    const protectedCards = (st.protected_items || []).filter((it) => it.kind !== "plugin");

    const managedCards = st.managed_skills || [];
    const managedActiveCount = managedCards.filter((m) => m.enabled).length;
    const filteredManaged = managedCards.filter((m) => {
      if (managedFilter === "pending" && !m.will_cleanup) return false;
      if (managedFilter === "used" && !m.is_used_in_session) return false;
      if (managedFilter === "disabled" && m.enabled) return false;
      if (managedFilter === "pinned" && !m.is_pinned) return false;
      if (!managedSearch.trim()) return true;
      const needle = managedSearch.trim().toLowerCase();
      return `${m.title} ${m.key} ${m.summary} ${m.last_reason || ""}`.toLowerCase().includes(needle);
    });

    return `
      <section class="sb-deck">
        <div class="sb-deck-top">
          <div class="sb-policy-row">
            <label class="sb-switch" title="${esc(c.policyTitle)}">
              <input type="checkbox" id="sb-policy-toggle" ${autoEnabled ? "checked" : ""} aria-label="${esc(c.policyTitle)}" />
              <span class="sb-slider"></span>
            </label>
            <div style="min-width:0">
              <label for="sb-policy-toggle" class="sb-policy-title">${esc(c.policyTitle)}</label>
              <p class="sb-policy-sub">
                ${esc(autoEnabled ? c.policyEnabled : c.policyDisabled)}
                ${policy.last_cleanup_at ? ` · ${esc(c.lastCleanupPrefix + String(policy.last_cleanup_at).slice(0, 16).replace("T", " "))}` : ""}
              </p>
            </div>
          </div>
          <div class="sb-cleanup-actions">
            <span class="sb-badge sb-badge-warn tabular-nums">${esc(c.cleanupPreview(pendingCount, pendingTok))}</span>
            <button type="button" class="btn btn-primary btn-sm" id="sb-cleanup-btn">${esc(c.cleanupNowBtn)}</button>
          </div>
        </div>

        <div class="sb-kpi-grid">
          <div class="sb-kpi-card kpi-blue">
            <span class="sb-kpi-label">${esc(c.kpiProtected)}</span>
            <strong class="sb-kpi-val tabular-nums">${sum.protected_count ?? 0}</strong>
            <span class="sb-kpi-hint">${esc(c.kpiProtectedHint)}</span>
          </div>
          <div class="sb-kpi-card kpi-green">
            <span class="sb-kpi-label">${esc(c.kpiManagedActive)}</span>
            <strong class="sb-kpi-val tabular-nums">${sum.managed_active ?? 0}</strong>
            <span class="sb-kpi-hint tabular-nums">${esc(c.kpiManagedHint(sum.managed_disabled ?? 0))}</span>
          </div>
          <div class="sb-kpi-card kpi-violet">
            <span class="sb-kpi-label">${esc(c.kpiUsedSession)}</span>
            <strong class="sb-kpi-val tabular-nums">${sum.used_this_session ?? 0}</strong>
            <span class="sb-kpi-hint">${esc(c.kpiUsedHint)}</span>
          </div>
          <div class="sb-kpi-card">
            <span class="sb-kpi-label">${esc(c.kpiDecisions)}</span>
            <strong class="sb-kpi-val tabular-nums">${sum.total_decisions ?? 0}</strong>
            <span class="sb-kpi-hint">${esc(c.kpiDecisionsHint)}</span>
          </div>
        </div>
      </section>

      <div class="sb-orch-grid">
        <section class="sb-panel">
          <div class="sb-panel-head">
            <div>
              <h2 class="sb-panel-title">${ICONS.search}<span>${esc(c.findTitle)}</span></h2>
              <p class="sb-panel-sub">${esc(c.findSub)}</p>
            </div>
            <div class="sb-panel-head-actions">
              <span class="sb-badge sb-badge-blue tabular-nums">${esc(catText)}</span>
              <button type="button" class="btn btn-ghost btn-sm" id="sb-sync-catalog" ${busyKeys.has("sync_catalog") ? "disabled" : ""}>${esc(c.syncCatalog)}</button>
            </div>
          </div>

          <form class="sb-find-form" id="sb-find-form" novalidate>
            <div class="sb-find-inputs">
              <input class="field-input" id="sb-find-query" type="search" autocomplete="off" dir="auto"
                value="${esc(findQuery)}" placeholder="${esc(c.findQueryPh)}" aria-label="${esc(c.findQueryLabel)}" />
              <input class="field-input" id="sb-find-reason" type="text" autocomplete="off" dir="auto"
                value="${esc(findReason)}" placeholder="${esc(c.findReasonPh)}" aria-label="${esc(c.findReasonLabel)}" />
            </div>
            <div class="sb-toolbar">
              <div class="sb-quick-row">
                <span class="sb-quick-label">${esc(c.quickLabel)}</span>
                ${QUICK_CHIPS.map(
                  (chip) =>
                    `<button type="button" class="pill" data-sb-quick="${esc(chip.q)}">${esc(deps.getLang() === "ar" ? chip.ar : chip.en)}</button>`
                ).join("")}
              </div>
              <div class="sb-find-actions">
                <button type="button" class="btn btn-ghost btn-sm" id="sb-find-remote-btn" ${isFinding ? "disabled" : ""}>${esc(c.findLiveBtn)}</button>
                <button type="submit" class="btn btn-primary btn-sm" ${isFinding ? "disabled" : ""}>${esc(c.findBtn)}</button>
              </div>
            </div>
          </form>

          ${renderFindResultsHtml(c)}
        </section>

        <section class="sb-panel">
          <div class="sb-panel-head">
            <div>
              <h2 class="sb-panel-title">${ICONS.log}<span>${esc(c.decisionsTitle)}</span></h2>
              <p class="sb-panel-sub">${esc(c.decisionsSub)}</p>
            </div>
            <div class="sb-filter-row" role="group" aria-label="${esc(c.decisionsTitle)}">
              ${(["all", "activate", "cleanup", "manual"] as DecisionFilter[])
                .map(
                  (f) =>
                    `<button type="button" class="pill" aria-pressed="${String(decisionFilter === f)}" data-sb-feed-filter="${f}">${esc(c.feedFilters[f])}</button>`
                )
                .join("")}
            </div>
          </div>

          <div class="sb-feed-list">
            ${
              filteredDecisions.length
                ? filteredDecisions
                    .slice(0, 50)
                    .map((d) => {
                      const meta = getActionMeta(d, c);
                      const src = c.sourceLabels[String(d.source || "local")] || String(d.source || "local");
                      const delta = Number(d.tokens_delta || 0);
                      const deltaBadge =
                        delta !== 0
                          ? `<span class="sb-badge ${delta < 0 ? "sb-badge-green" : "sb-badge-warn"} tabular-nums" dir="ltr">${delta > 0 ? `+${delta}` : delta} tok</span>`
                          : "";
                      return `
                        <article class="sb-feed-item ${meta.toneCls}">
                          <div class="sb-feed-head">
                            <span class="sb-badge ${meta.badgeCls}">${esc(meta.label)}</span>
                            <strong dir="auto">${esc(d.title || d.skill || "-")}</strong>
                            ${d.skill ? `<span class="sb-tech-id" dir="ltr">${esc(d.skill)}</span>` : ""}
                            <span class="sb-feed-time tabular-nums" dir="ltr">${esc((d.iso_time || "").slice(0, 16).replace("T", " "))}</span>
                          </div>
                          <p class="sb-feed-reason" dir="auto"><strong>${esc(c.reasonPrefix)}</strong> ${esc(d.reason || c.noReasonNote)}</p>
                          <div class="sb-feed-meta">
                            <span class="sb-badge">${esc(src)}</span>
                            ${d.query ? `<span class="sb-badge sb-badge-blue">${esc(c.queryTag(d.query))}</span>` : ""}
                            ${deltaBadge}
                          </div>
                        </article>
                      `;
                    })
                    .join("")
                : `<div class="sb-empty">${esc(c.emptyItems)}</div>`
            }
          </div>
        </section>
      </div>

      <section class="sb-panel">
        <div class="sb-panel-head">
          <div>
            <h2 class="sb-panel-title">${ICONS.plug}<span>${esc(c.pluginsTitle)}</span></h2>
            <p class="sb-panel-sub">${esc(c.pluginsSub)}</p>
          </div>
          <span class="sb-badge sb-badge-blue tabular-nums">${esc(c.pluginsCount(pluginsActive, pluginCards.length))}</span>
        </div>
        <div class="sb-toolbar">
          <div class="sb-filter-row" role="group">
            ${(["all", "enabled", "disabled"] as PluginFilter[])
              .map(
                (f) =>
                  `<button type="button" class="pill" aria-pressed="${String(pluginFilter === f)}" data-sb-plugin-filter="${f}">${esc(c.pluginFilters[f])}</button>`
              )
              .join("")}
          </div>
          <input class="field-input sb-search-compact" id="sb-plugin-search" type="search"
            value="${esc(pluginSearch)}" placeholder="${esc(c.pluginSearchPh)}" aria-label="${esc(c.pluginSearchPh)}" />
        </div>
        <div class="sb-cards-grid">
          ${filteredPlugins.length ? filteredPlugins.map((p) => renderCardHtml(p)).join("") : `<div class="sb-empty">${esc(c.emptyItems)}</div>`}
        </div>
      </section>

      <section class="sb-panel">
        <div class="sb-panel-head">
          <div>
            <h2 class="sb-panel-title">${ICONS.shield}<span>${esc(c.protectedTitle)}</span></h2>
            <p class="sb-panel-sub">${esc(c.protectedSub)}</p>
          </div>
          <span class="sb-badge sb-badge-violet tabular-nums">${esc(c.protectedCount(protectedCards.length))}</span>
        </div>
        <div class="sb-protected-rail">
          ${
            protectedCards.length
              ? protectedCards
                  .map((item) => {
                    const kind = item.kind || "skill";
                    const key = item.key || "";
                    const isOn = item.enabled !== false;
                    const isReadOnly = kind === "builtin" || Boolean(item.read_only);
                    const isBusy = busyKeys.has(`${kind}:${key}`);
                    const kindLabel = getKindLabel(item, c);
                    const tip = item.protection_reason || c.protectedSub;
                    const toggleEl = isReadOnly
                      ? `<span class="sb-status-dot ${isOn ? "is-on" : ""}" title="${esc(c.stateReadOnly)}"></span>`
                      : `<label class="sb-switch" title="${esc(isOn ? c.stateOn : c.stateOff)}">
                           <input type="checkbox" ${isOn ? "checked" : ""} ${isBusy ? "disabled" : ""}
                             data-sb-toggle-kind="${esc(kind)}" data-sb-toggle-key="${esc(key)}"
                             aria-label="${esc(item.title || key)}" />
                           <span class="sb-slider"></span>
                         </label>`;
                    return `
                      <div class="sb-shield-chip ${isOn ? "" : "is-off"}" title="${esc(tip)}">
                        <button type="button" class="sb-shield-chip-btn" data-sb-details-kind="${esc(kind)}" data-sb-details-key="${esc(key)}">
                          ${ICONS.shield}
                          <span class="sb-shield-chip-text">
                            <span class="sb-shield-chip-title" dir="auto">${esc(item.title || key)}</span>
                            <span class="sb-tech-id">${esc(key)}</span>
                          </span>
                        </button>
                        <span class="sb-shield-chip-end">
                          <span class="sb-badge sb-badge-violet">${esc(kindLabel)}</span>
                          ${toggleEl}
                        </span>
                      </div>
                    `;
                  })
                  .join("")
              : `<div class="sb-empty">${esc(c.emptyItems)}</div>`
          }
        </div>
      </section>

      <section class="sb-panel">
        <div class="sb-panel-head">
          <div>
            <h2 class="sb-panel-title">${ICONS.bolt}<span>${esc(c.managedTitle)}</span></h2>
            <p class="sb-panel-sub">${esc(c.managedSub)}</p>
          </div>
          <span class="sb-badge sb-badge-green tabular-nums">${esc(c.managedCount(managedActiveCount, managedCards.length))}</span>
        </div>
        <div class="sb-toolbar">
          <div class="sb-filter-row" role="group">
            ${(["all", "pending", "used", "disabled", "pinned"] as ManagedFilter[])
              .map(
                (f) =>
                  `<button type="button" class="pill" aria-pressed="${String(managedFilter === f)}" data-sb-managed-filter="${f}">${esc(c.managedFilters[f])}</button>`
              )
              .join("")}
          </div>
          <input class="field-input sb-search-compact" id="sb-managed-search" type="search"
            value="${esc(managedSearch)}" placeholder="${esc(c.managedSearchPh)}" aria-label="${esc(c.managedSearchPh)}" />
        </div>
        <div class="sb-cards-grid">
          ${
            filteredManaged.length
              ? filteredManaged
                  .map((m) =>
                    renderCardHtml(m, { showPin: true, showLastReason: true, orchManagedToggle: true })
                  )
                  .join("")
              : `<div class="sb-empty">${esc(c.emptyItems)}</div>`
          }
        </div>
      </section>
    `;
  }

  function matchesManualFilter(item: SbCard): boolean {
    if (manualFilter === "recent" && !item.is_recent) return false;
    if (manualFilter === "enabled" && !item.enabled) return false;
    if (manualFilter === "disabled" && item.enabled) return false;
    if (manualFilter === "plugin" && item.kind !== "plugin") return false;
    if (manualFilter === "rule" && item.kind !== "rule") return false;
    if (manualFilter === "bundle" && item.category !== "bundle" && (item.sub_count ?? 0) <= 1) return false;
    if (manualFilter === "mcp" && item.kind !== "mcp" && !(item.mcp_servers && item.mcp_servers.length > 0)) {
      return false;
    }
    if (manualFilter === "core" && item.category !== "core" && !item.is_core) return false;
    if (manualFilter === "tool" && item.category !== "tool") return false;

    if (!manualSearch.trim()) return true;
    const needle = manualSearch.trim().toLowerCase();
    return `${item.title} ${item.key} ${item.technical_name || ""} ${item.summary} ${item.trigger_label || ""}`
      .toLowerCase()
      .includes(needle);
  }

  function renderManualView(st: SbStatusPayload): string {
    const esc = deps.escapeHtml;
    const c = copy();
    const stats = st.inventory?.stats || ({} as SbInventoryStats);
    const items = st.inventory?.items || [];
    const filtered = items.filter(matchesManualFilter);
    const showRecent = manualFilter === "all" || manualFilter === "recent";
    const recentItems = showRecent
      ? filtered
          .filter((i) => i.is_recent)
          .sort((a, b) => (b.added_at || 0) - (a.added_at || 0) || a.key.localeCompare(b.key))
      : [];
    const mainItems = showRecent ? filtered.filter((i) => !i.is_recent) : filtered;
    const recentActive = recentItems.filter((i) => i.enabled).length;
    const recentTok = recentItems.reduce((sum, i) => sum + (i.enabled ? i.tokens_est || 0 : 0), 0);
    const batchBusy = busyKeys.has("batch:recent");

    const recentCount = stats.recent_cards ?? items.filter((i) => i.is_recent).length;
    const pluginsCount = stats.plugins_total ?? items.filter((i) => i.kind === "plugin").length;
    const rulesCount = stats.rules_total ?? items.filter((i) => i.kind === "rule").length;

    const filterOrder: ManualFilter[] = [
      "all",
      "recent",
      "enabled",
      "disabled",
      "plugin",
      "rule",
      "bundle",
      "mcp",
      "core",
      "tool",
    ];

    return `
      <div class="sb-kpi-grid">
        <div class="sb-kpi-card kpi-blue">
          <span class="sb-kpi-label">${esc(c.manActiveCard)}</span>
          <strong class="sb-kpi-val tabular-nums">${stats.active_cards ?? 0}</strong>
          <span class="sb-kpi-hint tabular-nums">${esc(c.manMcpHint(stats.mcp_active ?? 0, stats.mcp_total ?? 0))}</span>
        </div>
        <div class="sb-kpi-card">
          <span class="sb-kpi-label">${esc(c.manDisabledCard)}</span>
          <strong class="sb-kpi-val tabular-nums">${stats.disabled_cards ?? 0}</strong>
          <span class="sb-kpi-hint">${esc(c.manDisabledHint)}</span>
        </div>
        <div class="sb-kpi-card kpi-warn">
          <span class="sb-kpi-label">${esc(c.manTokensCard)}</span>
          <strong class="sb-kpi-val tabular-nums">~${(stats.active_tokens ?? 0).toLocaleString("en-US")}</strong>
          <span class="sb-kpi-hint tabular-nums">${esc(c.manSavedSkills(stats.saved_tokens ?? 0))}</span>
          <span class="sb-kpi-hint tabular-nums">${esc(c.manRulesLine(stats.rules_active ?? 0, stats.rules_total ?? 0, stats.rules_active_tokens ?? 0, stats.rules_saved_tokens ?? 0))}</span>
        </div>
        <div class="sb-kpi-card kpi-green">
          <span class="sb-kpi-label">${esc(c.manMcpToolsCard)}</span>
          <strong class="sb-kpi-val tabular-nums">${(stats.saved_extra_mcp_tools ?? 0).toLocaleString("en-US")}</strong>
          <span class="sb-kpi-hint tabular-nums">${esc(c.manMcpToolsActive(stats.active_extra_mcp_tools ?? 0))}</span>
        </div>
      </div>

      <section class="sb-panel">
        <div class="sb-toolbar">
          <input class="field-input sb-search-wide" id="sb-manual-search" type="search"
            value="${esc(manualSearch)}" placeholder="${esc(c.manSearchPh)}" aria-label="${esc(c.manSearchPh)}" />
          <div class="sb-filter-row" role="group">
            ${filterOrder
              .map((f) => {
                let extra = "";
                if (f === "recent") extra = ` (${recentCount})`;
                else if (f === "plugin") extra = ` (${pluginsCount})`;
                else if (f === "rule") extra = ` (${rulesCount})`;
                const chipCls = f === "recent" ? "pill sb-chip-new" : "pill";
                return `<button type="button" class="${chipCls}" aria-pressed="${String(manualFilter === f)}" data-sb-manual-filter="${f}">${esc(c.manFilters[f] + extra)}</button>`;
              })
              .join("")}
          </div>
        </div>
        <p class="sb-notice">${c.manualNoticeHtml}</p>
      </section>

      ${
        showRecent && (recentItems.length > 0 || manualFilter === "recent")
          ? `<section class="sb-panel sb-recent-panel">
               <div class="sb-panel-head">
                 <div class="sb-panel-head-actions">
                   <h2 class="sb-panel-title">${esc(c.recentHeading)}</h2>
                   <span class="sb-badge sb-badge-green tabular-nums">${esc(c.recentMeta(recentActive, recentItems.length, recentTok))}</span>
                 </div>
                 <div class="sb-panel-head-actions">
                   <button type="button" class="btn btn-ghost btn-sm" id="sb-enable-recent" ${batchBusy || recentItems.length === 0 ? "disabled" : ""}>${esc(c.enableAllRecent)}</button>
                   <button type="button" class="btn btn-ghost btn-sm" id="sb-disable-recent" ${batchBusy || recentItems.length === 0 ? "disabled" : ""}>${esc(c.disableAllRecent)}</button>
                 </div>
               </div>
               <div class="sb-cards-grid">
                 ${
                   recentItems.length
                     ? recentItems
                         .map((i) => renderCardHtml(i, { showPin: i.kind === "skill" && !i.is_protected }))
                         .join("")
                     : `<div class="sb-empty">${esc(c.emptyItems)}</div>`
                 }
               </div>
             </section>`
          : ""
      }

      ${
        manualFilter !== "recent"
          ? `<section class="sb-panel">
               ${
                 manualFilter === "all" && recentItems.length > 0 && mainItems.length > 0
                   ? `<h2 class="sb-grid-heading">${esc(c.otherHeading)}</h2>`
                   : ""
               }
               <div class="sb-cards-grid">
                 ${
                   mainItems.length
                     ? mainItems
                         .map((i) => renderCardHtml(i, { showPin: i.kind === "skill" && !i.is_protected }))
                         .join("")
                     : recentItems.length > 0
                       ? ""
                       : `<div class="sb-empty">${esc(c.emptyItems)}</div>`
                 }
               </div>
             </section>`
          : ""
      }
    `;
  }

  function wireEvents(container: HTMLElement): void {
    const policyChk = container.querySelector<HTMLInputElement>("#sb-policy-toggle");
    policyChk?.addEventListener("change", () => {
      void runAction("policy", {
        auto_cleanup_enabled: policyChk.checked,
        reason: policyChk.checked
          ? "تفعيل التنظيف التلقائي بعد الجلسات"
          : "إيقاف التنظيف التلقائي بعد الجلسات",
      });
    });

    container.querySelector("#sb-cleanup-btn")?.addEventListener("click", () => {
      void runAction("cleanup", { dry_run: false, respect_policy: false }, "cleanup");
    });

    container.querySelector("#sb-sync-catalog")?.addEventListener("click", () => {
      void runAction("sync_catalog", {}, "sync_catalog");
    });

    const findForm = container.querySelector<HTMLFormElement>("#sb-find-form");
    const findQueryInput = container.querySelector<HTMLInputElement>("#sb-find-query");
    const findReasonInput = container.querySelector<HTMLInputElement>("#sb-find-reason");
    findQueryInput?.addEventListener("input", () => {
      findQuery = findQueryInput.value;
    });
    findReasonInput?.addEventListener("input", () => {
      findReason = findReasonInput.value;
    });
    findForm?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      void runFind(false);
    });
    container.querySelector("#sb-find-remote-btn")?.addEventListener("click", () => {
      void runFind(true);
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-quick]").forEach((btn) => {
      btn.addEventListener("click", () => {
        findQuery = btn.dataset.sbQuick || "";
        void runFind(false);
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-activate]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sk = btn.dataset.sbActivate || "";
        void runAction(
          "activate",
          { skill: sk, query: findQuery.trim(), reason: findReason.trim() || `تفعيل ${sk}` },
          `orch:${sk}`
        );
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-deactivate]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sk = btn.dataset.sbDeactivate || "";
        void runAction(
          "deactivate",
          { skill: sk, reason: findReason.trim() || `إطفاء ${sk} لتوفير التوكنز` },
          `orch:${sk}`
        );
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-toggle-btn-kind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const k = btn.dataset.sbToggleBtnKind || "";
        const key = btn.dataset.sbToggleBtnKey || "";
        const next = btn.dataset.sbToggleBtnNext !== "false";
        void runToggle(k, key, next);
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-install]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pkg = btn.dataset.sbInstall || "";
        void runAction(
          "install",
          { package: pkg, query: findQuery.trim(), reason: findReason.trim() || `تنزيل وتفعيل ${pkg}` },
          `install:${pkg}`
        );
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-feed-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        decisionFilter = (btn.dataset.sbFeedFilter as DecisionFilter) || "all";
        render();
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-plugin-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        pluginFilter = (btn.dataset.sbPluginFilter as PluginFilter) || "all";
        render();
      });
    });

    const plugSearchEl = container.querySelector<HTMLInputElement>("#sb-plugin-search");
    plugSearchEl?.addEventListener("input", () => {
      pluginSearch = plugSearchEl.value;
      const pos = plugSearchEl.selectionStart;
      render();
      const ref = container.querySelector<HTMLInputElement>("#sb-plugin-search");
      ref?.focus();
      if (ref && pos !== null) ref.setSelectionRange(pos, pos);
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-managed-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        managedFilter = (btn.dataset.sbManagedFilter as ManagedFilter) || "all";
        render();
      });
    });

    const manSearchEl = container.querySelector<HTMLInputElement>("#sb-managed-search");
    manSearchEl?.addEventListener("input", () => {
      managedSearch = manSearchEl.value;
      const pos = manSearchEl.selectionStart;
      render();
      const ref = container.querySelector<HTMLInputElement>("#sb-managed-search");
      ref?.focus();
      if (ref && pos !== null) ref.setSelectionRange(pos, pos);
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-manual-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        manualFilter = (btn.dataset.sbManualFilter as ManualFilter) || "all";
        render();
      });
    });

    const fullSearchEl = container.querySelector<HTMLInputElement>("#sb-manual-search");
    fullSearchEl?.addEventListener("input", () => {
      manualSearch = fullSearchEl.value;
      const pos = fullSearchEl.selectionStart;
      render();
      const ref = container.querySelector<HTMLInputElement>("#sb-manual-search");
      ref?.focus();
      if (ref && pos !== null) ref.setSelectionRange(pos, pos);
    });

    container.querySelector("#sb-enable-recent")?.addEventListener("click", () => {
      void toggleRecentBatch(true);
    });
    container.querySelector("#sb-disable-recent")?.addEventListener("click", () => {
      void toggleRecentBatch(false);
    });

    container.querySelectorAll<HTMLInputElement>("[data-sb-toggle-kind]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const k = chk.dataset.sbToggleKind || "";
        const key = chk.dataset.sbToggleKey || "";
        void runToggle(k, key, chk.checked);
      });
    });

    container.querySelectorAll<HTMLInputElement>("[data-sb-orch-toggle]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const sk = chk.dataset.sbOrchToggle || "";
        const enable = chk.dataset.sbOrchNext === "true";
        void runAction(
          enable ? "activate" : "deactivate",
          {
            skill: sk,
            reason: enable
              ? `تشغيل المهارة الفرعية يدوياً من اللوحة: ${sk}`
              : `إطفاء المهارة الفرعية يدوياً لتوفير التوكنز: ${sk}`,
          },
          `orch:${sk}`
        );
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-details-kind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const k = btn.dataset.sbDetailsKind || "";
        const key = btn.dataset.sbDetailsKey || "";
        void openDetails(k, key);
      });
    });

    container.querySelectorAll<HTMLButtonElement>("[data-sb-pin]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sk = btn.dataset.sbPin || "";
        const pinned = btn.dataset.sbPinned === "true";
        void runAction(
          "pin",
          { skill: sk, pinned, reason: pinned ? `تثبيت حماية ${sk}` : `إلغاء تثبيت ${sk}` },
          `orch:${sk}`
        );
      });
    });
  }

  function render(): void {
    const container = root();
    if (!container) return;
    const c = copy();
    const esc = deps.escapeHtml;

    if (!statusData) {
      container.innerHTML = `<div class="skills-inner"><div class="sb-empty">${esc(c.loadingStatus)}</div></div>`;
      return;
    }

    container.innerHTML = `
      <div class="skills-inner">
        <div class="sb-subbar">
          <span class="sb-live-pill ${isSyncing ? "is-syncing" : ""}" id="sb-live-pill">
            <span class="sb-live-dot" aria-hidden="true"></span>
            <span>${esc(isSyncing ? c.liveSyncingText : c.liveSyncText)}</span>
          </span>
          <span class="sb-meta-pill">${esc(c.directNote)}</span>
        </div>
        ${subView === "auto" ? renderAutoView(statusData) : renderManualView(statusData)}
      </div>
    `;

    renderedViewKey = currentViewKey();
    wireEvents(container);
  }

  return {
    async ensureLoaded(): Promise<void> {
      if (!loaded) {
        if (inFlightLoad) {
          await inFlightLoad;
        }
        if (!loaded) {
          await loadStatus();
        } else if (renderedViewKey !== currentViewKey()) {
          render();
        }
      } else if (renderedViewKey !== currentViewKey()) {
        render();
      }
    },
    loadStatus,
    setLang(): void {
      if (loaded) render();
    },
    setSubView(view: SbSubView): void {
      subView = view;
      if (loaded) render();
    },
  };
}
