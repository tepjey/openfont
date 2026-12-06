import { api, askConfirm, postJSON, projUrl, showToast } from "./api.js";
import { loadAiConfig } from "./modals.js";
import { $, state } from "./state.js";

function setCreateMode(mode) {
  const isAi = mode === "ai";
  $("tabAi").classList.toggle("active", isAi);
  $("tabScan").classList.toggle("active", !isAi);
  $("tabAi").setAttribute("aria-selected", String(isAi));
  $("tabScan").setAttribute("aria-selected", String(!isAi));
  $("panelAi").hidden = !isAi;
  $("panelScan").hidden = isAi;
}

function updateLockUI() {
  $("styleLockBadge").hidden = !state.lockedStyle;
  $("clearLockBtn").hidden = !state.lockedStyle;
}

export async function loadPresets() {
  try {
    const data = await (await api("/ai/presets")).json();
    state.envStatus = data.env || state.envStatus;
    state.allChars = data.all_chars || [];
    state.presetsList = data.presets || [];
    const wrap = $("presetChips");
    wrap.replaceChildren();
    state.presetsList.forEach((p, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip" + (idx === 0 ? " active" : "");
      btn.textContent = p.name;
      btn.onclick = () => {
        wrap.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
        btn.classList.add("active");
        $("aiPrompt").value = p.prompt;
        state.lockedStyle = null;
        updateLockUI();
      };
      wrap.append(btn);
    });
    if (!$("aiPrompt").value && state.presetsList.length) $("aiPrompt").value = state.presetsList[0].prompt;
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
  state.activeAbort = new AbortController();
  $("aiSampleBtn").disabled = true;
  $("aiFullBtn").disabled = true;
  $("aiCancelBtn").hidden = false;

  try {
    if (mode === "sample") {
      setProgress(25, "Generating 11 sample characters…");
      const res = await (await postJSON(projUrl("/ai/generate"), {
        prompt, mode: "sample", provider: cfg.provider,
        config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
      }, state.activeAbort.signal)).json();
      state.lockedStyle = res.style || null;
      updateLockUI();
      setProgress(100, `Sample ready (${res.chars_generated} chars). Style locked for full font.`);
      showToast("Sample generated and style locked!", "ok");
    } else {
      const chars = state.allChars.length ? state.allChars : null;
      const batchSize = cfg.provider === "procedural" ? 83 : 14;
      if (!chars || batchSize >= chars.length) {
        setProgress(30, "Generating all 83 characters…");
        const res = await (await postJSON(projUrl("/ai/generate"), {
          prompt, mode: "full", provider: cfg.provider, style_lock: state.lockedStyle,
          config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
        }, state.activeAbort.signal)).json();
        state.lockedStyle = res.style || state.lockedStyle;
        updateLockUI();
        setProgress(100, `Generated all ${res.chars_generated} characters.`);
      } else {
        let done = 0;
        for (let i = 0; i < chars.length; i += batchSize) {
          const chunk = chars.slice(i, i + batchSize);
          setProgress((done / chars.length) * 100, `Generating batch ${Math.floor(i / batchSize) + 1} (${chunk.join(" ")})…`);
          const res = await (await postJSON(projUrl("/ai/generate"), {
            prompt, mode: "chars", chars: chunk, provider: cfg.provider, style_lock: state.lockedStyle,
            config: { api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model },
          }, state.activeAbort.signal)).json();
          if (!state.lockedStyle && res.style) { state.lockedStyle = res.style; updateLockUI(); }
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
    state.activeAbort = null;
    $("aiSampleBtn").disabled = false;
    $("aiFullBtn").disabled = false;
    $("aiCancelBtn").hidden = true;
  }
}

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
      state.uploadedPages.add(res.page);
      const flagged = res.flagged.length ? ` ${res.flagged.length} to check: ${res.flagged.join(" ")}` : " All characters found.";
      logLine(`${f.name}: page ${res.page + 1} read.${flagged}`, res.flagged.length ? "bad" : "good");
    } catch (e) {
      logLine(`${f.name}: ${e.message}`, "bad");
    }
  }
  await loadProjectState();
}

function renderThresholds(pages, thresholds) {
  const row = $("thresholds");
  row.replaceChildren();
  [...pages].sort().forEach((p) => {
    const label = document.createElement("label");
    label.className = "inline-label";
    label.innerHTML = `Page ${p + 1} ink <input type="range" min="-45" max="7" step="4"> <span></span>`;
    const input = label.querySelector("input");
    const out = label.querySelector("span");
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

function charCategory(ch) {
  if (/^[A-Z]$/.test(ch)) return "upper";
  if (/^[a-z]$/.test(ch)) return "lower";
  if (/^[0-9]$/.test(ch)) return "digit";
  return "punct";
}

function renderInspectorVariants() {
  const grid = $("inspectorGrid");
  grid.replaceChildren();
  const gs = state.allGlyphs.filter((g) => g.char === state.inspectorChar);
  const bust = Date.now();
  gs.forEach((g) => {
    const card = document.createElement("div");
    card.className = "inspector-card";
    const isOff = state.disabled.has(g.stem);
    const flagText = g.flags.length ? ` (${g.flags.join(", ")})` : "";
    card.innerHTML = `
      <img alt="${g.char} variant ${g.variant + 1}" src="${projUrl(`/glyph/${g.stem}.png?t=${bust}`)}">
      <div style="font-size:0.8rem; margin-bottom:6px">v${g.variant + 1}${flagText}</div>
      <button class="${isOff ? "secondary" : ""}" type="button" style="width:100%; min-height:36px">${isOff ? "Excluded" : "Included"}</button>`;
    card.querySelector("button").onclick = async () => {
      state.disabled.has(g.stem) ? state.disabled.delete(g.stem) : state.disabled.add(g.stem);
      await postJSON(projUrl("/settings"), { disabled: [...state.disabled] });
      renderInspectorVariants();
      renderGlyphGrid();
    };
    grid.append(card);
  });
}

function openInspector(ch) {
  state.inspectorChar = ch;
  $("inspectorChar").textContent = `"${ch}"`;
  $("regenTweak").value = "";
  renderInspectorVariants();
  $("inspectorModal").showModal();
}

export function renderGlyphGrid() {
  const byChar = new Map();
  state.allGlyphs.forEach((g) => {
    if (!byChar.has(g.char)) byChar.set(g.char, []);
    byChar.get(g.char).push(g);
  });
  const box = $("glyphs");
  box.replaceChildren();
  $("reviewEmpty").hidden = state.allGlyphs.length > 0;
  const bust = Date.now();
  let shown = 0;

  for (const [ch, gs] of byChar) {
    const hasFlag = gs.some((g) => g.flags.length > 0);
    const hasDisabled = gs.some((g) => state.disabled.has(g.stem));
    const cat = charCategory(ch);
    if (state.activeFilter === "upper" && cat !== "upper") continue;
    if (state.activeFilter === "lower" && cat !== "lower") continue;
    if (state.activeFilter === "digit" && cat !== "digit") continue;
    if (state.activeFilter === "punct" && cat !== "punct") continue;
    if (state.activeFilter === "flagged" && !hasFlag) continue;
    if (state.activeFilter === "disabled" && !hasDisabled) continue;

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
      b.className = (g.flags.length ? "flag " : "") + (state.disabled.has(g.stem) ? "off" : "");
      b.setAttribute("aria-pressed", String(!state.disabled.has(g.stem)));
      b.title = `${ch}, version ${g.variant + 1}${g.flags.length ? " (" + g.flags.join(", ") + ")" : ""}`;
      b.innerHTML = `<img alt="${ch} v${g.variant + 1}" loading="lazy" src="${projUrl(`/glyph/${g.stem}.png?t=${bust}`)}">`;
      b.onclick = async () => {
        state.disabled.has(g.stem) ? state.disabled.delete(g.stem) : state.disabled.add(g.stem);
        b.classList.toggle("off", state.disabled.has(g.stem));
        b.setAttribute("aria-pressed", String(!state.disabled.has(g.stem)));
        await postJSON(projUrl("/settings"), { disabled: [...state.disabled] });
      };
      tile.querySelector(".vs").append(b);
    }
    box.append(tile);
  }
  $("filterCount").textContent = `${shown} character${shown === 1 ? "" : "s"} shown`;
}

export async function loadProjectState() {
  const [list, settings] = await Promise.all([
    (await api(projUrl("/glyphs"))).json(),
    (await api(projUrl("/settings"))).json(),
  ]);
  state.allGlyphs = list;
  state.disabled = new Set(settings.disabled || []);
  const unique = new Set(list.map((g) => g.char)).size;
  $("toReviewLink").hidden = unique === 0;

  $("family").value = settings.family || "My Handwriting";
  $("designer").value = settings.designer || "";
  $("version").value = settings.version || "1.0";
  $("license").value = settings.license || "You own this font. Created with OpenFont.";

  renderThresholds(state.uploadedPages, settings.threshold || {});
  renderGlyphGrid();
}

async function saveMetadata() {
  await postJSON(projUrl("/settings"), {
    family: $("family").value,
    designer: $("designer").value,
    version: $("version").value,
    license: $("license").value,
  });
}

export async function checkBuiltFont(slug = state.currentSlug) {
  const r = await fetch(projUrl("/font.ttf", slug), { method: "HEAD" });
  return r.ok;
}

export async function loadPreviewFontFace(slug = state.currentSlug) {
  try {
    const face = new FontFace("OpenFontPreview", `url(${projUrl(`/font.ttf?inline=1&t=${Date.now()}`, slug)})`);
    document.fonts.add(await face.load());
  } catch {}
}

export async function syncBuiltFontUI() {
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

export function initLabHandlers() {
  $("tabAi").onclick = () => setCreateMode("ai");
  $("tabScan").onclick = () => setCreateMode("scan");

  $("clearLockBtn").onclick = () => {
    state.lockedStyle = null;
    updateLockUI();
    showToast("Style unlocked.", "ok");
  };

  $("aiSampleBtn").onclick = () => runGeneration("sample");
  $("aiFullBtn").onclick = () => runGeneration("full");
  $("aiCancelBtn").onclick = () => { if (state.activeAbort) state.activeAbort.abort(); };

  const drop = $("drop");
  const fileInput = $("file");
  drop.onclick = () => fileInput.click();
  drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); } };
  fileInput.onchange = () => { uploadFiles([...fileInput.files]); fileInput.value = ""; };
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); uploadFiles([...e.dataTransfer.files]); };
  $("cameraBtn").onclick = () => $("cameraInput").click();
  $("cameraInput").onchange = () => { uploadFiles([...$("cameraInput").files]); $("cameraInput").value = ""; };

  $("inspectorClose").onclick = () => $("inspectorModal").close();
  $("regenConfirm").onclick = async () => {
    if (!state.inspectorChar) return;
    const ch = state.inspectorChar;
    const tweak = $("regenTweak").value.trim();
    const prompt = $("aiPrompt").value.trim() || "Handwriting";
    const cfg = loadAiConfig();
    $("regenConfirm").disabled = true;
    try {
      state.regenCounter += 1;
      await postJSON(projUrl("/ai/generate"), {
        prompt, mode: "chars", chars: [ch], tweak, seed_offset: state.regenCounter * 17,
        style_lock: state.lockedStyle, provider: cfg.provider,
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
    state.activeFilter = btn.dataset.filter;
    $("filterPills").querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c === btn));
    renderGlyphGrid();
  };

  $("enableAllBtn").onclick = async () => {
    state.disabled.clear();
    await postJSON(projUrl("/settings"), { disabled: [] });
    renderGlyphGrid();
    showToast("All variants enabled.", "ok");
  };

  $("disableFlaggedBtn").onclick = async () => {
    state.allGlyphs.forEach((g) => { if (g.flags.length) state.disabled.add(g.stem); });
    await postJSON(projUrl("/settings"), { disabled: [...state.disabled] });
    renderGlyphGrid();
    showToast("Flagged variants disabled.", "ok");
  };

  ["family", "designer", "version", "license"].forEach((id) => $(id).addEventListener("change", saveMetadata));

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
      state.uploadedPages.clear();
      state.lockedStyle = null;
      updateLockUI();
      await loadProjectState();
      await syncBuiltFontUI();
      showToast("Project cleared.", "ok");
    });
  };
}
