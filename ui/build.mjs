import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as esbuild from "esbuild";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const cssPath = path.join(__dirname, "src", "styles.css");
const switchboardCssPath = path.join(__dirname, "src", "switchboard.css");
const sessionDossierCssPath = path.join(__dirname, "src", "session_dossier.css");
const entryPath = path.join(__dirname, "src", "app.ts");
const outPath = path.resolve(__dirname, "..", "agy_mem", "assets", "app.html");

const result = await esbuild.build({
  entryPoints: [entryPath],
  bundle: true,
  minify: true,
  format: "esm",
  target: ["es2022"],
  write: false,
});

const jsBundle = result.outputFiles[0].text.replaceAll("</script>", "<\\/script>");
const cssText = [
  fs.readFileSync(cssPath, "utf8"),
  fs.readFileSync(switchboardCssPath, "utf8"),
  fs.readFileSync(sessionDossierCssPath, "utf8"),
].join("\n\n");

const html = `<!doctype html>
<html lang="en" dir="ltr" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="theme-color" id="meta-theme-color" content="#0b0c10" />
  <title>agy-mem — Antigravity Memory</title>
  <style>${cssText}</style>
</head>
<body>
  <div class="shell">
    <a class="skip-link" id="skip-link" href="#main-content">Skip to main content</a>

    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none">
            <path d="M12 3C12.7 8.1 15.9 11.3 21 12C15.9 12.7 12.7 15.9 12 21C11.3 15.9 8.1 12.7 3 12C8.1 11.3 11.3 8.1 12 3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>
          </svg>
        </div>

        <div class="brand-copy">
          <div class="brand-title-row">
            <h1 translate="no">agy-mem</h1>
          </div>
          <div class="telemetry-strip" aria-label="Memory telemetry">
            <span class="telemetry-item">
              <span class="tabular-nums" id="brand-count">0 / 0</span>
              <span id="label-obs-unit">obs</span>
            </span>
            <span class="telemetry-item">
              <span class="tabular-nums" id="stat-sessions">0</span>
              <span id="label-sessions-unit">sessions</span>
            </span>
            <span class="telemetry-item">
              <span class="tabular-nums" id="stat-summaries">0</span>
              <span id="label-summaries-unit">summaries</span>
            </span>
          </div>
        </div>
      </div>

      <div class="topbar-actions">
        <button type="button" class="icon-btn" id="btn-theme" aria-label="Switch to light theme">
          <svg id="theme-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>
          </svg>
        </button>
        <button type="button" class="btn btn-ghost btn-lang" id="btn-lang" aria-label="Switch interface language">عربي</button>
        <button type="button" class="btn btn-ghost" id="btn-refresh">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/>
          </svg>
          <span id="btn-refresh-text">Refresh</span>
        </button>
        <button type="button" class="btn btn-primary" id="btn-toggle-new" aria-expanded="false">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
            <path d="M12 5v14"/><path d="M5 12h14"/>
          </svg>
          <span id="btn-toggle-new-text">Save memory</span>
        </button>
      </div>
    </header>

    <!-- Gemini Floating Command Stage -->
    <section class="command-stage" aria-label="Search and mode controls">
      <div class="prompt-capsule" id="memory-prompt-capsule">
        <div class="capsule-input-row">
          <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>
          </svg>
          <input class="search-input" id="search-input" name="memory_query" type="search" autocomplete="off" aria-label="Search memory" placeholder="Search memory (Arabic or English FTS5)…" dir="auto" />
          <button type="button" class="pill-clear hidden" id="btn-clear-search" aria-label="Clear search">&times;</button>
        </div>

        <div class="capsule-toolbar">
          <div class="capsule-tools-start">
            <button type="button" class="capsule-plus-btn" id="btn-capsule-new" aria-label="Save memory" aria-expanded="false">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
                <path d="M12 5v14"/><path d="M5 12h14"/>
              </svg>
            </button>
            <button type="button" class="capsule-chip" id="btn-capsule-compose-pill" aria-expanded="false">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>
              </svg>
              <span id="capsule-compose-text">Quick note</span>
            </button>
          </div>

          <div class="capsule-tools-end">
            <label class="sr-only" for="project-select" id="label-project-select">Filter by project</label>
            <select class="project-select" id="project-select" aria-label="Filter by project">
              <option value="">All projects</option>
            </select>
          </div>
        </div>
      </div>

      <!-- Borderless Mode Switcher (Chat / Task cadence) -->
      <nav class="tab-dock" id="tab-bar" role="tablist" aria-label="Memory workbench sections">
        <button type="button" class="tab-btn active" id="tab-observations" role="tab" aria-selected="true" data-tab="observations">
          <span class="tab-label" id="tab-label-observations">Observations</span>
          <span class="tab-count tabular-nums" id="tab-count-observations">0</span>
        </button>
        <button type="button" class="tab-btn" id="tab-sessions" role="tab" aria-selected="false" data-tab="sessions">
          <span class="tab-label" id="tab-label-sessions">Sessions</span>
          <span class="tab-count tabular-nums" id="tab-count-sessions">0</span>
        </button>
        <button type="button" class="tab-btn" id="tab-work-state" role="tab" aria-selected="false" data-tab="work_state">
          <span class="tab-label" id="tab-label-work-state">Work State</span>
          <span class="tab-count tabular-nums" id="tab-count-work-state">0</span>
        </button>
        <button type="button" class="tab-btn" id="tab-sb-auto" role="tab" aria-selected="false" data-tab="sb_auto">
          <span class="tab-label" id="tab-label-sb-auto">Auto Orchestrator (Find-Skills)</span>
          <span class="tab-count tabular-nums" id="tab-count-sb-decisions">0 decisions</span>
          <span class="tab-count tab-count-warn tabular-nums hidden" id="tab-count-sb-pending">0 to clean</span>
        </button>
        <button type="button" class="tab-btn" id="tab-sb-manual" role="tab" aria-selected="false" data-tab="sb_manual">
          <span class="tab-label" id="tab-label-sb-manual">Full Manual Switchboard</span>
          <span class="tab-count tabular-nums" id="tab-count-sb-manual">0/0 active</span>
        </button>
      </nav>
    </section>

    <!-- Quiet Type Filter Strip -->
    <div class="type-bar-wrap" id="type-bar-wrap">
      <div class="type-bar" id="type-bar" role="toolbar" aria-label="Filter by type"></div>
    </div>

    <!-- New Memory Composer Drawer -->
    <section class="composer hidden" id="composer" aria-label="Save memory">
      <div class="composer-card">
        <div class="composer-head">
          <span class="composer-title">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>
            </svg>
            <span id="composer-title-text">New Durable Memory</span>
          </span>
          <span class="composer-hint" id="composer-hint-text">Auto-deduplicated &amp; secret-redacted</span>
        </div>
        <div class="field-row">
          <label class="sr-only" for="new-title" id="label-new-title">Memory title</label>
          <input class="field-input" id="new-title" name="memory_title" autocomplete="off" aria-label="Memory title" placeholder="Title (decision, bug root cause, constraint)…" dir="auto" />
        </div>
        <div class="field-row">
          <label class="sr-only" for="new-project" id="label-new-project">Project name</label>
          <input class="field-input" id="new-project" name="memory_project" autocomplete="off" spellcheck="false" aria-label="Project name" placeholder="Project name (optional)…" style="flex:1" dir="auto" />
          <label class="sr-only" for="new-type" id="label-new-type">Observation type</label>
          <select class="field-select" id="new-type" aria-label="Observation type">
            <option value="decision">decision</option>
            <option value="bugfix">bugfix</option>
            <option value="feature">feature</option>
            <option value="discovery">discovery</option>
            <option value="constraint">constraint</option>
            <option value="change">change</option>
          </select>
        </div>
        <label class="sr-only" for="new-body" id="label-new-body">Memory details</label>
        <textarea class="field-textarea" id="new-body" name="memory_body" aria-label="Memory details" placeholder="Details, rationale, or verification outcome…" dir="auto"></textarea>
        <div class="field-row">
          <button type="button" class="btn btn-primary" id="btn-save-new">Save to Vault</button>
          <button type="button" class="btn btn-ghost" id="btn-cancel-new">Cancel</button>
        </div>
      </div>
    </section>

    <main class="main-stage" id="main-content" tabindex="-1">
      <!-- Master-Detail Workbench (Observations + Sessions) -->
      <section class="workbench" id="workbench" aria-label="Memory workbench">
        <section class="ledger-pane" id="ledger-pane" aria-label="Memory records"></section>
        <section class="detail-pane empty-mobile" id="detail-pane" aria-label="Record details"></section>
      </section>

      <!-- Work State View -->
      <section class="work-state-view hidden" id="work-state-view" aria-label="Project work state">
        <div class="ws-form-pane">
          <form class="ws-composer-card" id="ws-form">
            <div class="composer-head">
              <span class="composer-title">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <rect x="3" y="4" width="18" height="16" rx="3"/><path d="M8 10h8"/><path d="M8 14h5"/>
                </svg>
                <span id="ws-form-title">Write Work State</span>
              </span>
              <span class="composer-hint" id="ws-form-hint">JSON, key=value, or note</span>
            </div>
            <div class="ws-field-grid">
              <label class="ws-label" for="ws-project">
                <span id="ws-label-project">Project</span>
                <input class="field-input" id="ws-project" name="ws_project" autocomplete="off" spellcheck="false" placeholder="Project (default: filter or global)…" dir="auto" />
              </label>
              <label class="ws-label" for="ws-list-name">
                <span id="ws-label-list">List name</span>
                <input class="field-input" id="ws-list-name" name="ws_list_name" autocomplete="off" spellcheck="false" list="ws-list-suggestions" placeholder="e.g. pending_tasks…" dir="auto" />
                <datalist id="ws-list-suggestions">
                  <option value="pending_tasks"></option>
                  <option value="open_decisions"></option>
                  <option value="blockers"></option>
                  <option value="checklist"></option>
                  <option value="handoff"></option>
                </datalist>
              </label>
            </div>
            <label class="ws-label" for="ws-fields">
              <span id="ws-label-fields">Fields</span>
              <textarea class="field-textarea ws-textarea" id="ws-fields" name="ws_fields" spellcheck="false" placeholder='{"status": "open", "owner": "agy"}&#10;or key=value lines&#10;or plain note text…' dir="auto"></textarea>
            </label>
            <div class="field-row">
              <button type="submit" class="btn btn-primary" id="btn-ws-save">
                <span id="btn-ws-save-text">Save state</span>
              </button>
              <button type="button" class="btn btn-ghost" id="btn-ws-clear">Clear</button>
            </div>
          </form>
        </div>
        <div class="ws-list-pane" id="ws-list-pane" aria-label="Work state entries"></div>
      </section>

      <!-- Embedded Skills Hub / Switchboard View -->
      <section class="skills-view hidden" id="skills-view" aria-label="Skills Hub"></section>
    </main>

    <footer class="status-banner" id="status-banner" aria-live="polite">
      <span class="status-dot" aria-hidden="true"></span>
      <span id="status-text">Ready — local SQLite WAL + FTS5.</span>
    </footer>
  </div>
  <dialog class="sb-modal" id="sb-details-dialog" aria-modal="true"></dialog>
  <script type="module">${jsBundle}</script>
</body>
</html>
`;

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, html, "utf8");
console.log(`Built single-file MCP App UI -> ${outPath} (${Buffer.byteLength(html, "utf8")} bytes)`);
