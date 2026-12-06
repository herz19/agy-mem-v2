import type { App } from "@modelcontextprotocol/ext-apps";

export type DossierSubTab = "summary" | "diffs" | "assets" | "commands" | "turns";

export interface SummaryRowLite {
  id: number;
  conversation_id: string;
  project: string;
  request: string;
  completed: string;
  learned: string;
  next_steps: string;
  files_edited: string[];
  created_at: string;
}

export interface DossierTurn {
  id: number;
  step_index: number;
  role: string;
  content: string;
  media: string[];
  created_at: string;
}

export interface DossierCodeChange {
  id: number;
  step_index: number;
  tool_name: string;
  file_path: string;
  language: string;
  change_kind: string;
  before_snippet: string;
  after_snippet: string;
  diff_summary: string;
  symbols: string[];
  created_at: string;
}

export interface DossierAsset {
  id: number;
  asset_kind: string;
  orig_name: string;
  orig_path: string;
  rel_blob_path: string;
  sha256: string;
  mime_type: string;
  size_bytes: number;
  preview_text: string;
  step_index: number;
  created_at: string;
}

export interface DossierToolEvent {
  id: number;
  step_idx: number | null;
  tool_name: string;
  target_path: string | null;
  summary: string;
  error_text: string | null;
  exit_code: number | null;
  output_summary: string;
  created_at: string;
}

export interface SessionDossierData {
  conversation_id: string;
  checkpoint_md: string;
  counts: {
    turns: number;
    code_changes: number;
    assets: number;
    tool_events: number;
    observations: number;
  };
  turns: DossierTurn[];
  code_changes: DossierCodeChange[];
  assets: DossierAsset[];
  tool_events: DossierToolEvent[];
}

interface DossierDeps {
  app: App;
  getLang: () => "en" | "ar";
  getCanUpdateContext: () => boolean;
  setStatus: (msg: string) => void;
  escapeHtml: (text: string) => string;
  errorDetail: (err: unknown) => string;
  toolResultError: (res: { isError?: boolean; structuredContent?: unknown; content?: unknown }) => string | null;
  formatDisplayDate: (iso?: string, includeTime?: boolean) => string;
  openFileInSidePane: (filePath: string) => Promise<void>;
  renderSummaryGrid: (summary: SummaryRowLite) => string;
  renderEditedFilesSection: (filesEdited: string[]) => string;
  bindEditedFileChips: (container: HTMLElement | null) => void;
}

const DOSSIER_COPY = {
  en: {
    tabSummary: "Summary & Checkpoint",
    tabDiffs: "Code Diffs",
    tabAssets: "Uploads & Designs",
    tabCommands: "Commands & Tools",
    tabTurns: "Full Turns",
    loadingDossier: "Loading forensic session dossier…",
    checkpointHeading: "Stop Checkpoint",
    noDiffs: "No code diffs captured for this conversation yet.",
    noAssets: "No uploaded files or generated designs archived for this conversation yet.",
    noCommands: "No recorded tool or command events for this conversation yet.",
    noTurns: "No conversation turns indexed yet. Run Stop or deep-backfill.",
    beforeLabel: "Before",
    afterLabel: "After",
    turnSearchPlaceholder: "Filter turns inside this conversation…",
    attachFull: "Attach Full Dossier",
    attachedFull: (cid: string) => `Attached forensic dossier for ${cid.slice(0, 12)} to next message.`,
    roleUser: "User",
    roleAssistant: "Assistant",
    roleCheckpoint: "Checkpoint",
  },
  ar: {
    tabSummary: "الملخص ونقطة التوقف",
    tabDiffs: "تعديلات الكود",
    tabAssets: "المرفوعات والتصاميم",
    tabCommands: "الأوامر والأدوات",
    tabTurns: "سجل الحوار الكامل",
    loadingDossier: "جارٍ تحميل الملف التفصيلي الكامل للجلسة…",
    checkpointHeading: "نقطة التوقف التلقائية",
    noDiffs: "لا توجد فروقات كود (Diffs) مسجلة لهذه الجلسة بعد.",
    noAssets: "لا توجد مرفوعات أو تصاميم مؤرشفة لهذه الجلسة بعد.",
    noCommands: "لا توجد أوامر أو أدوات مسجلة لهذه الجلسة بعد.",
    noTurns: "لا توجد أدوار حوار مفهرسة بعد.",
    beforeLabel: "قبل التعديل",
    afterLabel: "بعد التعديل",
    turnSearchPlaceholder: "ابحث داخل حوارات هذه الجلسة…",
    attachFull: "إرفاق الملف الكامل للجلسة",
    attachedFull: (cid: string) => `تم إرفاق الملف الكامل للجلسة ${cid.slice(0, 12)} بالرسالة التالية.`,
    roleUser: "المستخدم",
    roleAssistant: "المساعد",
    roleCheckpoint: "نقطة توقف",
  },
};

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

export function createSessionDossierController(deps: DossierDeps) {
  let subTab: DossierSubTab = "summary";
  let turnQuery = "";
  let currentConvId = "";
  let currentSummary: SummaryRowLite | null = null;
  let currentHost: HTMLElement | null = null;
  let loadingConvId = "";
  let loadError = "";
  let loadSeq = 0;
  const cache = new Map<string, SessionDossierData>();

  function copy() {
    return DOSSIER_COPY[deps.getLang()];
  }

  function renderSubView(dossier: SessionDossierData | undefined): string {
    const c = copy();
    const esc = deps.escapeHtml;

    if (subTab === "summary") {
      if (!currentSummary) return "";
      const cp = (dossier?.checkpoint_md || "").trim();
      const cpHtml = cp
        ? `<div class="sd-checkpoint">
             <div class="sd-checkpoint-head">${esc(c.checkpointHeading)}</div>
             <p class="sd-checkpoint-body" dir="auto">${esc(cp)}</p>
           </div>`
        : "";
      return cpHtml + deps.renderSummaryGrid(currentSummary) + deps.renderEditedFilesSection(currentSummary.files_edited || []);
    }

    if (subTab === "diffs") {
      const diffs = dossier?.code_changes || [];
      if (!diffs.length) return `<p class="sd-loading-note">${esc(c.noDiffs)}</p>`;
      return `<div class="sd-stack">${diffs
        .map((d) => {
          const syms = (d.symbols || []).map((s) => `<span class="sd-symbol-chip" dir="ltr">${esc(s)}</span>`).join("");
          return `<article class="sd-card">
            <div class="sd-card-head">
              <button type="button" class="file-chip" data-sd-open-file="${esc(d.file_path)}" dir="ltr">${esc(d.file_path)}</button>
              <span class="sd-pill sd-pill-accent" dir="ltr">${esc(d.tool_name)}</span>
              <span class="sd-pill" dir="ltr">${esc(d.change_kind)}</span>
              ${d.language ? `<span class="sd-pill" dir="ltr">${esc(d.language)}</span>` : ""}
              ${d.step_index >= 0 ? `<span class="row-date tabular-nums" dir="ltr">step #${d.step_index}</span>` : ""}
            </div>
            ${d.diff_summary ? `<p class="sd-diff-summary" dir="ltr">${esc(d.diff_summary)}</p>` : ""}
            ${syms ? `<div class="sd-symbol-row">${syms}</div>` : ""}
            <div class="sd-diff-grid">
              ${d.before_snippet ? `<div class="sd-diff-pane is-before"><span class="sd-diff-label">${esc(c.beforeLabel)}</span><pre class="sd-pre" dir="ltr">${esc(d.before_snippet)}</pre></div>` : ""}
              <div class="sd-diff-pane is-after"><span class="sd-diff-label">${esc(c.afterLabel)}</span><pre class="sd-pre" dir="ltr">${esc(d.after_snippet || "")}</pre></div>
            </div>
          </article>`;
        })
        .join("")}</div>`;
    }

    if (subTab === "assets") {
      const assets = dossier?.assets || [];
      if (!assets.length) return `<p class="sd-loading-note">${esc(c.noAssets)}</p>`;
      return `<div class="sd-stack">${assets
        .map((a) => `<article class="sd-card">
          <div class="sd-card-head">
            <span class="sd-asset-title" dir="auto">${esc(a.orig_name)}</span>
            <span class="sd-pill sd-pill-accent" dir="ltr">${esc(a.asset_kind)}</span>
            <span class="sd-pill tabular-nums" dir="ltr">${esc(formatBytes(a.size_bytes))}</span>
            ${a.sha256 ? `<span class="sd-pill" dir="ltr">sha256:${esc(a.sha256.slice(0, 10))}</span>` : ""}
          </div>
          <div class="sd-asset-meta" dir="ltr">
            <span>${esc(a.mime_type)}</span>
            ${a.rel_blob_path ? `<span>vault: ${esc(a.rel_blob_path)}</span>` : ""}
          </div>
          ${a.preview_text ? `<pre class="sd-asset-preview" dir="auto">${esc(a.preview_text)}</pre>` : ""}
        </article>`)
        .join("")}</div>`;
    }

    if (subTab === "commands") {
      const events = dossier?.tool_events || [];
      if (!events.length) return `<p class="sd-loading-note">${esc(c.noCommands)}</p>`;
      return `<div class="sd-stack">${events
        .map((ev) => {
          const badgeClass = ev.error_text || (ev.exit_code !== null && ev.exit_code !== 0)
            ? "sd-pill-err"
            : ev.exit_code === 0
              ? "sd-pill-ok"
              : "";
          const badgeLabel = ev.exit_code !== null ? `exit ${ev.exit_code}` : ev.error_text ? "error" : "ok";
          return `<article class="sd-card">
            <div class="sd-card-head">
              <span class="sd-pill sd-pill-accent" dir="ltr">${esc(ev.tool_name)}</span>
              <span class="sd-pill ${badgeClass}" dir="ltr">${esc(badgeLabel)}</span>
              ${ev.step_idx !== null ? `<span class="sd-pill tabular-nums" dir="ltr">step #${ev.step_idx}</span>` : ""}
              <span class="row-date tabular-nums" dir="ltr">${esc(deps.formatDisplayDate(ev.created_at, true))}</span>
            </div>
            ${ev.summary || ev.target_path ? `<div class="sd-cmd-summary" dir="ltr">${esc(ev.summary || ev.target_path || "")}</div>` : ""}
            ${ev.output_summary ? `<pre class="sd-asset-preview" dir="ltr">${esc(ev.output_summary)}</pre>` : ""}
            ${ev.error_text ? `<pre class="sd-cmd-error" dir="ltr">${esc(ev.error_text)}</pre>` : ""}
          </article>`;
        })
        .join("")}</div>`;
    }

    const turns = dossier?.turns || [];
    const needle = turnQuery.trim().toLowerCase();
    const filteredTurns = needle
      ? turns.filter((tr) => `${tr.role} ${tr.content}`.toLowerCase().includes(needle))
      : turns;

    const filterRow = `<div class="sd-turn-filter-row">
      <input type="search" class="sd-turn-filter" id="sd-turn-filter-input" value="${esc(turnQuery)}" placeholder="${esc(c.turnSearchPlaceholder)}" dir="auto" />
    </div>`;

    if (!filteredTurns.length) {
      return `${filterRow}<p class="sd-loading-note">${esc(c.noTurns)}</p>`;
    }

    const cards = filteredTurns
      .map((tr) => {
        const isUser = tr.role === "USER_INPUT";
        const isCp = tr.role === "CHECKPOINT";
        const roleCls = isUser ? "is-user" : isCp ? "is-checkpoint" : "is-assistant";
        const roleLbl = isUser ? c.roleUser : isCp ? c.roleCheckpoint : c.roleAssistant;
        const mediaHtml = tr.media?.length
          ? `<div class="sd-symbol-row">${tr.media.map((m) => `<span class="sd-pill" dir="ltr">${esc(m)}</span>`).join("")}</div>`
          : "";
        return `<article class="sd-turn-card ${roleCls}">
          <div class="sd-card-head">
            <span class="sd-pill sd-pill-accent">${esc(roleLbl)}</span>
            <span class="sd-pill tabular-nums" dir="ltr">step #${tr.step_index}</span>
            <span class="row-date tabular-nums" dir="ltr">${esc(deps.formatDisplayDate(tr.created_at, true))}</span>
          </div>
          <p class="sd-turn-body" dir="auto">${esc(tr.content)}</p>
          ${mediaHtml}
        </article>`;
      })
      .join("");

    return `${filterRow}<div class="sd-stack">${cards}</div>`;
  }

  function render(): void {
    if (!currentHost || !currentSummary) return;
    const c = copy();
    const esc = deps.escapeHtml;
    const dossier = cache.get(currentSummary.conversation_id);
    const counts = dossier?.counts || {
      turns: 0,
      code_changes: 0,
      assets: 0,
      tool_events: 0,
      observations: 0,
    };

    const tabs: Array<{ id: DossierSubTab; label: string; count?: number }> = [
      { id: "summary", label: c.tabSummary },
      { id: "diffs", label: c.tabDiffs, count: counts.code_changes },
      { id: "assets", label: c.tabAssets, count: counts.assets },
      { id: "commands", label: c.tabCommands, count: counts.tool_events },
      { id: "turns", label: c.tabTurns, count: counts.turns },
    ];

    const subtabHtml = tabs
      .map(
        (tb) => `<button type="button" class="sd-subtab${subTab === tb.id ? " active" : ""}" data-sd-tab="${tb.id}">
          <span>${esc(tb.label)}</span>
          ${typeof tb.count === "number" ? `<span class="sd-subtab-count tabular-nums" dir="ltr">${tb.count}</span>` : ""}
        </button>`
      )
      .join("");

    const loadingNote =
      loadingConvId === currentSummary.conversation_id
        ? `<p class="sd-loading-note">${esc(c.loadingDossier)}</p>`
        : loadError
          ? `<p class="sd-loading-note">${esc(loadError)}</p>`
          : "";

    const actionHtml = deps.getCanUpdateContext()
      ? `<div class="action-bar">
           <button type="button" class="btn btn-primary" id="btn-attach-full-dossier">${esc(c.attachFull)}</button>
         </div>`
      : "";

    currentHost.innerHTML = `<div class="sd-root">
      <div class="sd-subtabs" role="tablist">${subtabHtml}</div>
      ${loadingNote}
      <div id="sd-subview-body">${renderSubView(dossier)}</div>
      ${actionHtml}
    </div>`;

    currentHost.querySelectorAll<HTMLButtonElement>("[data-sd-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = btn.dataset.sdTab as DossierSubTab;
        if (next) {
          subTab = next;
          render();
        }
      });
    });

    currentHost.querySelectorAll<HTMLButtonElement>("[data-sd-open-file]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fp = btn.dataset.sdOpenFile;
        if (fp) void deps.openFileInSidePane(fp);
      });
    });

    deps.bindEditedFileChips(currentHost.querySelector("#session-file-list"));

    const filterInput = currentHost.querySelector<HTMLInputElement>("#sd-turn-filter-input");
    if (filterInput) {
      filterInput.addEventListener("input", () => {
        const cursor = filterInput.selectionStart ?? filterInput.value.length;
        turnQuery = filterInput.value;
        render();
        const fresh = currentHost?.querySelector<HTMLInputElement>("#sd-turn-filter-input");
        if (fresh) {
          fresh.focus();
          fresh.setSelectionRange(cursor, cursor);
        }
      });
    }

    currentHost.querySelector<HTMLButtonElement>("#btn-attach-full-dossier")?.addEventListener("click", async () => {
      if (!currentSummary) return;
      const d = cache.get(currentSummary.conversation_id);
      const lines = [
        `[agy-mem Deep Dossier | ${currentSummary.conversation_id} | ${currentSummary.project}]`,
        currentSummary.request ? `Request: ${currentSummary.request}` : "",
        currentSummary.completed ? `Completed: ${currentSummary.completed}` : "",
        d?.checkpoint_md ? `\n${d.checkpoint_md}` : "",
        d?.code_changes?.length
          ? `\nCode Diffs (${d.code_changes.length}):\n` +
            d.code_changes.slice(0, 6).map((ch) => `- ${ch.file_path} (${ch.diff_summary})`).join("\n")
          : "",
        d?.assets?.length
          ? `\nArchived Assets (${d.assets.length}):\n` +
            d.assets.slice(0, 6).map((a) => `- ${a.orig_name} [${a.asset_kind}] ${a.rel_blob_path}`).join("\n")
          : "",
      ].filter(Boolean);
      try {
        await deps.app.updateModelContext({ content: [{ type: "text", text: lines.join("\n") }] });
        deps.setStatus(c.attachedFull(currentSummary.conversation_id));
      } catch (err) {
        deps.setStatus(`Could not attach full dossier (${deps.errorDetail(err)}).`);
      }
    });
  }

  async function load(conversationId: string, force = false): Promise<void> {
    const cid = (conversationId || "").trim();
    if (!cid) return;
    currentConvId = cid;
    if (!force && cache.has(cid)) {
      render();
      return;
    }
    const seq = ++loadSeq;
    loadingConvId = cid;
    loadError = "";
    render();
    try {
      const res = await deps.app.callServerTool({
        name: "app_get_session_dossier",
        arguments: { conversation_id: cid },
      });
      if (seq !== loadSeq || currentConvId !== cid) return;
      const errMsg = deps.toolResultError(res);
      loadingConvId = "";
      if (errMsg) {
        loadError = errMsg;
        render();
        return;
      }
      const sc = res.structuredContent as unknown as SessionDossierData | undefined;
      if (sc && sc.conversation_id) {
        cache.set(cid, sc);
      }
      render();
    } catch (err) {
      if (seq !== loadSeq || currentConvId !== cid) return;
      loadingConvId = "";
      loadError = `Failed to load dossier (${deps.errorDetail(err)}).`;
      render();
    }
  }

  function renderInto(host: HTMLElement, summary: SummaryRowLite): void {
    currentHost = host;
    currentSummary = summary;
    const switched = currentConvId !== summary.conversation_id;
    currentConvId = summary.conversation_id;
    if (switched) {
      turnQuery = "";
    }
    render();
    if (!cache.has(summary.conversation_id) && loadingConvId !== summary.conversation_id) {
      void load(summary.conversation_id);
    }
  }

  return {
    renderInto,
    load,
  };
}
