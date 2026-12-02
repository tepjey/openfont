const $ = (id) => document.getElementById(id);
const AI_CFG_KEY = "openfont_ai_config";
const THEME_KEY = "openfont_theme";

let currentSlug = "default";
let currentStep = "home";
let projectsList = [];
let presetsList = [];
let disabled = new Set();
let allGlyphs = [];
let uploadedPages = new Set();
let activeFilter = "all";
let allChars = [];
let lockedStyle = null;
let envStatus = { gemini: false, openai: false, ollama: false };
let activeAbort = null;
let regenCounter = 1;
let inspectorChar = null;
let projectModalMode = { kind: "create", slug: null };
let confirmCallback = null;
let seed = 7;

/* Theme */
function initTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = saved || (prefersDark ? "dark" : "light");
}
$("themeBtn").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem(THEME_KEY, next);
};

/* Toast */
let toastTimer;
function showToast(msg, kind = "") {
  const el = $("toast");
  el.textContent = msg;
  el.className = "toast" + (kind ? ` ${kind}` : "");
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 3400);
}

/* API Helpers */
function projUrl(path, slug = currentSlug) {
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}project=${encodeURIComponent(slug)}`;
}
async function api(url, opts = {}) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = r.status === 413 ? "That file is too large. Resize it and try again." : `Request failed (${r.status}).`;
    try { msg = (await r.json()).error || msg; } catch {}
    throw new Error(msg);
  }
  return r;
}
const postJSON = (url, body, signal) => api(url, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

/* Native Confirm Dialog */
function askConfirm(title, body, okLabel, onOk) {
  $("confirmTitle").textContent = title;
  $("confirmBody").textContent = body;
  $("confirmOk").textContent = okLabel;
  confirmCallback = onOk;
  $("confirmModal").showModal();
}
$("confirmCancel").onclick = () => $("confirmModal").close();
$("confirmOk").onclick = async () => {
  $("confirmModal").close();
  if (confirmCallback) await confirmCallback();
};

/* AI Provider Config */
function loadAiConfig() {
  try {
    return JSON.parse(localStorage.getItem(AI_CFG_KEY) || "null") || {
      provider: "procedural", api_key: "", base_url: "", model: "",
    };
  } catch {
    return { provider: "procedural", api_key: "", base_url: "", model: "" };
  }
}
function saveAiConfig(cfg) {
  localStorage.setItem(AI_CFG_KEY, JSON.stringify(cfg));
  updateProviderLabel();
}
function updateProviderLabel() {
  const cfg = loadAiConfig();
  const labels = {
    procedural: ["Offline Style Engine", "Rule-based · No API key"],
    gemini: ["Google Gemini", cfg.model || "gemini-2.5-flash"],
    openai: ["OpenAI-Compatible", cfg.model || "gpt-4o-mini"],
    ollama: ["Ollama Local", cfg.model || "llama3.2"],
  };
  const [name, sub] = labels[cfg.provider] || labels.procedural;
  $("providerLabel").textContent = `${name} (${sub})`;
  $("dashEngineName").textContent = name;
  $("dashEngineSub").textContent = sub;
}
function syncModalFields() {
  const p = $("cfgProvider").value;
  $("cfgKeyWrap").hidden = p === "procedural" || p === "ollama";
  $("cfgUrlWrap").hidden = p === "procedural" || p === "gemini";
  $("cfgModelWrap").hidden = p === "procedural";
  if (p === "gemini") {
    $("cfgModel").placeholder = "gemini-2.5-flash";
    $("cfgEnvHint").textContent = envStatus.gemini ? "(GEMINI_API_KEY detected in .env)" : "";
  } else if (p === "openai") {
    $("cfgBaseUrl").placeholder = "https://api.openai.com/v1";
    $("cfgModel").placeholder = "gpt-4o-mini";
    $("cfgEnvHint").textContent = envStatus.openai ? "(OPENAI_API_KEY detected in .env)" : "";
  } else if (p === "ollama") {
    $("cfgBaseUrl").placeholder = "http://localhost:11434";
    $("cfgModel").placeholder = "llama3.2";
  }
}
function openAiModal() {
  const cfg = loadAiConfig();
  $("cfgProvider").value = cfg.provider || "procedural";
  $("cfgApiKey").value = cfg.api_key || "";
  $("cfgBaseUrl").value = cfg.base_url || "";
  $("cfgModel").value = cfg.model || "";
  syncModalFields();
  $("aiModal").showModal();
}
$("aiSettingsBtn").onclick = openAiModal;
$("openAiSettingsBtn").onclick = openAiModal;
$("railSettingsBtn").onclick = openAiModal;
$("dashChangeEngineBtn").onclick = openAiModal;
$("cfgProvider").onchange = syncModalFields;
$("aiModalClose").onclick = () => $("aiModal").close();
$("aiModalSave").onclick = () => {
  saveAiConfig({
    provider: $("cfgProvider").value,
    api_key: $("cfgApiKey").value.trim(),
    base_url: $("cfgBaseUrl").value.trim(),
    model: $("cfgModel").value.trim(),
  });
  $("aiModal").close();
  showToast("Provider settings saved.", "ok");
};

/* Hash Router */
function parseRoute() {
  const raw = (location.hash || "#/").replace(/^#/, "");
  const m = raw.match(/^\/p\/([a-z0-9][a-z0-9_-]*)(?:\/(create|review|build|notes))?$/);
  if (m) return { view: m[2] || "create", slug: m[1] };
  return { view: "home", slug: null };
}

function updateNavLinks() {
  document.querySelectorAll(".step-pill").forEach((a) => {
    const step = a.dataset.step;
    a.href = `#/p/${currentSlug}/${step}`;
    a.classList.toggle("active", step === currentStep);
  });
  document.querySelectorAll(".rail-btn[data-rail]").forEach((a) => {
    const r = a.dataset.rail;
    if (r !== "home") a.href = `#/p/${currentSlug}/${r}`;
    a.classList.toggle("active", r === currentStep);
  });
  $("toReviewLink").href = `#/p/${currentSlug}/review`;
  $("toBuildLink").href = `#/p/${currentSlug}/build`;
  $("toNotesLink").href = `#/p/${currentSlug}/notes`;
  $("qaAiBtn").href = `#/p/${currentSlug}/create`;
  $("presetsStudioLink").href = `#/p/${currentSlug}/create`;
}

async function renderRoute() {
  const { view, slug } = parseRoute();
  currentStep = view;
  ["viewHome", "viewCreate", "viewReview", "viewBuild", "viewNotes"].forEach((id) => { $(id).hidden = true; });
  $("headerSteps").hidden = view === "home";

  if (view === "home") {
    $("viewHome").hidden = false;
    await loadDashboard();
    updateNavLinks();
    return;
  }

  currentSlug = slug;
  updateNavLinks();
  try {
    await postJSON(`/api/projects/${encodeURIComponent(currentSlug)}/select`, {});
  } catch {
    location.hash = "#/";
    return;
  }

  await loadProjectState();
  if (view === "create") $("viewCreate").hidden = false;
  if (view === "review") $("viewReview").hidden = false;
  if (view === "build") {
    $("viewBuild").hidden = false;
    await syncBuiltFontUI();
  }
  if (view === "notes") {
    $("viewNotes").hidden = false;
    const hasFont = await checkBuiltFont();
    $("notesNeedBuild").hidden = hasFont;
    $("notesContent").hidden = !hasFont;
    if (hasFont) previewNotes();
  }
}
window.addEventListener("hashchange", renderRoute);

/* Bento Dashboard (View 0) */
function renderCoverageBars(glyphList) {
  const cats = [
    { key: "A-Z", max: 26, test: (c) => /^[A-Z]$/.test(c) },
    { key: "a-z", max: 26, test: (c) => /^[a-z]$/.test(c) },
    { key: "0-9", max: 10, test: (c) => /^[0-9]$/.test(c) },
    { key: "!?", max: 21, test: (c) => !/^[A-Za-z0-9]$/.test(c) },
    { key: "v1", max: 83, varIdx: 0 },
    { key: "v2", max: 83, varIdx: 1 },
    { key: "v3", max: 83, varIdx: 2 },
  ];
  const uniqueChars = new Set(glyphList.map((g) => g.char));
  const pctTotal = Math.round((uniqueChars.size / 83) * 100);
  $("chartPct").textContent = `${pctTotal}%`;
  $("chartVariants").textContent = `${glyphList.length} variants ready`;

  const values = cats.map((cat) => {
    let count = 0;
    if (cat.varIdx !== undefined) {
      count = glyphList.filter((g) => g.variant === cat.varIdx).length;
    } else {
      count = [...uniqueChars].filter(cat.test).length;
    }
    return { label: cat.key, pct: Math.min(100, Math.round((count / cat.max) * 100)) };
  });

  const maxPct = Math.max(...values.map((v) => v.pct), 1);
  const wrap = $("coverageBars");
  wrap.replaceChildren();
  values.forEach((v, idx) => {
    const col = document.createElement("div");
    const isPeak = v.pct === maxPct && v.pct > 0;
    col.className = "bar-col" + (isPeak || (maxPct === 1 && idx === 0) ? " highlight" : "");
    const h = Math.max(14, Math.round((v.pct / 100) * 58));
    col.innerHTML = `<div class="bar-track" title="${v.label}: ${v.pct}%"><div class="bar-fill" style="height:${h}px"></div></div><span class="bar-lbl">${v.label}</span>`;
    wrap.append(col);
  });
}

function renderDashPresets() {
  const wrap = $("dashPresetsList");
  if (!wrap || !presetsList.length) return;
  wrap.replaceChildren();
  presetsList.slice(0, 4).forEach((p) => {
    const row = document.createElement("div");
    row.className = "list-row";
    row.innerHTML = `
      <div class="list-left">
        <span class="avatar-circle" aria-hidden="true">${p.name.slice(0, 2).toUpperCase()}</span>
        <div class="list-text">
          <div class="list-name"></div>
          <div class="list-sub"></div>
        </div>
      </div>
      <div class="list-right">
        <button class="mini-btn" type="button">Use</button>
      </div>`;
    row.querySelector(".list-name").textContent = p.name;
    row.querySelector(".list-sub").textContent = p.prompt.slice(0, 46) + (p.prompt.length > 46 ? "…" : "");
    row.querySelector("button").onclick = () => {
      $("dashPrompt").value = p.prompt;
      $("dashFontName").value = p.name;
      $("aiPrompt").value = p.prompt;
      showToast(`Loaded "${p.name}" preset.`, "ok");
    };
    wrap.append(row);
  });
}

async function loadDashboard() {
  const data = await (await api("/api/projects")).json();
  projectsList = data.projects || [];
  currentSlug = data.active || (projectsList[0] && projectsList[0].slug) || "default";

  const activeProj = projectsList.find((p) => p.slug === currentSlug) || projectsList[0];
  const builtCount = projectsList.filter((p) => p.has_font).length;

  $("kpiProjects").textContent = String(projectsList.length);
  $("kpiBuilt").textContent = String(builtCount);

  if (activeProj) {
    $("heroGlyphCount").textContent = `${activeProj.chars} / 83`;
    $("heroFontSub").textContent = `${activeProj.name} · ${activeProj.has_font ? "TTF + WOFF2 built" : "Ready to create"}`;
    $("heroOpenBtn").href = `#/p/${encodeURIComponent(activeProj.slug)}/${activeProj.chars ? "review" : "create"}`;
    $("chartProjectPill").textContent = activeProj.name;
    $("specimenName").textContent = activeProj.name;
    $("specimenBadge").textContent = activeProj.has_woff2 ? "TTF · WOFF2" : (activeProj.has_font ? "TTF" : "DRAFT");
    $("specimenCard").href = `#/p/${encodeURIComponent(activeProj.slug)}/build`;
    if (!$("dashFontName").value) $("dashFontName").value = activeProj.name;

    const glyphList = await (await api(projUrl("/glyphs", activeProj.slug))).json();
    renderCoverageBars(glyphList);
    if (activeProj.has_font) {
      await loadPreviewFontFace(activeProj.slug);
    }
  }

  const grid = $("projectsGrid");
  grid.replaceChildren();
  for (const p of projectsList) {
    const row = document.createElement("div");
    row.className = "list-row";
    const initials = (p.name || "F").trim().slice(0, 2).toUpperCase();
    row.innerHTML = `
      <div class="list-left">
        <span class="avatar-circle" aria-hidden="true">${initials}</span>
        <div class="list-text">
          <div class="list-name"></div>
          <div class="list-sub">${p.chars}/83 chars &middot; ${p.has_font ? "Built" : "Draft"}</div>
        </div>
      </div>
      <div class="list-right">
        <a class="mini-btn primary" href="#/p/${encodeURIComponent(p.slug)}/${p.chars ? "review" : "create"}">Open</a>
        <a class="mini-btn" href="/api/projects/${encodeURIComponent(p.slug)}/export" title="Export .zip">Zip</a>
        <button class="mini-btn" data-act="rename" type="button" title="Rename">Edit</button>
        <button class="mini-btn" data-act="del" type="button" title="Delete">&times;</button>
      </div>`;
    row.querySelector(".list-name").textContent = p.name;
    row.querySelector('[data-act="rename"]').onclick = () => {
      projectModalMode = { kind: "rename", slug: p.slug };
      $("projectModalTitle").textContent = "Rename Font Project";
      $("projectModalSave").textContent = "Save";
      $("projectNameInput").value = p.name;
      $("projectNameError").hidden = true;
      $("projectModal").showModal();
    };
    row.querySelector('[data-act="del"]').onclick = () => {
      askConfirm("Delete Project", `Delete "${p.name}" and all its glyphs permanently?`, "Delete", async () => {
        await api(`/api/projects/${encodeURIComponent(p.slug)}`, { method: "DELETE" });
        showToast(`Deleted "${p.name}".`, "ok");
        loadDashboard();
      });
    };
    grid.append(row);
  }
}

/* Dashboard Quick Generate & Build */
$("dashGenerateBtn").onclick = async () => {
  const prompt = $("dashPrompt").value.trim();
  if (!prompt) {
    showToast("Enter a style prompt or pick a preset first.", "error");
    return;
  }
  const fontName = $("dashFontName").value.trim() || "My AI Font";
  const cfg = loadAiConfig();
  const btn = $("dashGenerateBtn");
  btn.disabled = true;
  btn.textContent = "Generating & building…";
  try {
    const created = await (await postJSON("/api/projects", { name: fontName })).json();
    currentSlug = created.slug;
    await postJSON(projUrl("/ai/generate", currentSlug), {
      prompt,
      mode: "full",
      provider: cfg.provider,
      config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
    });
    await postJSON(projUrl("/build", currentSlug), {});
    showToast(`Built "${fontName}"!`, "ok");
    location.hash = `#/p/${currentSlug}/build`;
  } catch (e) {
    showToast(e.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate & Build Font";
  }
};

/* New / Rename Project Modal */
function openNewProjectModal() {
  projectModalMode = { kind: "create", slug: null };
  $("projectModalTitle").textContent = "New Font Project";
  $("projectModalSave").textContent = "Create";
  $("projectNameInput").value = "";
  $("projectNameError").hidden = true;
  $("projectModal").showModal();
}
$("newProjectBtn").onclick = openNewProjectModal;
$("qaNewBtn").onclick = openNewProjectModal;
$("projectModalCancel").onclick = () => $("projectModal").close();
$("projectModalSave").onclick = async () => {
  const name = $("projectNameInput").value.trim();
  if (!name) {
    $("projectNameError").textContent = "Please enter a name for your font project.";
    $("projectNameError").hidden = false;
    return;
  }
  $("projectModal").close();
  if (projectModalMode.kind === "create") {
    const created = await (await postJSON("/api/projects", { name })).json();
    showToast(`Created "${created.name}".`, "ok");
    location.hash = `#/p/${created.slug}/create`;
  } else {
    await api(`/api/projects/${encodeURIComponent(projectModalMode.slug)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    showToast("Project renamed.", "ok");
    loadDashboard();
  }
};

/* Import .zip */
function triggerImport() { $("importZipFile").click(); }
$("qaImportBtn").onclick = triggerImport;
$("railImportBtn").onclick = triggerImport;
$("importZipFile").onchange = async () => {
  const f = $("importZipFile").files[0];
  $("importZipFile").value = "";
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  try {
    const res = await (await api("/api/projects/import", { method: "POST", body: fd })).json();
    showToast(`Imported "${res.name}" (${res.chars} chars).`, "ok");
    if (currentStep === "home") loadDashboard();
    else location.hash = `#/p/${res.slug}/review`;
  } catch (e) {
    showToast(e.message, "error");
  }
};

/* Mode Switcher in Step 1 */
function setCreateMode(mode) {
  const isAi = mode === "ai";
  $("tabAi").classList.toggle("active", isAi);
  $("tabScan").classList.toggle("active", !isAi);
  $("tabAi").setAttribute("aria-selected", String(isAi));
  $("tabScan").setAttribute("aria-selected", String(!isAi));
  $("panelAi").hidden = !isAi;
  $("panelScan").hidden = isAi;
}
$("tabAi").onclick = () => setCreateMode("ai");
$("tabScan").onclick = () => setCreateMode("scan");

/* Presets & Style Lock */
function updateLockUI() {
  $("styleLockBadge").hidden = !lockedStyle;
  $("clearLockBtn").hidden = !lockedStyle;
}
$("clearLockBtn").onclick = () => {
  lockedStyle = null;
  updateLockUI();
  showToast("Style unlocked.", "ok");
};

async function loadPresets() {
  try {
    const data = await (await api("/ai/presets")).json();
    envStatus = data.env || envStatus;
    allChars = data.all_chars || [];
    presetsList = data.presets || [];
    const wrap = $("presetChips");
    wrap.replaceChildren();
    presetsList.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip" + (idx === 0 ? " active" : "");
      btn.textContent = p.name;
      btn.onclick = () => {
        wrap.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
        btn.classList.add("active");
        $("aiPrompt").value = p.prompt;
        lockedStyle = null;
        updateLockUI();
      };
      wrap.append(btn);
    });
    if (!$("aiPrompt").value && presetsList.length) $("aiPrompt").value = presetsList[0].prompt;
    if (!$("dashPrompt").value && presetsList.length) $("dashPrompt").value = presetsList[0].prompt;
    renderDashPresets();
  } catch {}
}

function setProgress(pct, text) {
  $("aiProgressWrap").hidden = false;
  $("aiProgressPct").textContent = `${Math.round(pct)}%`;
  $("aiProgressFill").style.width = `${Math.min(100, Math.max(0, pct))}%`;
  $("aiProgressText").textContent = text;
}

async function runGeneration(mode) {
  const prompt = $("aiPrompt").value.trim();
  if (!prompt) {
    $("aiPromptError").textContent = "Describe a font style or pick a preset above.";
    $("aiPromptError").hidden = false;
    return;
  }
  $("aiPromptError").hidden = true;

  const cfg = loadAiConfig();
  activeAbort = new AbortController();
  $("aiSampleBtn").disabled = true;
  $("aiFullBtn").disabled = true;
  $("aiCancelBtn").hidden = false;

  try {
    if (mode === "sample") {
      setProgress(25, "Generating 11 sample characters…");
      const res = await (await postJSON(projUrl("/ai/generate"), {
        prompt, mode: "sample", provider: cfg.provider,
        config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
      }, activeAbort.signal)).json();
      lockedStyle = res.style || null;
      updateLockUI();
      setProgress(100, `Sample ready (${res.chars_generated} chars). Style locked for full font.`);
      showToast("Sample generated and style locked!", "ok");
    } else {
      const chars = allChars.length ? allChars : null;
      const batchSize = cfg.provider === "procedural" ? 83 : 14;
      if (!chars || batchSize >= chars.length) {
        setProgress(30, "Generating all 83 characters…");
        const res = await (await postJSON(projUrl("/ai/generate"), {
          prompt, mode: "full", provider: cfg.provider, style_lock: lockedStyle,
          config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
        }, activeAbort.signal)).json();
        lockedStyle = res.style || lockedStyle;
        updateLockUI();
        setProgress(100, `Generated all ${res.chars_generated} characters.`);
      } else {
        let done = 0;
        for (let i = 0; i < chars.length; i += batchSize) {
          const chunk = chars.slice(i, i + batchSize);
          setProgress((done / chars.length) * 100, `Generating batch ${Math.floor(i / batchSize) + 1} (${chunk.join(" ")})…`);
          const res = await (await postJSON(projUrl("/ai/generate"), {
            prompt, mode: "chars", chars: chunk, provider: cfg.provider, style_lock: lockedStyle,
            config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
          }, activeAbort.signal)).json();
          if (!lockedStyle && res.style) { lockedStyle = res.style; updateLockUI(); }
          done += chunk.length;
        }
        setProgress(100, `Generated all ${done} characters.`);
      }
      showToast("Full 83-character font generated!", "ok");
    }
    $("toReviewLink").hidden = false;
    await loadProjectState();
  } catch (e) {
    if (e.name === "AbortError") {
      setProgress(0, "Generation cancelled.");
      showToast("Generation cancelled.");
    } else {
      setProgress(0, e.message);
      showToast(e.message, "error");
    }
  } finally {
    activeAbort = null;
    $("aiSampleBtn").disabled = false;
    $("aiFullBtn").disabled = false;
    $("aiCancelBtn").hidden = true;
  }
}
$("aiSampleBtn").onclick = () => runGeneration("sample");
$("aiFullBtn").onclick = () => runGeneration("full");
$("aiCancelBtn").onclick = () => { if (activeAbort) activeAbort.abort(); };

/* Handwriting Upload & Thresholds */
function logLine(text, cls) {
  const li = document.createElement("li");
  li.textContent = text;
  li.className = cls;
  $("log").prepend(li);
}
async function uploadFiles(files) {
  for (const f of files) {
    const fd = new FormData();
    fd.append("file", f);
    try {
      const res = await (await api(projUrl("/upload"), { method: "POST", body: fd })).json();
      uploadedPages.add(res.page);
      const flagged = res.flagged.length ? ` ${res.flagged.length} to check: ${res.flagged.join(" ")}` : " All characters found.";
      logLine(`${f.name}: page ${res.page + 1} read.${flagged}`, res.flagged.length ? "bad" : "good");
    } catch (e) {
      logLine(`${f.name}: ${e.message}`, "bad");
    }
  }
  await loadProjectState();
}

const drop = $("drop"), fileInput = $("file");
drop.onclick = () => fileInput.click();
drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); } };
fileInput.onchange = () => { uploadFiles([...fileInput.files]); fileInput.value = ""; };
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); uploadFiles([...e.dataTransfer.files]); };
$("cameraBtn").onclick = () => $("cameraInput").click();
$("cameraInput").onchange = () => { uploadFiles([...$("cameraInput").files]); $("cameraInput").value = ""; };

function renderThresholds(pages, thresholds) {
  const row = $("thresholds");
  row.replaceChildren();
  [...pages].sort().forEach((p) => {
    const label = document.createElement("label");
    label.className = "inline-label";
    label.innerHTML = `Page ${p + 1} ink <input type="range" min="-45" max="7" step="4"> <span></span>`;
    const input = label.querySelector("input"), out = label.querySelector("span");
    input.value = -(thresholds[String(p)] || 0);
    out.textContent = input.value > 0 ? "thicker" : input.value < 0 ? "thinner" : "";
    input.onchange = async () => {
      try {
        await postJSON(projUrl(`/page/${p}/threshold`), { offset: -Number(input.value) });
        await loadProjectState();
      } catch (e) { logLine(e.message, "bad"); }
    };
    row.append(label);
  });
}

/* Review Grid & Inspector Dialog */
function charCategory(ch) {
  if (/^[A-Z]$/.test(ch)) return "upper";
  if (/^[a-z]$/.test(ch)) return "lower";
  if (/^[0-9]$/.test(ch)) return "digit";
  return "punct";
}
function openInspector(ch) {
  inspectorChar = ch;
  $("inspectorChar").textContent = `"${ch}"`;
  $("regenTweak").value = "";
  renderInspectorVariants();
  $("inspectorModal").showModal();
}
function renderInspectorVariants() {
  const grid = $("inspectorGrid");
  grid.replaceChildren();
  const gs = allGlyphs.filter((g) => g.char === inspectorChar);
  const bust = Date.now();
  gs.forEach((g) => {
    const card = document.createElement("div");
    card.className = "inspector-card";
    const isOff = disabled.has(g.stem);
    const flagText = g.flags.length ? ` (${g.flags.join(", ")})` : "";
    card.innerHTML = `
      <img alt="${g.char} variant ${g.variant + 1}" src="${projUrl(`/glyph/${g.stem}.png?t=${bust}`)}">
      <div style="font-size:0.8rem; margin-bottom:6px">v${g.variant + 1}${flagText}</div>
      <button class="${isOff ? "secondary" : ""}" type="button" style="width:100%; min-height:36px">${isOff ? "Excluded" : "Included"}</button>`;
    card.querySelector("button").onclick = async () => {
      disabled.has(g.stem) ? disabled.delete(g.stem) : disabled.add(g.stem);
      await postJSON(projUrl("/settings"), { disabled: [...disabled] });
      renderInspectorVariants();
      renderGlyphGrid();
    };
    grid.append(card);
  });
}
$("inspectorClose").onclick = () => $("inspectorModal").close();
$("regenConfirm").onclick = async () => {
  if (!inspectorChar) return;
  const ch = inspectorChar;
  const tweak = $("regenTweak").value.trim();
  const prompt = $("aiPrompt").value.trim() || "Handwriting";
  const cfg = loadAiConfig();
  $("regenConfirm").disabled = true;
  try {
    regenCounter += 1;
    await postJSON(projUrl("/ai/generate"), {
      prompt, mode: "chars", chars: [ch], tweak, seed_offset: regenCounter * 17,
      style_lock: lockedStyle, provider: cfg.provider,
      config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
    });
    await loadProjectState();
    renderInspectorVariants();
    showToast(`Regenerated "${ch}".`, "ok");
  } catch (e) {
    showToast(e.message, "error");
  } finally {
    $("regenConfirm").disabled = false;
  }
};

function renderGlyphGrid() {
  const byChar = new Map();
  allGlyphs.forEach((g) => {
    if (!byChar.has(g.char)) byChar.set(g.char, []);
    byChar.get(g.char).push(g);
  });
  const box = $("glyphs");
  box.replaceChildren();
  $("reviewEmpty").hidden = allGlyphs.length > 0;
  const bust = Date.now();
  let shown = 0;

  for (const [ch, gs] of byChar) {
    const hasFlag = gs.some((g) => g.flags.length > 0);
    const hasDisabled = gs.some((g) => disabled.has(g.stem));
    const cat = charCategory(ch);
    if (activeFilter === "upper" && cat !== "upper") continue;
    if (activeFilter === "lower" && cat !== "lower") continue;
    if (activeFilter === "digit" && cat !== "digit") continue;
    if (activeFilter === "punct" && cat !== "punct") continue;
    if (activeFilter === "flagged" && !hasFlag) continue;
    if (activeFilter === "disabled" && !hasDisabled) continue;

    shown += 1;
    const tile = document.createElement("div");
    tile.className = "g";
    tile.tabIndex = 0;
    tile.innerHTML = `
      <div class="g-head">
        <span class="g-char"></span>
        <button type="button" class="g-inspect" aria-label="Inspect or regenerate character">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        </button>
      </div>
      <div class="vs"></div>`;
    tile.querySelector(".g-char").textContent = ch;
    tile.querySelector(".g-inspect").onclick = () => openInspector(ch);

    for (const g of gs) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = (g.flags.length ? "flag " : "") + (disabled.has(g.stem) ? "off" : "");
      b.setAttribute("aria-pressed", String(!disabled.has(g.stem)));
      b.title = `${ch}, version ${g.variant + 1}${g.flags.length ? " (" + g.flags.join(", ") + ")" : ""}`;
      b.innerHTML = `<img alt="${ch} v${g.variant + 1}" loading="lazy" src="${projUrl(`/glyph/${g.stem}.png?t=${bust}`)}">`;
      b.onclick = async () => {
        disabled.has(g.stem) ? disabled.delete(g.stem) : disabled.add(g.stem);
        b.classList.toggle("off", disabled.has(g.stem));
        b.setAttribute("aria-pressed", String(!disabled.has(g.stem)));
        await postJSON(projUrl("/settings"), { disabled: [...disabled] });
      };
      tile.querySelector(".vs").append(b);
    }
    box.append(tile);
  }
  $("filterCount").textContent = `${shown} character${shown === 1 ? "" : "s"} shown`;
}

$("glyphs").addEventListener("keydown", (e) => {
  if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
  const cards = [...$("glyphs").querySelectorAll(".g")];
  const idx = cards.indexOf(e.target.closest(".g"));
  if (idx === -1) return;
  e.preventDefault();
  const cols = Math.max(1, Math.floor($("glyphs").clientWidth / 184));
  const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : e.key === "ArrowDown" ? cols : -cols;
  const next = cards[Math.min(cards.length - 1, Math.max(0, idx + delta))];
  if (next) next.focus();
});

$("filterPills").onclick = (e) => {
  const btn = e.target.closest("[data-filter]");
  if (!btn) return;
  activeFilter = btn.dataset.filter;
  $("filterPills").querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c === btn));
  renderGlyphGrid();
};
$("enableAllBtn").onclick = async () => {
  disabled.clear();
  await postJSON(projUrl("/settings"), { disabled: [] });
  renderGlyphGrid();
  showToast("All variants enabled.", "ok");
};
$("disableFlaggedBtn").onclick = async () => {
  allGlyphs.forEach((g) => { if (g.flags.length) disabled.add(g.stem); });
  await postJSON(projUrl("/settings"), { disabled: [...disabled] });
  renderGlyphGrid();
  showToast("Flagged variants disabled.", "ok");
};

/* Project State */
async function loadProjectState() {
  const [list, settings] = await Promise.all([
    (await api(projUrl("/glyphs"))).json(),
    (await api(projUrl("/settings"))).json(),
  ]);
  allGlyphs = list;
  disabled = new Set(settings.disabled || []);
  const unique = new Set(list.map((g) => g.char)).size;
  $("toReviewLink").hidden = unique === 0;

  $("family").value = settings.family || "My Handwriting";
  $("designer").value = settings.designer || "";
  $("version").value = settings.version || "1.0";
  $("license").value = settings.license || "You own this font. Created with OpenFont.";

  renderThresholds(uploadedPages, settings.threshold || {});
  renderGlyphGrid();
}

/* Build, WOFF2, CSS & Live Tester */
async function saveMetadata() {
  await postJSON(projUrl("/settings"), {
    family: $("family").value,
    designer: $("designer").value,
    version: $("version").value,
    license: $("license").value,
  });
}
["family", "designer", "version", "license"].forEach((id) => $(id).addEventListener("change", saveMetadata));

async function checkBuiltFont(slug = currentSlug) {
  const r = await fetch(projUrl("/font.ttf", slug), { method: "HEAD" });
  return r.ok;
}
async function loadPreviewFontFace(slug = currentSlug) {
  try {
    const face = new FontFace("OpenFontPreview", `url(${projUrl(`/font.ttf?inline=1&t=${Date.now()}`, slug)})`);
    document.fonts.add(await face.load());
  } catch {}
}
async function syncBuiltFontUI() {
  const hasFont = await checkBuiltFont();
  $("dlTtf").href = projUrl("/font.ttf");
  $("dlWoff2").href = projUrl("/font.woff2");
  $("dlTtf").hidden = !hasFont;
  $("dlWoff2").hidden = !hasFont;
  $("typeTester").hidden = !hasFont;
  $("toNotesLink").hidden = !hasFont;
  $("cssSnippetWrap").hidden = !hasFont;
  if (hasFont) {
    await loadPreviewFontFace();
    $("cssSnippet").textContent = await (await api(projUrl("/font.css"))).text();
  }
}

$("buildBtn").onclick = async () => {
  const btn = $("buildBtn");
  btn.disabled = true;
  $("buildStatus").textContent = "Building…";
  try {
    await saveMetadata();
    const res = await (await postJSON(projUrl("/build"), {})).json();
    $("buildStatus").textContent = `Built "${res.family}" (${res.characters} chars).`;
    await syncBuiltFontUI();
    showToast(`Font "${res.family}" built (TTF + WOFF2)!`, "ok");
  } catch (e) {
    $("buildStatus").textContent = e.message;
    showToast(e.message, "error");
  } finally {
    btn.disabled = false;
  }
};

$("testerSize").oninput = () => { $("testerText").style.fontSize = `${$("testerSize").value}px`; };
$("copyCssBtn").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("cssSnippet").textContent);
    showToast("CSS @font-face snippet copied.", "ok");
  } catch {
    showToast("Could not access clipboard.", "error");
  }
};
$("resetProjectBtn").onclick = () => {
  askConfirm("Clear Glyphs", "Remove all glyphs and built font files from this project?", "Clear", async () => {
    await postJSON(projUrl("/reset"), {});
    uploadedPages.clear();
    lockedStyle = null;
    updateLockUI();
    await loadProjectState();
    await syncBuiltFontUI();
    showToast("Project cleared.", "ok");
  });
};

/* Notes Studio */
const noteBody = (format) => ({
  text: $("text").value, size: Number($("size").value), color: $("color").value,
  paper: $("paper").value, lined: $("lined").checked, format, seed,
  sheet: $("sheet").value, lift: Number($("lift").value), mistakes: Number($("mistakes").value) / 100,
});

let notesTimer;
function previewNotes() {
  clearTimeout(notesTimer);
  $("preview").innerHTML = `<div class="skeleton" aria-label="Rendering preview"></div>`;
  notesTimer = setTimeout(async () => {
    try {
      const blob = await (await postJSON(projUrl("/notes"), { ...noteBody("png"), first_page: true })).blob();
      const img = new Image();
      img.alt = "Preview of your handwritten note";
      img.src = URL.createObjectURL(blob);
      $("preview").replaceChildren(img);
    } catch (e) {
      $("preview").textContent = e.message;
    }
  }, 400);
}
["text", "size", "color", "paper", "lined", "sheet", "lift", "mistakes"].forEach((id) => $(id).addEventListener("input", previewNotes));
document.querySelectorAll(".swatch").forEach((sw) => {
  sw.onclick = () => { $("color").value = sw.dataset.color; previewNotes(); };
});
function syncPaperControls() {
  const notebook = $("paper").value === "Notebook";
  $("sheetLabel").hidden = !notebook;
  $("linedLabel").hidden = notebook;
  $("liftOut").textContent = `${$("lift").value} px`;
  const m = Number($("mistakes").value);
  $("mistakesOut").textContent = m ? `${m.toFixed(1)}% of words` : "Off";
}
["paper", "lift", "mistakes"].forEach((id) => $(id).addEventListener("input", syncPaperControls));

async function downloadNotes(format) {
  try {
    const blob = await (await postJSON(projUrl("/notes"), noteBody(format))).blob();
    const ext = blob.type === "application/zip" ? "zip" : format;
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `notes.${ext}` });
    a.click();
  } catch (e) { showToast(e.message, "error"); }
}
$("pngBtn").onclick = () => downloadNotes("png");
$("pdfBtn").onclick = () => downloadNotes("pdf");

/* Boot */
initTheme();
updateProviderLabel();
loadPresets();
renderRoute();
