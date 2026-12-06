import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";
import { createSessionDossierController } from "./session_dossier";
import { createSwitchboardTab } from "./switchboard_tab";

type ActiveTab = "observations" | "sessions" | "work_state" | "sb_auto" | "sb_manual";
type UiLang = "en" | "ar";
type UiTheme = "dark" | "light";

interface MemoryIndexRow {
  id: number;
  project: string;
  obs_type: string;
  title: string;
  snippet: string;
  created_at: string;
}

interface MemoryDetail {
  id: number;
  project: string;
  obs_type: string;
  title: string;
  summary: string;
  narrative: string;
  facts: string[];
  files: string[];
  concepts: string[];
  origin_source: string;
  created_at: string;
}

interface TimelineNode {
  id: number;
  is_anchor: boolean;
  project: string;
  obs_type: string;
  title: string;
  snippet: string;
  created_at: string;
}

interface SessionSummaryRow {
  id: number;
  conversation_id: string;
  project: string;
  request: string;
  completed: string;
  learned: string;
  next_steps: string;
  files_edited: string[];
  origin_source: string;
  created_at: string;
}

interface WorkStateRow {
  id: number;
  project: string;
  list_name: string;
  fields: Record<string, unknown>;
  updated_at: string;
}

interface ProjectEntry {
  project: string;
  observation_count: number;
}

interface StatsPayload {
  observations?: number;
  sessions?: number;
  session_summaries?: number;
  work_state?: number;
  tool_events?: number;
}

interface PanelState {
  lang: UiLang;
  theme: UiTheme;
  hostTheme: UiTheme | null;
  hostStyleVars: Record<string, string | undefined> | null;
  activeTab: ActiveTab;
  query: string;
  project: string;
  obsType: string;
  rows: MemoryIndexRow[];
  summaries: SessionSummaryRow[];
  workStateEntries: WorkStateRow[];
  projects: ProjectEntry[];
  selected: MemoryDetail | null;
  selectedSummary: SessionSummaryRow | null;
  timeline: TimelineNode[];
  timelineAnchorId: number | null;
  timelineLoading: boolean;
  timelineError: string;
  totalObservations: number;
  totalSessions: number;
  totalSummaries: number;
  totalWorkState: number;
  totalToolEvents: number;
  sbDecisionsCount: number;
  sbPendingCount: number;
  sbActiveCards: number;
  sbTotalCards: number;
  status: string;
  canUpdateContext: boolean;
}

interface I18nCopy {
  skipLink: string;
  langToggle: string;
  themeSwitchToLight: string;
  themeSwitchToDark: string;
  obsUnit: string;
  sessionsUnit: string;
  summariesUnit: string;
  refresh: string;
  saveMemory: string;
  capsuleCompose: string;
  tabObservations: string;
  tabSessions: string;
  tabWorkState: string;
  tabSbAuto: string;
  tabSbManual: string;
  sbDecisionsBadge: (n: number) => string;
  sbPendingBadge: (n: number) => string;
  sbManualBadge: (active: number, total: number) => string;
  searchLabel: string;
  clearSearchLabel: string;
  projectFilterLabel: string;
  langToggleLabel: string;
  composerTitle: string;
  composerHint: string;
  titlePlaceholder: string;
  projectPlaceholder: string;
  bodyPlaceholder: string;
  saveToVault: string;
  cancel: string;
  allProjects: string;
  searchPlaceholders: Record<ActiveTab, string>;
  typeLabels: Record<string, string>;
  noObsTitle: string;
  noObsBody: string;
  selectObsTitle: string;
  selectObsBody: string;
  noDetails: string;
  keyFacts: string;
  linkedFiles: string;
  timelineTitle: string;
  timelineLoading: string;
  timelineNodesUnit: string;
  timelineNodeUnit: string;
  timelineEmpty: string;
  timelineSingleHint: string;
  anchorBadge: string;
  jumpLabel: string;
  back: string;
  attach: string;
  attachShort: string;
  deleteRecord: string;
  deleteShort: string;
  confirmDelete: string;
  noSessionsTitle: string;
  noSessionsBody: string;
  selectSessionTitle: string;
  selectSessionBody: string;
  sessionBadge: string;
  filesLabel: string;
  fileLabel: string;
  request: string;
  completed: string;
  learned: string;
  nextSteps: string;
  noneRecorded: string;
  editedFilesHeading: string;
  wsFormTitle: string;
  wsFormHint: string;
  wsProjectLabel: string;
  wsProjectPlaceholder: string;
  wsListLabel: string;
  wsListPlaceholder: string;
  wsFieldsLabel: string;
  wsFieldsPlaceholder: string;
  wsSave: string;
  wsClear: string;
  wsEmptyTitle: string;
  wsEmptyBody: string;
  wsEntrySingular: string;
  wsEntryPlural: string;
  wsCleared: string;
  statusReady: string;
  statusSearching: string;
  statusLoadingVault: string;
  statusLoadedObs: (n: number) => string;
  statusLoadedSess: (n: number) => string;
  statusLoadedWs: (n: number) => string;
  statusViewing: (id: number) => string;
  statusDeleted: (id: number) => string;
  statusConfirmDelete: (id: number) => string;
  statusSaved: (id: number | undefined, dup: boolean) => string;
  statusAttached: (id: number) => string;
  statusEnterTitle: string;
  statusEnterList: string;
  statusSwitchedLang: string;
  statusSwitchedTheme: (theme: UiTheme) => string;
}

const I18N: Record<UiLang, I18nCopy> = {
  en: {
    skipLink: "Skip to main content",
    langToggle: "عربي",
    themeSwitchToLight: "Switch to light theme",
    themeSwitchToDark: "Switch to dark theme",
    obsUnit: "obs",
    sessionsUnit: "sessions",
    summariesUnit: "summaries",
    refresh: "Refresh",
    saveMemory: "Save memory",
    capsuleCompose: "Quick note",
    tabObservations: "Observations",
    tabSessions: "Sessions",
    tabWorkState: "Work State",
    tabSbAuto: "Auto Orchestrator (Find-Skills)",
    tabSbManual: "Full Manual Switchboard",
    sbDecisionsBadge: (n) => `${n} decisions`,
    sbPendingBadge: (n) => `${n} to clean`,
    sbManualBadge: (active, total) => `${active}/${total} active`,
    searchLabel: "Search memory",
    clearSearchLabel: "Clear search",
    projectFilterLabel: "Filter by project",
    langToggleLabel: "Switch interface language to Arabic",
    composerTitle: "New Durable Memory",
    composerHint: "Auto-deduplicated & secret-redacted",
    titlePlaceholder: "Title (decision, bug root cause, constraint)…",
    projectPlaceholder: "Project name (optional)…",
    bodyPlaceholder: "Details, rationale, or verification outcome…",
    saveToVault: "Save to Vault",
    cancel: "Cancel",
    allProjects: "All projects",
    searchPlaceholders: {
      observations: "Search memory (Arabic or English FTS5)…",
      sessions: "Search session summaries (request, learned, next steps)…",
      work_state: "Filter work state (list name, project, keys, values)…",
      sb_auto: "",
      sb_manual: "",
    },
    typeLabels: {
      "": "All types",
      decision: "decision",
      bugfix: "bugfix",
      feature: "feature",
      discovery: "discovery",
      change: "change",
      constraint: "constraint",
    },
    noObsTitle: "No matching memories",
    noObsBody: "Try a broader Arabic or English query, switch projects, or save a new memory above.",
    selectObsTitle: "Select a memory record",
    selectObsBody: "Choose an observation from the list to inspect its details, facts, linked files, and timeline.",
    noDetails: "No details recorded.",
    keyFacts: "Key facts",
    linkedFiles: "Linked files",
    timelineTitle: "Chronological timeline",
    timelineLoading: "Loading chronological neighbors…",
    timelineNodesUnit: "nodes",
    timelineNodeUnit: "node",
    timelineEmpty: "No chronological timeline entries returned.",
    timelineSingleHint: "No earlier or later neighbor observations in this project yet.",
    anchorBadge: "Selected",
    jumpLabel: "Jump →",
    back: "Back",
    attach: "Attach to next message",
    attachShort: "Attach",
    deleteRecord: "Delete record",
    deleteShort: "Delete",
    confirmDelete: "Confirm delete?",
    noSessionsTitle: "No matching session summaries",
    noSessionsBody: "Completed Antigravity sessions appear here automatically. Try clearing your query or switching projects.",
    selectSessionTitle: "Select a session summary",
    selectSessionBody: "Inspect a past session's request, completed work, key learnings, next steps, and edited files.",
    sessionBadge: "session",
    filesLabel: "files",
    fileLabel: "file",
    request: "Request",
    completed: "Completed",
    learned: "Learned",
    nextSteps: "Next Steps",
    noneRecorded: "None recorded.",
    editedFilesHeading: "Linked edited files",
    wsFormTitle: "Write Work State",
    wsFormHint: "JSON, key=value, or note",
    wsProjectLabel: "Project",
    wsProjectPlaceholder: "Project (default: filter or global)…",
    wsListLabel: "List name",
    wsListPlaceholder: "e.g. pending_tasks…",
    wsFieldsLabel: "Fields",
    wsFieldsPlaceholder: '{"status": "open", "owner": "agy"}\nor key=value lines\nor plain note text…',
    wsSave: "Save state",
    wsClear: "Clear",
    wsEmptyTitle: "No work-state entries",
    wsEmptyBody: "Use the form to record pending tasks, open decisions, checklists, or handoff notes for any project.",
    wsEntrySingular: "entry",
    wsEntryPlural: "entries",
    wsCleared: "Cleared work state form.",
    statusReady: "Ready — local SQLite WAL + FTS5.",
    statusSearching: "Searching memory vault…",
    statusLoadingVault: "Loading memory vault…",
    statusLoadedObs: (n) => `Loaded ${n} observation(s).`,
    statusLoadedSess: (n) => `Loaded ${n} session summary(s).`,
    statusLoadedWs: (n) => `Loaded ${n} work-state entry(s).`,
    statusViewing: (id) => `Viewing #${id}.`,
    statusDeleted: (id) => `Deleted #${id}.`,
    statusConfirmDelete: (id) => `Click again within 4s to confirm deleting #${id}.`,
    statusSaved: (id, dup) => (dup ? `Already recorded as #${id ?? ""}.` : `Saved as #${id ?? ""}.`),
    statusAttached: (id) => `Attached #${id} to your next message.`,
    statusEnterTitle: "Enter a title before saving.",
    statusEnterList: "Enter a list name (e.g. pending_tasks) before saving.",
    statusSwitchedLang: "Switched interface language to English (LTR).",
    statusSwitchedTheme: (theme) => `Switched to ${theme} theme.`,
  },
  ar: {
    skipLink: "تخطى إلى المحتوى الرئيسي",
    langToggle: "EN",
    themeSwitchToLight: "التبديل إلى الوضع الفاتح",
    themeSwitchToDark: "التبديل إلى الوضع الداكن",
    obsUnit: "ملاحظة",
    sessionsUnit: "جلسة",
    summariesUnit: "ملخص",
    refresh: "تحديث",
    saveMemory: "حفظ ذاكرة",
    capsuleCompose: "ملاحظة سريعة",
    tabObservations: "الملاحظات",
    tabSessions: "الجلسات",
    tabWorkState: "حالة العمل",
    tabSbAuto: "مركز التحكم التلقائي (Find-Skills)",
    tabSbManual: "لوحة التحكم اليدوية الشاملة",
    sbDecisionsBadge: (n) => `${n} قرار`,
    sbPendingBadge: (n) => `${n} للتنظيف`,
    sbManualBadge: (active, total) => `${active}/${total} نشط`,
    searchLabel: "البحث في الذاكرة",
    clearSearchLabel: "مسح البحث",
    projectFilterLabel: "تصفية حسب المشروع",
    langToggleLabel: "تبديل لغة الواجهة إلى الإنجليزية",
    composerTitle: "حفظ ذاكرة دائمة جديدة",
    composerHint: "منع تكرار تلقائي وإخفاء للأسرار",
    titlePlaceholder: "العنوان (قرار معماري، سبب عطل، قيد)…",
    projectPlaceholder: "اسم المشروع (اختياري)…",
    bodyPlaceholder: "التفاصيل، الأسباب، أو نتائج التحقق…",
    saveToVault: "حفظ في الخزنة",
    cancel: "إلغاء",
    allProjects: "كل المشاريع",
    searchPlaceholders: {
      observations: "ابحث في الذاكرة (عربي أو إنجليزي FTS5)…",
      sessions: "ابحث في ملخصات الجلسات (الطلب، المنجز، الخطوات)…",
      work_state: "تصفية حالات العمل (القائمة، المشروع، الحقول)…",
      sb_auto: "",
      sb_manual: "",
    },
    typeLabels: {
      "": "الكل",
      decision: "قرار",
      bugfix: "إصلاح",
      feature: "ميزة",
      discovery: "اكتشاف",
      change: "تغيير",
      constraint: "قيد",
    },
    noObsTitle: "لا توجد ملاحظات مطابقة",
    noObsBody: "جرّب كلمات بحث أوسع بالعربية أو الإنجليزية، أو غيّر المشروع، أو احفظ ملاحظة جديدة.",
    selectObsTitle: "اختر سجل ذاكرة",
    selectObsBody: "اختر أي ملاحظة من القائمة لعرض تفاصيلها والحقائق والملفات والخط الزمني.",
    noDetails: "لا توجد تفاصيل مسجّلة.",
    keyFacts: "الحقائق الرئيسية",
    linkedFiles: "الملفات المرتبطة",
    timelineTitle: "الخط الزمني المتسلسل",
    timelineLoading: "جارٍ تحميل السياق الزمني…",
    timelineNodesUnit: "عقد",
    timelineNodeUnit: "عقدة",
    timelineEmpty: "لا توجد عقد زمنية مرتبطة.",
    timelineSingleHint: "لا توجد ملاحظات سابقة أو لاحقة في هذا المشروع بعد.",
    anchorBadge: "المختار",
    jumpLabel: "انتقال ←",
    back: "رجوع",
    attach: "إرفاق بالرسالة التالية",
    attachShort: "إرفاق",
    deleteRecord: "حذف السجل",
    deleteShort: "حذف",
    confirmDelete: "تأكيد الحذف؟",
    noSessionsTitle: "لا توجد ملخصات جلسات مطابقة",
    noSessionsBody: "تظهر ملخصات جلسات Antigravity المكتملة هنا تلقائيًا. جرّب مسح البحث أو تغيير المشروع.",
    selectSessionTitle: "اختر ملخص جلسة",
    selectSessionBody: "استعرض طلب الجلسة، ما تم إنجازه، الدروس المستفادة، الخطوات التالية، والملفات المعدّلة.",
    sessionBadge: "جلسة",
    filesLabel: "ملفات",
    fileLabel: "ملف",
    request: "الطلب",
    completed: "المنجز",
    learned: "المكتسب",
    nextSteps: "الخطوات التالية",
    noneRecorded: "غير مسجّل.",
    editedFilesHeading: "الملفات المعدّلة",
    wsFormTitle: "تسجيل حالة عمل",
    wsFormHint: "JSON أو key=value أو ملاحظة",
    wsProjectLabel: "المشروع",
    wsProjectPlaceholder: "المشروع (الافتراضي: المحدد أو global)…",
    wsListLabel: "اسم القائمة",
    wsListPlaceholder: "مثال: pending_tasks…",
    wsFieldsLabel: "الحقول",
    wsFieldsPlaceholder: '{"status": "open", "owner": "agy"}\nأو أسطر key=value\nأو نص ملاحظة مباشرة…',
    wsSave: "حفظ الحالة",
    wsClear: "مسح",
    wsEmptyTitle: "لا توجد حالات عمل",
    wsEmptyBody: "استخدم النموذج لحفظ المهام المعلّقة، القرارات المفتوحة، أو ملاحظات التسليم لأي مشروع.",
    wsEntrySingular: "سجل",
    wsEntryPlural: "سجلات",
    wsCleared: "تم تفريغ نموذج حالة العمل.",
    statusReady: "جاهز — SQLite WAL + FTS5 محلي.",
    statusSearching: "جارٍ البحث في الذاكرة…",
    statusLoadingVault: "جارٍ تحميل خزنة الذاكرة…",
    statusLoadedObs: (n) => `تم تحميل ${n} ملاحظة.`,
    statusLoadedSess: (n) => `تم تحميل ${n} ملخص جلسة.`,
    statusLoadedWs: (n) => `تم تحميل ${n} حالة عمل.`,
    statusViewing: (id) => `عرض السجل #${id}.`,
    statusDeleted: (id) => `تم حذف السجل #${id}.`,
    statusConfirmDelete: (id) => `اضغط مرة أخرى خلال 4 ثوانٍ لتأكيد حذف #${id}.`,
    statusSaved: (id, dup) => (dup ? `مسجّل مسبقًا برقم #${id ?? ""}.` : `تم الحفظ برقم #${id ?? ""}.`),
    statusAttached: (id) => `تم إرفاق #${id} برسالتك التالية.`,
    statusEnterTitle: "أدخل عنوانًا قبل الحفظ.",
    statusEnterList: "أدخل اسم القائمة (مثل pending_tasks) قبل الحفظ.",
    statusSwitchedLang: "تم تبديل لغة الواجهة إلى العربية (RTL).",
    statusSwitchedTheme: (theme) => (theme === "dark" ? "تم التبديل إلى الوضع الداكن." : "تم التبديل إلى الوضع الفاتح."),
  },
};

const OBS_TYPES = ["", "decision", "bugfix", "feature", "discovery", "change", "constraint"];

const TYPE_COLOR_VARS: Record<string, string> = {
  "": "var(--accent)",
  decision: "var(--cat-decision)",
  bugfix: "var(--cat-bugfix)",
  feature: "var(--cat-feature)",
  discovery: "var(--cat-discovery)",
  change: "var(--cat-change)",
  constraint: "var(--cat-constraint)",
};

const THEME_SUN_PATHS =
  '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>';
const THEME_MOON_PATHS = '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>';

const FILE_ICON_SVG =
  '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>';

function strokeIcon(paths: string, size = 16): string {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

function categoryIconSvg(obsType: string): string {
  switch (obsType) {
    case "bugfix":
      return strokeIcon(
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76Z"/>'
      );
    case "decision":
      return strokeIcon('<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2Z"/>');
    case "feature":
      return strokeIcon(
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>'
      );
    case "discovery":
      return strokeIcon('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>');
    case "change":
      return strokeIcon('<circle cx="12" cy="12" r="3"/><path d="M3 12h6"/><path d="M15 12h6"/>');
    case "constraint":
      return strokeIcon('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/>');
    case "session":
      return strokeIcon('<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>');
    default:
      return strokeIcon('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M8 13h8"/><path d="M8 17h5"/>');
  }
}

function sectionIconSvg(
  kind: "facts" | "files" | "timeline" | "request" | "completed" | "learned" | "next"
): string {
  switch (kind) {
    case "facts":
      return strokeIcon('<path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/>', 14);
    case "files":
      return strokeIcon('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>', 14);
    case "timeline":
      return strokeIcon('<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/>', 14);
    case "request":
      return strokeIcon('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>', 14);
    case "completed":
      return strokeIcon('<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>', 14);
    case "learned":
      return strokeIcon('<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>', 14);
    case "next":
      return strokeIcon('<circle cx="12" cy="12" r="9"/><polyline points="12 16 16 12 12 8"/><line x1="8" y1="12" x2="16" y2="12"/>', 14);
  }
}

function emptyGlyphSvg(): string {
  return `<div class="empty-glyph" aria-hidden="true">${strokeIcon(
    '<path d="M12 3C12.7 8.1 15.9 11.3 21 12C15.9 12.7 12.7 15.9 12 21C11.3 15.9 8.1 12.7 3 12C8.1 11.3 11.3 8.1 12 3Z"/>',
    20
  )}</div>`;
}

const initialTheme: UiTheme =
  document.documentElement.dataset.theme === "light" ? "light" : "dark";

const state: PanelState = {
  lang: "en",
  theme: initialTheme,
  hostTheme: null,
  hostStyleVars: null,
  activeTab: "observations",
  query: "",
  project: "",
  obsType: "",
  rows: [],
  summaries: [],
  workStateEntries: [],
  projects: [],
  selected: null,
  selectedSummary: null,
  timeline: [],
  timelineAnchorId: null,
  timelineLoading: false,
  timelineError: "",
  totalObservations: 0,
  totalSessions: 0,
  totalSummaries: 0,
  totalWorkState: 0,
  totalToolEvents: 0,
  sbDecisionsCount: 0,
  sbPendingCount: 0,
  sbActiveCards: 0,
  sbTotalCards: 0,
  status: I18N.en.statusReady,
  canUpdateContext: false,
};

let timelineSeq = 0;

const app = new App({ name: "agy-mem", version: "1.0.0" }, {});

const $ = <T extends HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing DOM node #${id}`);
  return el as T;
};

function t(): I18nCopy {
  return I18N[state.lang];
}

function setStatus(msg: string): void {
  state.status = msg;
  const textEl = document.getElementById("status-text");
  if (textEl) {
    textEl.textContent = msg;
  } else {
    $("status-banner").textContent = msg;
  }
}

function errorDetail(err: unknown): string {
  if (err instanceof Error && err.message) return err.message;
  if (typeof err === "string" && err.trim()) return err.trim();
  return "unexpected error";
}

function toolResultError(res: {
  isError?: boolean;
  structuredContent?: unknown;
  content?: unknown;
}): string | null {
  const sc = res.structuredContent as { error?: unknown } | undefined;
  if (sc && typeof sc.error === "string" && sc.error.trim()) {
    return sc.error.trim();
  }
  if (res.isError) {
    if (Array.isArray(res.content)) {
      const first = res.content.find(
        (c): c is { text: string } =>
          typeof c === "object" &&
          c !== null &&
          "text" in c &&
          typeof (c as { text?: unknown }).text === "string"
      );
      if (first?.text) return first.text;
    }
    return "Server tool returned an error.";
  }
  return null;
}

function isSwitchboardTab(tab: ActiveTab): boolean {
  return tab === "sb_auto" || tab === "sb_manual";
}

function isValidActiveTab(value: string | undefined): value is ActiveTab {
  return (
    value === "observations" ||
    value === "sessions" ||
    value === "work_state" ||
    value === "sb_auto" ||
    value === "sb_manual"
  );
}

function renderSwitchboardTabBadges(): void {
  const copy = t();
  const decEl = document.getElementById("tab-count-sb-decisions");
  if (decEl) {
    decEl.textContent = copy.sbDecisionsBadge(state.sbDecisionsCount);
  }
  const pendEl = document.getElementById("tab-count-sb-pending");
  if (pendEl) {
    pendEl.textContent = copy.sbPendingBadge(state.sbPendingCount);
    pendEl.classList.toggle("hidden", state.sbPendingCount <= 0);
  }
  const manEl = document.getElementById("tab-count-sb-manual");
  if (manEl) {
    const unit = state.lang === "ar" ? "نشط" : "active";
    manEl.innerHTML = `<span dir="ltr">${state.sbActiveCards}/${state.sbTotalCards}</span> ${escapeHtml(unit)}`;
    manEl.setAttribute("aria-label", copy.sbManualBadge(state.sbActiveCards, state.sbTotalCards));
  }
}

const sessionDossier = createSessionDossierController({
  app,
  getLang: () => state.lang,
  getCanUpdateContext: () => state.canUpdateContext,
  setStatus,
  escapeHtml,
  errorDetail,
  toolResultError,
  formatDisplayDate,
  openFileInSidePane,
  renderSummaryGrid: (item) => {
    const copy = t();
    return `<div class="summary-grid">
      ${renderSummaryBlock(copy.request, "request", item.request)}
      ${renderSummaryBlock(copy.completed, "completed", item.completed)}
      ${renderSummaryBlock(copy.learned, "learned", item.learned)}
      ${renderSummaryBlock(copy.nextSteps, "next", item.next_steps)}
    </div>`;
  },
  renderEditedFilesSection: (filesEdited) =>
    filesEdited.length
      ? `<h3 class="section-heading">${sectionIconSvg("files")}<span>${escapeHtml(t().editedFilesHeading)} (${filesEdited.length})</span></h3>
         <div class="file-list" id="session-file-list"></div>`
      : "",
  bindEditedFileChips: (container) => {
    if (container && state.selectedSummary?.files_edited?.length) {
      appendFileChips(container, state.selectedSummary.files_edited);
    }
  },
});

const switchboardTab = createSwitchboardTab({
  app,
  getLang: () => state.lang,
  isVisible: () => isSwitchboardTab(state.activeTab),
  setStatus,
  escapeHtml,
  errorDetail,
  toolResultError,
  onBadgeSummaryChanged: (summary) => {
    state.sbDecisionsCount = summary.decisionsCount;
    state.sbPendingCount = summary.pendingCount;
    state.sbActiveCards = summary.activeCards;
    state.sbTotalCards = summary.totalCards;
    renderSwitchboardTabBadges();
  },
});

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDisplayDate(iso: string | undefined, includeTime = false): string {
  if (!iso) return "";
  const raw = iso.trim();
  if (!raw) return "";
  try {
    const parsed = /^\d{4}-\d{2}-\d{2}$/.test(raw)
      ? new Date(`${raw}T00:00:00Z`)
      : new Date(raw);
    if (Number.isNaN(parsed.getTime())) {
      return includeTime ? raw.slice(0, 16).replace("T", " ") : raw.slice(0, 10);
    }
    const locale = state.lang === "ar" ? "ar-u-ca-gregory-nu-latn" : "en-US";
    const opts: Intl.DateTimeFormatOptions = includeTime
      ? { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false }
      : { year: "numeric", month: "short", day: "numeric" };
    return new Intl.DateTimeFormat(locale, opts).format(parsed);
  } catch {
    return includeTime ? raw.slice(0, 16).replace("T", " ") : raw.slice(0, 10);
  }
}

function syncThemeToggleChrome(): void {
  const copy = t();
  const iconEl = document.getElementById("theme-icon");
  if (iconEl) {
    iconEl.innerHTML = state.theme === "dark" ? THEME_SUN_PATHS : THEME_MOON_PATHS;
  }
  const btn = document.getElementById("btn-theme");
  if (btn) {
    btn.setAttribute(
      "aria-label",
      state.theme === "dark" ? copy.themeSwitchToLight : copy.themeSwitchToDark
    );
  }
  const metaTheme = document.getElementById("meta-theme-color");
  if (metaTheme) {
    metaTheme.setAttribute("content", state.theme === "dark" ? "#0b0c10" : "#f8f9fb");
  }
}

function applyTheme(theme: UiTheme, fromHost = false): void {
  state.theme = theme;
  applyDocumentTheme(theme);

  if (state.hostStyleVars) {
    if (fromHost || state.hostTheme === null || state.hostTheme === theme) {
      applyHostStyleVariables(state.hostStyleVars);
    } else {
      for (const key of Object.keys(state.hostStyleVars)) {
        document.documentElement.style.removeProperty(key);
      }
    }
  }
  syncThemeToggleChrome();
}

function setComposerOpen(open: boolean): void {
  const drawer = $("composer");
  drawer.classList.toggle("hidden", !open);
  const expanded = String(open);
  $("btn-toggle-new").setAttribute("aria-expanded", expanded);
  $("btn-capsule-new").setAttribute("aria-expanded", expanded);
  $("btn-capsule-compose-pill").setAttribute("aria-expanded", expanded);
  if (open) {
    const projField = $<HTMLInputElement>("new-project");
    if (!projField.value.trim() && state.project) {
      projField.placeholder = state.project;
    }
    $<HTMLInputElement>("new-title").focus();
  }
}

function toFileUri(rawPath: string): string | null {
  const cleaned = rawPath.trim();
  if (!cleaned) return null;
  if (cleaned.startsWith("file://")) return cleaned;
  const normalized = cleaned.replaceAll("\\", "/");
  if (/^[A-Za-z]:\//.test(normalized)) {
    return `file:///${encodeURI(normalized)}`;
  }
  if (normalized.startsWith("/")) {
    return `file://${encodeURI(normalized)}`;
  }
  return null;
}

async function openFileInSidePane(filePath: string): Promise<void> {
  const uri = toFileUri(filePath);
  if (!uri) {
    setStatus(`Relative path cannot be opened directly: ${filePath}`);
    return;
  }
  try {
    await app.request(
      {
        method: "com.google.antigravity/toggle-aux-pane",
        params: { tabType: "fileView", uri },
      },
      { parse: (v: unknown) => v } as never
    );
    setStatus(`Opened ${filePath}`);
  } catch (err) {
    setStatus(`Could not open ${filePath} in side pane (${errorDetail(err)}).`);
  }
}

function appendFileChips(container: HTMLElement, files: string[]): void {
  container.innerHTML = "";
  for (const filePath of files) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "file-chip";
    chip.setAttribute("translate", "no");
    chip.innerHTML = `${FILE_ICON_SVG}<span>${escapeHtml(filePath)}</span>`;
    chip.addEventListener("click", () => {
      void openFileInSidePane(filePath);
    });
    container.appendChild(chip);
  }
}

function wireTwoStepDelete(
  btn: HTMLButtonElement | null,
  defaultLabel: string,
  recordId: number,
  onConfirm: () => Promise<void>
): void {
  if (!btn) return;
  let armed = false;
  let timer: number | undefined;

  const disarm = () => {
    armed = false;
    window.clearTimeout(timer);
    btn.classList.remove("is-confirming");
    btn.textContent = defaultLabel;
  };

  btn.addEventListener("agy-disarm", disarm);

  btn.addEventListener("click", async () => {
    if (!armed) {
      armed = true;
      btn.classList.add("is-confirming");
      btn.textContent = t().confirmDelete;
      setStatus(t().statusConfirmDelete(recordId));
      timer = window.setTimeout(disarm, 4000);
      return;
    }
    window.clearTimeout(timer);
    btn.disabled = true;
    try {
      await onConfirm();
    } finally {
      if (btn.isConnected) {
        btn.disabled = false;
        disarm();
      }
    }
  });
}

function applyLanguageChrome(): void {
  const copy = t();
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";

  $("skip-link").textContent = copy.skipLink;
  $("btn-lang").textContent = copy.langToggle;
  $("btn-lang").setAttribute("aria-label", copy.langToggleLabel);
  $("search-input").setAttribute("aria-label", copy.searchLabel);
  $("btn-clear-search").setAttribute("aria-label", copy.clearSearchLabel);
  $("project-select").setAttribute("aria-label", copy.projectFilterLabel);
  $("btn-capsule-new").setAttribute("aria-label", copy.saveMemory);
  $("label-obs-unit").textContent = copy.obsUnit;
  $("label-sessions-unit").textContent = copy.sessionsUnit;
  $("label-summaries-unit").textContent = copy.summariesUnit;
  $("btn-refresh-text").textContent = copy.refresh;
  $("btn-toggle-new-text").textContent = copy.saveMemory;
  $("capsule-compose-text").textContent = copy.capsuleCompose;

  $("tab-label-observations").textContent = copy.tabObservations;
  $("tab-label-sessions").textContent = copy.tabSessions;
  $("tab-label-work-state").textContent = copy.tabWorkState;
  $("tab-label-sb-auto").textContent = copy.tabSbAuto;
  $("tab-label-sb-manual").textContent = copy.tabSbManual;
  renderSwitchboardTabBadges();
  switchboardTab.setLang(state.lang);

  $("composer-title-text").textContent = copy.composerTitle;
  $("composer-hint-text").textContent = copy.composerHint;
  $<HTMLInputElement>("new-title").placeholder = copy.titlePlaceholder;
  $<HTMLInputElement>("new-project").placeholder = copy.projectPlaceholder;
  $<HTMLTextAreaElement>("new-body").placeholder = copy.bodyPlaceholder;
  $("btn-save-new").textContent = copy.saveToVault;
  $("btn-cancel-new").textContent = copy.cancel;

  $("ws-form-title").textContent = copy.wsFormTitle;
  $("ws-form-hint").textContent = copy.wsFormHint;
  $("ws-label-project").textContent = copy.wsProjectLabel;
  $<HTMLInputElement>("ws-project").placeholder = copy.wsProjectPlaceholder;
  $("ws-label-list").textContent = copy.wsListLabel;
  $<HTMLInputElement>("ws-list-name").placeholder = copy.wsListPlaceholder;
  $("ws-label-fields").textContent = copy.wsFieldsLabel;
  $<HTMLTextAreaElement>("ws-fields").placeholder = copy.wsFieldsPlaceholder;
  $("btn-ws-save-text").textContent = copy.wsSave;
  $("btn-ws-clear").textContent = copy.wsClear;

  const newTypeSel = $<HTMLSelectElement>("new-type");
  Array.from(newTypeSel.options).forEach((opt) => {
    opt.textContent = copy.typeLabels[opt.value] || opt.value;
  });

  syncThemeToggleChrome();
  renderProjects();
  renderTypeBar();
  renderActiveTab();
}

function renderProjects(): void {
  const sel = $<HTMLSelectElement>("project-select");
  const current = state.project;
  sel.innerHTML = `<option value="">${escapeHtml(t().allProjects)}</option>`;
  let matched = current === "";
  for (const p of state.projects) {
    const opt = document.createElement("option");
    opt.value = p.project;
    opt.textContent = `${p.project} (${p.observation_count})`;
    if (p.project === current) {
      opt.selected = true;
      matched = true;
    }
    sel.appendChild(opt);
  }
  if (current && !matched) {
    const opt = document.createElement("option");
    opt.value = current;
    opt.textContent = current;
    opt.selected = true;
    sel.appendChild(opt);
  }
}

function renderTypeBar(): void {
  const bar = $("type-bar");
  const copy = t();
  bar.innerHTML = "";
  for (const obsType of OBS_TYPES) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "pill";
    btn.setAttribute("aria-pressed", String(state.obsType === obsType));
    const label = copy.typeLabels[obsType] || obsType;
    const dotColor = TYPE_COLOR_VARS[obsType] || "var(--accent)";
    btn.innerHTML = `<span class="type-dot" style="background-color:${dotColor}" aria-hidden="true"></span><span>${escapeHtml(label)}</span>`;
    btn.addEventListener("click", () => {
      state.obsType = obsType;
      renderTypeBar();
      void runObservationSearch();
    });
    bar.appendChild(btn);
  }
}

function renderStats(): void {
  $("brand-count").textContent = `${state.rows.length} / ${state.totalObservations}`;
  const sessEl = document.getElementById("stat-sessions");
  if (sessEl) sessEl.textContent = String(state.totalSessions);
  const sumEl = document.getElementById("stat-summaries");
  if (sumEl) sumEl.textContent = String(state.totalSummaries);

  const tabObs = document.getElementById("tab-count-observations");
  if (tabObs) tabObs.textContent = String(state.totalObservations);
  const tabSess = document.getElementById("tab-count-sessions");
  if (tabSess) tabSess.textContent = String(state.totalSummaries);
  const tabWs = document.getElementById("tab-count-work-state");
  if (tabWs) tabWs.textContent = String(state.totalWorkState);
}

function updateTabChrome(): void {
  const buttons = document.querySelectorAll<HTMLButtonElement>(".tab-btn[data-tab]");
  buttons.forEach((btn) => {
    const isActive = btn.dataset.tab === state.activeTab;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-selected", String(isActive));
    btn.tabIndex = isActive ? 0 : -1;
  });

  const isSb = isSwitchboardTab(state.activeTab);
  $("memory-prompt-capsule").classList.toggle("hidden", isSb);
  $("type-bar-wrap").classList.toggle("hidden", state.activeTab !== "observations");
  $("workbench").classList.toggle(
    "hidden",
    state.activeTab === "work_state" || isSb
  );
  $("work-state-view").classList.toggle("hidden", state.activeTab !== "work_state");
  $("skills-view").classList.toggle("hidden", !isSb);

  const searchInput = $<HTMLInputElement>("search-input");
  searchInput.placeholder = t().searchPlaceholders[state.activeTab];
  $("btn-clear-search").classList.toggle("hidden", state.query.length === 0);
}

function renderActiveTab(): void {
  renderStats();
  updateTabChrome();
  if (state.activeTab === "observations") {
    renderObservationLedger();
    renderObservationDetail();
  } else if (state.activeTab === "sessions") {
    renderSessionsLedger();
    renderSessionDetail();
  } else if (state.activeTab === "work_state") {
    renderWorkStateList();
  }
}

/* ---------------- Tab 1: Observations + Chronological Timeline ---------------- */

function renderObservationLedger(): void {
  const pane = $("ledger-pane");
  const copy = t();
  renderStats();

  if (state.rows.length === 0) {
    pane.innerHTML = `
      <div class="empty-state">
        ${emptyGlyphSvg()}
        <h2>${escapeHtml(copy.noObsTitle)}</h2>
        <p>${escapeHtml(copy.noObsBody)}</p>
      </div>`;
    return;
  }

  pane.innerHTML = "";
  for (const row of state.rows) {
    const typeLabel = copy.typeLabels[row.obs_type] || row.obs_type;
    const dotColor = TYPE_COLOR_VARS[row.obs_type] || "var(--accent)";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ledger-row" + (state.selected?.id === row.id ? " selected" : "");
    btn.dataset.type = row.obs_type;
    btn.innerHTML = `
      <div class="row-icon-col" aria-hidden="true">${categoryIconSvg(row.obs_type)}</div>
      <div class="row-content">
        <p class="row-title" dir="auto">${escapeHtml(row.title)}</p>
        ${row.snippet ? `<p class="row-snippet" dir="auto">${escapeHtml(row.snippet)}</p>` : ""}
        <div class="row-meta">
          <span class="row-id tabular-nums" translate="no">#${row.id}</span>
          <span class="row-type-tag">
            <span class="type-dot" style="background-color:${dotColor}" aria-hidden="true"></span>
            <span>${escapeHtml(typeLabel)}</span>
          </span>
          <span class="row-project" translate="no">${escapeHtml(row.project)}</span>
          <span class="row-date tabular-nums">${escapeHtml(formatDisplayDate(row.created_at))}</span>
        </div>
      </div>
    `;
    btn.addEventListener("click", () => {
      void loadObservation(row.id);
    });
    pane.appendChild(btn);
  }
}

function renderTimelineSection(): void {
  const container = document.getElementById("timeline-container");
  const item = state.selected;
  if (!container || !item || state.activeTab !== "observations") return;

  const copy = t();
  const countLabel = state.timelineLoading
    ? "…"
    : `${state.timeline.length} ${state.timeline.length === 1 ? copy.timelineNodeUnit : copy.timelineNodesUnit}`;

  let bodyHtml = "";
  if (state.timelineLoading) {
    bodyHtml = `<p class="timeline-note">${escapeHtml(copy.timelineLoading)}</p>`;
  } else if (state.timelineError) {
    bodyHtml = `<p class="timeline-note">${escapeHtml(state.timelineError)}</p>`;
  } else if (state.timeline.length === 0) {
    bodyHtml = `<p class="timeline-note">${escapeHtml(copy.timelineEmpty)}</p>`;
  } else {
    bodyHtml = `<div class="timeline-track" id="timeline-track"></div>`;
  }

  container.innerHTML = `
    <div class="timeline-heading-row">
      <h3 class="section-heading">${sectionIconSvg("timeline")}<span>${escapeHtml(copy.timelineTitle)}</span></h3>
      <span class="timeline-count-pill tabular-nums">${escapeHtml(countLabel)}</span>
    </div>
    ${bodyHtml}
  `;

  const track = document.getElementById("timeline-track");
  if (!track) return;

  for (const node of state.timeline) {
    const isAnchor = Boolean(node.is_anchor || node.id === item.id);
    const nodeColor = TYPE_COLOR_VARS[node.obs_type] || "var(--accent)";
    const typeLabel = copy.typeLabels[node.obs_type] || node.obs_type;
    const el = document.createElement(isAnchor ? "div" : "button");
    if (el instanceof HTMLButtonElement) {
      el.type = "button";
    }
    el.className = "timeline-node" + (isAnchor ? " is-anchor" : "");
    el.style.setProperty("--tl-accent", nodeColor);
    if (isAnchor) {
      el.setAttribute("aria-current", "true");
    }

    el.innerHTML = `
      <div class="tl-rail" aria-hidden="true"><span class="tl-dot"></span></div>
      <div class="tl-body">
        <div class="tl-meta">
          <span class="row-id tabular-nums" translate="no">#${node.id}</span>
          <span class="row-type-tag">
            <span class="type-dot" style="background-color:${nodeColor}" aria-hidden="true"></span>
            <span>${escapeHtml(typeLabel)}</span>
          </span>
          ${isAnchor ? `<span class="tl-anchor-pill">${escapeHtml(copy.anchorBadge)}</span>` : `<span class="tl-jump">${escapeHtml(copy.jumpLabel)}</span>`}
          <span class="row-date tabular-nums">${escapeHtml(formatDisplayDate(node.created_at, true))}</span>
        </div>
        <p class="tl-title" dir="auto">${escapeHtml(node.title)}</p>
        ${node.snippet ? `<p class="tl-snippet" dir="auto">${escapeHtml(node.snippet)}</p>` : ""}
      </div>
    `;

    if (!isAnchor) {
      el.addEventListener("click", () => {
        $("detail-pane").scrollTop = 0;
        void loadObservation(node.id);
      });
    }
    track.appendChild(el);
  }

  if (state.timeline.length === 1) {
    const hint = document.createElement("p");
    hint.className = "timeline-note";
    hint.textContent = copy.timelineSingleHint;
    container.appendChild(hint);
  }
}

function renderObservationDetail(): void {
  const pane = $("detail-pane");
  const workbench = $("workbench");
  const item = state.selected;
  const copy = t();

  if (!item) {
    pane.classList.add("empty-mobile");
    workbench.classList.remove("showing-detail");
    pane.innerHTML = `
      <div class="empty-state">
        ${emptyGlyphSvg()}
        <h2>${escapeHtml(copy.selectObsTitle)}</h2>
        <p>${escapeHtml(copy.selectObsBody)}</p>
      </div>`;
    return;
  }

  pane.classList.remove("empty-mobile");
  workbench.classList.add("showing-detail");

  const facts = Array.isArray(item.facts) ? item.facts : [];
  const files = Array.isArray(item.files) ? item.files : [];

  const factsHtml = facts.length
    ? `<h3 class="section-heading">${sectionIconSvg("facts")}<span>${escapeHtml(copy.keyFacts)}</span></h3>
       <ul class="fact-list">${facts
         .map((f) => `<li class="fact-item"><span class="fact-dot" aria-hidden="true"></span><span dir="auto">${escapeHtml(f)}</span></li>`)
         .join("")}</ul>`
    : "";

  const filesHtml = files.length
    ? `<h3 class="section-heading">${sectionIconSvg("files")}<span>${escapeHtml(copy.linkedFiles)}</span></h3>
       <div class="file-list" id="file-list"></div>`
    : "";

  const dotColor = TYPE_COLOR_VARS[item.obs_type] || "var(--accent)";
  const typeLabel = copy.typeLabels[item.obs_type] || item.obs_type;

  pane.innerHTML = `
    <article class="detail-card" data-type="${escapeHtml(item.obs_type)}">
      <div class="detail-header">
        <button type="button" class="btn btn-ghost back-mobile" id="btn-back">${escapeHtml(copy.back)}</button>
        <span class="row-id tabular-nums" translate="no">#${item.id}</span>
        <span class="detail-badge">
          <span class="type-dot" style="background-color:${dotColor}" aria-hidden="true"></span>
          <span>${escapeHtml(typeLabel)}</span>
        </span>
        <span class="row-project" translate="no">${escapeHtml(item.project)}</span>
        <span class="row-date tabular-nums">${escapeHtml(formatDisplayDate(item.created_at, true))}</span>
      </div>
      <h2 class="detail-title" dir="auto">${escapeHtml(item.title)}</h2>
      <p class="detail-body" dir="auto">${escapeHtml(item.narrative || item.summary || copy.noDetails)}</p>
      ${factsHtml}
      ${filesHtml}
      <section class="timeline-section" id="timeline-container" aria-label="Chronological timeline"></section>
      <div class="action-bar">
        ${state.canUpdateContext ? `<button type="button" class="btn btn-primary" id="btn-attach">${escapeHtml(copy.attach)}</button>` : ""}
        <button type="button" class="btn btn-danger" id="btn-delete">${escapeHtml(copy.deleteRecord)}</button>
      </div>
    </article>
  `;

  document.getElementById("btn-back")?.addEventListener("click", () => {
    state.selected = null;
    state.timeline = [];
    state.timelineAnchorId = null;
    renderObservationDetail();
    renderObservationLedger();
  });

  if (files.length) {
    appendFileChips($("file-list"), files);
  }

  renderTimelineSection();

  document.getElementById("btn-attach")?.addEventListener("click", async () => {
    const contextText = [
      `[agy-mem #${item.id} | ${item.project} | ${item.obs_type}] ${item.title}`,
      item.narrative || item.summary,
      facts.length ? `Facts: ${facts.join("; ")}` : "",
      files.length ? `Files: ${files.join(", ")}` : "",
    ]
      .filter(Boolean)
      .join("\n");
    try {
      await app.updateModelContext({
        content: [{ type: "text", text: contextText }],
      });
      setStatus(copy.statusAttached(item.id));
    } catch (err) {
      setStatus(`Could not attach context (${errorDetail(err)}).`);
    }
  });

  wireTwoStepDelete(
    document.getElementById("btn-delete") as HTMLButtonElement | null,
    copy.deleteRecord,
    item.id,
    async () => {
      try {
        const res = await app.callServerTool({
          name: "app_delete_observation",
          arguments: { id: item.id },
        });
        const errMsg = toolResultError(res);
        if (errMsg) {
          setStatus(`Failed to delete #${item.id}: ${errMsg}`);
          return;
        }
        state.selected = null;
        state.timeline = [];
        state.timelineAnchorId = null;
        setStatus(copy.statusDeleted(item.id));
        await runObservationSearch();
      } catch (err) {
        setStatus(`Failed to delete record (${errorDetail(err)}).`);
      }
    }
  );
}

/* ---------------- Tab 2: Sessions (2x2 Summary Grid) ---------------- */

function renderSessionsLedger(): void {
  const pane = $("ledger-pane");
  const copy = t();
  renderStats();

  if (state.summaries.length === 0) {
    pane.innerHTML = `
      <div class="empty-state">
        ${emptyGlyphSvg()}
        <h2>${escapeHtml(copy.noSessionsTitle)}</h2>
        <p>${escapeHtml(copy.noSessionsBody)}</p>
      </div>`;
    return;
  }

  pane.innerHTML = "";
  for (const summary of state.summaries) {
    const filesEdited = Array.isArray(summary.files_edited) ? summary.files_edited : [];
    const reqPreview = (summary.request || "").trim() || (summary.completed || "").trim() || `Session #${summary.id}`;
    const snippetSource =
      (summary.request || "").trim()
        ? (summary.completed || summary.learned || summary.next_steps || "").trim()
        : (summary.learned || summary.next_steps || "").trim();

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ledger-row" + (state.selectedSummary?.id === summary.id ? " selected" : "");
    btn.dataset.type = "session";
    btn.innerHTML = `
      <div class="row-icon-col" aria-hidden="true">${categoryIconSvg("session")}</div>
      <div class="row-content">
        <p class="row-title" dir="auto">${escapeHtml(reqPreview)}</p>
        ${snippetSource ? `<p class="row-snippet" dir="auto">${escapeHtml(snippetSource)}</p>` : ""}
        <div class="row-meta">
          <span class="row-id tabular-nums" translate="no">#${summary.id}</span>
          <span class="row-type-tag">
            <span class="type-dot" style="background-color:var(--cat-session)" aria-hidden="true"></span>
            <span>${escapeHtml(copy.sessionBadge)}</span>
          </span>
          <span class="row-project" translate="no">${escapeHtml(summary.project)}</span>
          <span class="row-files-badge tabular-nums">${FILE_ICON_SVG}<span>${filesEdited.length} ${escapeHtml(filesEdited.length === 1 ? copy.fileLabel : copy.filesLabel)}</span></span>
          <span class="row-date tabular-nums">${escapeHtml(formatDisplayDate(summary.created_at))}</span>
        </div>
      </div>
    `;
    btn.addEventListener("click", () => {
      state.selectedSummary = summary;
      renderSessionsLedger();
      renderSessionDetail();
      void sessionDossier.load(summary.conversation_id);
      setStatus(copy.statusViewing(summary.id));
    });
    pane.appendChild(btn);
  }
}

function renderSummaryBlock(
  label: string,
  iconKind: "request" | "completed" | "learned" | "next",
  content: string
): string {
  const cleaned = (content || "").trim();
  const bodyHtml = cleaned
    ? `<p class="summary-block-body" dir="auto">${escapeHtml(cleaned)}</p>`
    : `<p class="summary-empty">${escapeHtml(t().noneRecorded)}</p>`;
  return `
    <div class="summary-block">
      <h3 class="summary-block-title">${sectionIconSvg(iconKind)}<span>${escapeHtml(label)}</span></h3>
      ${bodyHtml}
    </div>
  `;
}

function renderSessionDetail(): void {
  const pane = $("detail-pane");
  const workbench = $("workbench");
  const item = state.selectedSummary;
  const copy = t();

  if (!item) {
    pane.classList.add("empty-mobile");
    workbench.classList.remove("showing-detail");
    pane.innerHTML = `
      <div class="empty-state">
        ${emptyGlyphSvg()}
        <h2>${escapeHtml(copy.selectSessionTitle)}</h2>
        <p>${escapeHtml(copy.selectSessionBody)}</p>
      </div>`;
    return;
  }

  pane.classList.remove("empty-mobile");
  workbench.classList.add("showing-detail");

  const filesEdited = Array.isArray(item.files_edited) ? item.files_edited : [];
  const headingTitle = (item.request || "").trim() || `Session #${item.id}`;
  const shortConv = (item.conversation_id || "").trim();
  const convBadge = shortConv
    ? `<span class="conv-badge" translate="no" dir="ltr" title="${escapeHtml(shortConv)}">${escapeHtml(shortConv.slice(0, 12))}</span>`
    : "";

  pane.innerHTML = `
    <article class="detail-card" data-type="session">
      <div class="detail-header">
        <button type="button" class="btn btn-ghost back-mobile" id="btn-session-back">${escapeHtml(copy.back)}</button>
        <span class="row-id tabular-nums" translate="no" dir="ltr">#${item.id}</span>
        <span class="detail-badge">
          <span class="type-dot" style="background-color:var(--cat-session)" aria-hidden="true"></span>
          <span>${escapeHtml(copy.sessionBadge)}</span>
        </span>
        <span class="row-project" translate="no" dir="ltr">${escapeHtml(item.project)}</span>
        ${convBadge}
        <span class="row-date tabular-nums" dir="ltr">${escapeHtml(formatDisplayDate(item.created_at, true))}</span>
      </div>
      <h2 class="detail-title" dir="auto">${escapeHtml(headingTitle)}</h2>
      <div id="session-dossier-root"></div>
    </article>
  `;

  document.getElementById("btn-session-back")?.addEventListener("click", () => {
    state.selectedSummary = null;
    renderSessionDetail();
    renderSessionsLedger();
  });

  const dossierRoot = document.getElementById("session-dossier-root");
  if (dossierRoot) {
    sessionDossier.renderInto(dossierRoot, item);
  }
}

/* ---------------- Tab 3: Work State ---------------- */

function parseWorkStateFields(raw: string): { fields?: Record<string, unknown>; error?: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { error: "Enter fields as JSON object, key=value lines, or plain note text." };
  }

  if (trimmed.startsWith("{")) {
    try {
      const parsed: unknown = JSON.parse(trimmed);
      if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { error: "JSON fields must be an object ({ ... })." };
      }
      const obj = parsed as Record<string, unknown>;
      if (Object.keys(obj).length === 0) {
        return { error: "JSON object must contain at least one key." };
      }
      return { fields: obj };
    } catch (err) {
      return { error: `Invalid JSON object: ${errorDetail(err)}` };
    }
  }

  const lines = trimmed
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);

  const kv: Record<string, unknown> = {};
  const extraNotes: string[] = [];

  for (const line of lines) {
    const eqIdx = line.indexOf("=");
    if (eqIdx > 0) {
      const key = line.slice(0, eqIdx).trim();
      const val = line.slice(eqIdx + 1).trim();
      if (key) {
        kv[key] = val;
        continue;
      }
    }
    extraNotes.push(line);
  }

  if (Object.keys(kv).length > 0) {
    if (extraNotes.length > 0) {
      const joined = extraNotes.join("\n");
      kv.note = typeof kv.note === "string" && kv.note ? `${kv.note}\n${joined}` : joined;
    }
    return { fields: kv };
  }

  return { fields: { note: trimmed } };
}

function filterWorkStateEntries(entries: WorkStateRow[], query: string): WorkStateRow[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return entries;
  return entries.filter((entry) => {
    if ((entry.project || "").toLowerCase().includes(needle)) return true;
    if ((entry.list_name || "").toLowerCase().includes(needle)) return true;
    try {
      return JSON.stringify(entry.fields ?? {}).toLowerCase().includes(needle);
    } catch (err) {
      setStatus(`Warning: could not inspect entry #${entry.id} (${errorDetail(err)}).`);
      return false;
    }
  });
}

function formatWorkStateValue(val: unknown): { text: string; isJson: boolean } {
  if (typeof val === "string") return { text: val, isJson: false };
  if (typeof val === "number" || typeof val === "boolean") {
    return { text: String(val), isJson: true };
  }
  if (val === null || val === undefined) return { text: "null", isJson: true };
  try {
    return { text: JSON.stringify(val, null, 2), isJson: true };
  } catch (err) {
    return { text: `[unserializable: ${errorDetail(err)}]`, isJson: true };
  }
}

function renderWorkStateList(): void {
  const pane = $("ws-list-pane");
  const copy = t();
  renderStats();

  const filtered = filterWorkStateEntries(state.workStateEntries, state.query);
  pane.innerHTML = "";

  const header = document.createElement("div");
  header.className = "ws-list-header";
  const noun = filtered.length === 1 ? copy.wsEntrySingular : copy.wsEntryPlural;
  const scopeLabel = state.project || copy.allProjects;
  header.innerHTML = `<span class="tabular-nums">${filtered.length} ${escapeHtml(noun)}</span><span class="timeline-count-pill">${escapeHtml(scopeLabel)}</span>`;
  pane.appendChild(header);

  if (filtered.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.innerHTML = `
      ${emptyGlyphSvg()}
      <h2>${escapeHtml(copy.wsEmptyTitle)}</h2>
      <p>${escapeHtml(copy.wsEmptyBody)}</p>
    `;
    pane.appendChild(empty);
    return;
  }

  for (const entry of filtered) {
    const card = document.createElement("article");
    card.className = "ws-card";

    const fieldsObj =
      entry.fields && typeof entry.fields === "object" && !Array.isArray(entry.fields)
        ? entry.fields
        : { value: entry.fields };
    const kvEntries = Object.entries(fieldsObj);

    const fieldsHtml = kvEntries.length
      ? kvEntries
          .map(([k, v]) => {
            const formatted = formatWorkStateValue(v);
            return `
              <div class="ws-kv-row">
                <span class="ws-kv-key" translate="no" dir="auto">${escapeHtml(k)}</span>
                <p class="ws-kv-val${formatted.isJson ? " is-json" : ""}" dir="auto">${escapeHtml(formatted.text)}</p>
              </div>
            `;
          })
          .join("")
      : `<div class="ws-kv-row"><span class="ws-kv-key" translate="no">fields</span><p class="ws-kv-val is-json">{}</p></div>`;

    card.innerHTML = `
      <div class="ws-card-head">
        <span class="row-id tabular-nums" translate="no">#${entry.id}</span>
        <span class="ws-list-pill" translate="no">${escapeHtml(entry.list_name)}</span>
        <span class="row-project" translate="no">${escapeHtml(entry.project)}</span>
        <span class="row-date tabular-nums">${escapeHtml(formatDisplayDate(entry.updated_at, true))}</span>
      </div>
      <div class="ws-fields-grid">${fieldsHtml}</div>
      <div class="ws-card-actions">
        ${state.canUpdateContext ? `<button type="button" class="btn btn-ghost btn-sm" data-action="attach">${escapeHtml(copy.attachShort)}</button>` : ""}
        <button type="button" class="btn btn-danger btn-sm" data-action="delete">${escapeHtml(copy.deleteShort)}</button>
      </div>
    `;

    card.querySelector<HTMLButtonElement>('[data-action="attach"]')?.addEventListener("click", async () => {
      const contextText = `[agy-mem work_state #${entry.id} | ${entry.project} | ${entry.list_name}]\n${JSON.stringify(fieldsObj, null, 2)}`;
      try {
        await app.updateModelContext({
          content: [{ type: "text", text: contextText }],
        });
        setStatus(copy.statusAttached(entry.id));
      } catch (err) {
        setStatus(`Could not attach work state (${errorDetail(err)}).`);
      }
    });

    wireTwoStepDelete(
      card.querySelector<HTMLButtonElement>('[data-action="delete"]'),
      copy.deleteShort,
      entry.id,
      async () => {
        await deleteWorkState(entry.id);
      }
    );

    pane.appendChild(card);
  }
}

/* ---------------- Hydration & Backend Calls ---------------- */

function hydrateFromStructured(
  data: Record<string, unknown> | undefined,
  isInitialPanel = false
): void {
  if (!data) return;

  if (isInitialPanel) {
    if (typeof data.query === "string") {
      state.query = data.query;
      $<HTMLInputElement>("search-input").value = data.query;
    }
    if (typeof data.project === "string") {
      state.project = data.project;
    }
  }

  if (Array.isArray(data.results)) {
    state.rows = data.results as MemoryIndexRow[];
  }
  if (Array.isArray(data.summaries)) {
    state.summaries = data.summaries as SessionSummaryRow[];
    if (state.selectedSummary) {
      const refreshed = state.summaries.find((s) => s.id === state.selectedSummary?.id);
      if (refreshed) state.selectedSummary = refreshed;
    }
  }
  if (Array.isArray(data.work_state)) {
    state.workStateEntries = data.work_state as WorkStateRow[];
  }
  if (Array.isArray(data.entries)) {
    state.workStateEntries = data.entries as WorkStateRow[];
  }
  if (Array.isArray(data.projects)) {
    state.projects = data.projects as ProjectEntry[];
    renderProjects();
  }

  const stats = data.stats as StatsPayload | undefined;
  if (stats) {
    if (typeof stats.observations === "number") state.totalObservations = stats.observations;
    if (typeof stats.sessions === "number") state.totalSessions = stats.sessions;
    if (typeof stats.session_summaries === "number") state.totalSummaries = stats.session_summaries;
    if (typeof stats.work_state === "number") {
      state.totalWorkState = stats.work_state;
    } else if (Array.isArray(data.work_state)) {
      state.totalWorkState = data.work_state.length;
    }
    if (typeof stats.tool_events === "number") state.totalToolEvents = stats.tool_events;
  }

  renderActiveTab();
}

async function runObservationSearch(): Promise<void> {
  const copy = t();
  setStatus(copy.statusSearching);
  try {
    const res = await app.callServerTool({
      name: "app_query_memory",
      arguments: {
        query: state.query,
        project: state.project,
        obs_type: state.obsType,
        limit: 40,
        offset: 0,
      },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Search error: ${errMsg}`);
      return;
    }
    hydrateFromStructured(res.structuredContent as Record<string, unknown> | undefined);
    if (state.activeTab === "observations") {
      setStatus(copy.statusLoadedObs(state.rows.length));
    }
  } catch (err) {
    setStatus(`Search request failed (${errorDetail(err)}).`);
  }
}

async function loadTimeline(anchorId: number, project: string): Promise<void> {
  const reqSeq = ++timelineSeq;
  state.timelineAnchorId = anchorId;
  state.timelineLoading = true;
  state.timelineError = "";
  state.timeline = [];
  renderTimelineSection();

  try {
    const res = await app.callServerTool({
      name: "app_get_timeline",
      arguments: {
        anchor_id: anchorId,
        depth_before: 3,
        depth_after: 3,
        project,
      },
    });
    if (reqSeq !== timelineSeq || state.selected?.id !== anchorId) return;

    const errMsg = toolResultError(res);
    if (errMsg) {
      state.timelineLoading = false;
      state.timelineError = errMsg;
      renderTimelineSection();
      setStatus(`Timeline unavailable for #${anchorId}: ${errMsg}`);
      return;
    }

    const sc = res.structuredContent as { timeline?: TimelineNode[] } | undefined;
    state.timeline = Array.isArray(sc?.timeline) ? sc.timeline : [];
    state.timelineLoading = false;
    state.timelineError = "";
    renderTimelineSection();
  } catch (err) {
    if (reqSeq !== timelineSeq || state.selected?.id !== anchorId) return;
    state.timelineLoading = false;
    state.timelineError = `Failed to load timeline (${errorDetail(err)}).`;
    renderTimelineSection();
    setStatus(`Failed to load timeline for #${anchorId}.`);
  }
}

async function loadObservation(id: number): Promise<void> {
  const copy = t();
  setStatus(`#${id}…`);
  try {
    const res = await app.callServerTool({
      name: "app_get_observation",
      arguments: { id },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Could not load #${id}: ${errMsg}`);
      return;
    }
    const sc = res.structuredContent as { observation?: MemoryDetail | null } | undefined;
    state.selected = sc?.observation ?? null;
    if (state.selected) {
      state.timelineAnchorId = state.selected.id;
      state.timelineLoading = true;
      state.timelineError = "";
      state.timeline = [];
    } else {
      state.timeline = [];
      state.timelineAnchorId = null;
      state.timelineLoading = false;
      state.timelineError = "";
    }
    renderObservationLedger();
    renderObservationDetail();
    if (state.selected) {
      setStatus(copy.statusViewing(id));
      void loadTimeline(state.selected.id, state.selected.project);
    } else {
      setStatus(`Record #${id} not found.`);
    }
  } catch (err) {
    setStatus(`Failed to load #${id} (${errorDetail(err)}).`);
  }
}

async function runSummarySearch(): Promise<void> {
  const copy = t();
  setStatus(copy.statusSearching);
  try {
    const res = await app.callServerTool({
      name: "app_query_summaries",
      arguments: {
        query: state.query,
        project: state.project,
        limit: 40,
        offset: 0,
      },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Sessions search error: ${errMsg}`);
      return;
    }
    hydrateFromStructured(res.structuredContent as Record<string, unknown> | undefined);
    if (state.activeTab === "sessions") {
      setStatus(copy.statusLoadedSess(state.summaries.length));
    }
  } catch (err) {
    setStatus(`Failed to load session summaries (${errorDetail(err)}).`);
  }
}

async function runWorkStateQuery(): Promise<void> {
  const copy = t();
  setStatus(copy.statusLoadingVault);
  try {
    const res = await app.callServerTool({
      name: "app_query_work_state",
      arguments: {
        project: state.project,
        list_name: "",
        limit: 50,
      },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Work state error: ${errMsg}`);
      return;
    }
    hydrateFromStructured(res.structuredContent as Record<string, unknown> | undefined);
    if (state.activeTab === "work_state") {
      setStatus(copy.statusLoadedWs(state.workStateEntries.length));
    }
  } catch (err) {
    setStatus(`Failed to load work state (${errorDetail(err)}).`);
  }
}

async function saveNewMemory(): Promise<void> {
  const copy = t();
  const title = $<HTMLInputElement>("new-title").value.trim();
  const narrative = $<HTMLTextAreaElement>("new-body").value.trim();
  const project = $<HTMLInputElement>("new-project").value.trim() || state.project || "global";
  const obsType = $<HTMLSelectElement>("new-type").value;
  if (!title) {
    setStatus(copy.statusEnterTitle);
    $<HTMLInputElement>("new-title").focus();
    return;
  }
  setStatus(copy.statusLoadingVault);
  try {
    const res = await app.callServerTool({
      name: "app_save_observation",
      arguments: { title, text: narrative, project, obs_type: obsType },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Failed to save memory: ${errMsg}`);
      return;
    }
    const sc = res.structuredContent as { id?: number; duplicate?: boolean } | undefined;
    $<HTMLInputElement>("new-title").value = "";
    $<HTMLTextAreaElement>("new-body").value = "";
    setComposerOpen(false);
    setStatus(copy.statusSaved(sc?.id, Boolean(sc?.duplicate)));
    await runObservationSearch();
  } catch (err) {
    setStatus(`Failed to save memory (${errorDetail(err)}).`);
  }
}

async function saveWorkState(ev: SubmitEvent): Promise<void> {
  ev.preventDefault();
  const copy = t();
  const projectInput = $<HTMLInputElement>("ws-project");
  const listInput = $<HTMLInputElement>("ws-list-name");
  const fieldsInput = $<HTMLTextAreaElement>("ws-fields");

  const project = projectInput.value.trim() || state.project || "global";
  const listName = listInput.value.trim();
  if (!listName) {
    setStatus(copy.statusEnterList);
    listInput.focus();
    return;
  }

  const parsed = parseWorkStateFields(fieldsInput.value);
  if (parsed.error || !parsed.fields) {
    setStatus(parsed.error || "Invalid work state fields.");
    fieldsInput.focus();
    return;
  }

  setStatus(copy.statusLoadingVault);
  try {
    const res = await app.callServerTool({
      name: "app_write_work_state",
      arguments: {
        project,
        list_name: listName,
        fields: parsed.fields,
      },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Failed to save work state: ${errMsg}`);
      return;
    }
    const sc = res.structuredContent as { id?: number; duplicate?: boolean } | undefined;
    fieldsInput.value = "";
    listInput.value = "";
    setStatus(copy.statusSaved(sc?.id, Boolean(sc?.duplicate)));
    await runWorkStateQuery();
  } catch (err) {
    setStatus(`Failed to save work state (${errorDetail(err)}).`);
  }
}

async function deleteWorkState(id: number): Promise<void> {
  const copy = t();
  try {
    const res = await app.callServerTool({
      name: "app_delete_work_state",
      arguments: { id },
    });
    const errMsg = toolResultError(res);
    if (errMsg) {
      setStatus(`Failed to delete work state #${id}: ${errMsg}`);
      return;
    }
    setStatus(copy.statusDeleted(id));
    await runWorkStateQuery();
  } catch (err) {
    setStatus(`Failed to delete work state #${id} (${errorDetail(err)}).`);
  }
}

function refreshActiveTab(): void {
  if (state.activeTab === "observations") {
    void runObservationSearch();
  } else if (state.activeTab === "sessions") {
    void runSummarySearch();
  } else if (state.activeTab === "work_state") {
    void runWorkStateQuery();
  } else {
    void switchboardTab.loadStatus();
  }
}

function switchTab(nextTab: ActiveTab): void {
  if (state.activeTab === nextTab) return;
  const enteringSb = isSwitchboardTab(nextTab);
  if (enteringSb) {
    setComposerOpen(false);
  }
  state.activeTab = nextTab;
  renderActiveTab();
  if (enteringSb) {
    switchboardTab.setSubView(nextTab === "sb_manual" ? "manual" : "auto");
    void switchboardTab.ensureLoaded();
  } else {
    refreshActiveTab();
  }
}

function wireDom(): void {
  applyLanguageChrome();

  $("btn-theme").addEventListener("click", () => {
    const nextTheme: UiTheme = state.theme === "dark" ? "light" : "dark";
    applyTheme(nextTheme, false);
    setStatus(t().statusSwitchedTheme(nextTheme));
  });

  $("btn-lang").addEventListener("click", () => {
    state.lang = state.lang === "en" ? "ar" : "en";
    applyLanguageChrome();
    setStatus(t().statusSwitchedLang);
  });

  const tabBar = $("tab-bar");
  const tabButtons = Array.from(document.querySelectorAll<HTMLButtonElement>(".tab-btn[data-tab]"));
  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      if (isValidActiveTab(target)) {
        switchTab(target);
      }
    });
  });

  tabBar.addEventListener("keydown", (ev) => {
    const currentIdx = tabButtons.findIndex((b) => b === document.activeElement);
    if (currentIdx === -1) return;
    const isRtl = document.documentElement.dir === "rtl";
    let nextIdx = currentIdx;
    if (ev.key === "ArrowRight") {
      nextIdx = (currentIdx + (isRtl ? -1 : 1) + tabButtons.length) % tabButtons.length;
    } else if (ev.key === "ArrowLeft") {
      nextIdx = (currentIdx + (isRtl ? 1 : -1) + tabButtons.length) % tabButtons.length;
    } else if (ev.key === "Home") {
      nextIdx = 0;
    } else if (ev.key === "End") {
      nextIdx = tabButtons.length - 1;
    } else {
      return;
    }
    ev.preventDefault();
    const nextBtn = tabButtons[nextIdx];
    nextBtn.focus();
    const target = nextBtn.dataset.tab;
    if (isValidActiveTab(target)) {
      switchTab(target);
    }
  });

  let debounceTimer: number | undefined;
  $<HTMLInputElement>("search-input").addEventListener("input", (ev) => {
    state.query = (ev.target as HTMLInputElement).value;
    $("btn-clear-search").classList.toggle("hidden", state.query.length === 0);
    window.clearTimeout(debounceTimer);
    if (state.activeTab === "work_state") {
      renderWorkStateList();
      return;
    }
    debounceTimer = window.setTimeout(() => refreshActiveTab(), 180);
  });

  $("btn-clear-search").addEventListener("click", () => {
    state.query = "";
    $<HTMLInputElement>("search-input").value = "";
    $("btn-clear-search").classList.add("hidden");
    refreshActiveTab();
  });

  $<HTMLSelectElement>("project-select").addEventListener("change", (ev) => {
    state.project = (ev.target as HTMLSelectElement).value;
    refreshActiveTab();
  });

  const toggleComposer = () => {
    setComposerOpen($("composer").classList.contains("hidden"));
  };
  $("btn-toggle-new").addEventListener("click", toggleComposer);
  $("btn-capsule-new").addEventListener("click", toggleComposer);
  $("btn-capsule-compose-pill").addEventListener("click", toggleComposer);

  document.getElementById("btn-cancel-new")?.addEventListener("click", () => {
    setComposerOpen(false);
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      if (!$("composer").classList.contains("hidden")) {
        setComposerOpen(false);
      }
      document.querySelectorAll<HTMLButtonElement>(".btn-danger.is-confirming").forEach((btn) => {
        btn.dispatchEvent(new CustomEvent("agy-disarm"));
      });
    }
  });

  $("btn-save-new").addEventListener("click", () => void saveNewMemory());
  $("btn-refresh").addEventListener("click", () => refreshActiveTab());

  $<HTMLFormElement>("ws-form").addEventListener("submit", (ev) => {
    void saveWorkState(ev);
  });

  $("btn-ws-clear").addEventListener("click", () => {
    $<HTMLInputElement>("ws-project").value = "";
    $<HTMLInputElement>("ws-list-name").value = "";
    $<HTMLTextAreaElement>("ws-fields").value = "";
    setStatus(t().wsCleared);
  });
}

// Register handlers BEFORE connect() per MCP Apps lifecycle contract.
app.ontoolinput = ({ arguments: args }) => {
  if (args && typeof args.query === "string") {
    state.query = args.query;
    $<HTMLInputElement>("search-input").value = args.query;
  }
  if (args && typeof args.project === "string") {
    state.project = args.project;
  }
  setStatus(t().statusLoadingVault);
};

app.ontoolresult = (result) => {
  hydrateFromStructured(result.structuredContent as Record<string, unknown> | undefined, true);
  setStatus(t().statusLoadedObs(state.rows.length));
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.styles?.variables) {
    state.hostStyleVars = ctx.styles.variables;
  }
  if (ctx.theme === "dark" || ctx.theme === "light") {
    state.hostTheme = ctx.theme;
    applyTheme(ctx.theme, true);
  } else if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
};

async function boot(): Promise<void> {
  wireDom();
  await app.connect();
  const ctx = app.getHostContext();
  if (ctx?.styles?.variables) {
    state.hostStyleVars = ctx.styles.variables;
  }
  if (ctx?.theme === "dark" || ctx?.theme === "light") {
    state.hostTheme = ctx.theme;
    applyTheme(ctx.theme, true);
  } else if (ctx?.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
  if (typeof ctx?.locale === "string" && ctx.locale.toLowerCase().startsWith("ar") && state.lang !== "ar") {
    state.lang = "ar";
    applyLanguageChrome();
  }
  const caps = app.getHostCapabilities() as Record<string, unknown> | undefined;
  state.canUpdateContext = Boolean(caps?.updateModelContext);
  renderActiveTab();
  void switchboardTab.loadStatus({ silent: true });
}

void boot().catch((err) => {
  setStatus(`Failed to initialize MCP App host bridge (${errorDetail(err)}).`);
});
