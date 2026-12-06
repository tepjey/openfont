import { api, postJSON, showToast } from "./api.js";
import { loadAiConfig } from "./modals.js";
import { $, state } from "./state.js";

export async function ensureExploreData() {
  if (!state.exploreData) {
    state.exploreData = await (await api("/api/explore")).json();
  }
  return state.exploreData;
}

async function loadExploreFontFace(fontId) {
  const family = `ExploreFont_${fontId.replace(/[^a-z0-9]/gi, "_")}`;
  if (state.loadedExploreFonts.has(fontId)) return family;
  const face = new FontFace(family, `url(/api/explore/${encodeURIComponent(fontId)}/download.ttf?inline=1)`);
  document.fonts.add(await face.load());
  state.loadedExploreFonts.add(fontId);
  return family;
}

function specimenClass(category) {
  const c = (category || "").toLowerCase();
  if (c === "handwriting") return "is-handwriting";
  if (c === "mono") return "is-mono";
  if (c === "display") return "is-display";
  if (c === "serif") return "is-serif";
  return "";
}

async function cloneExploreFont(fontId, name, btn) {
  btn.disabled = true;
  const prev = btn.textContent;
  btn.textContent = "Cloning…";
  try {
    const res = await (await postJSON(`/api/explore/${encodeURIComponent(fontId)}/clone`, {})).json();
    state.currentSlug = res.slug;
    showToast(`Added "${name}" to Lab (${res.chars} chars).`, "ok");
    location.hash = `#/p/${res.slug}/review`;
  } catch (e) {
    showToast(e.message, "error");
    btn.disabled = false;
    btn.textContent = prev;
  }
}

export function buildExploreCard(f, { compact = false, sampleText = "Aa Bb Cc 123" } = {}) {
  const card = document.createElement("div");
  card.className = "font-card";
  const specCls = specimenClass(f.category);
  const faceName = state.loadedExploreFonts.has(f.id) ? `ExploreFont_${f.id.replace(/[^a-z0-9]/gi, "_")}` : "";
  card.innerHTML = `
    <div>
      <div class="font-card-head">
        <div>
          <h4 class="font-card-title"></h4>
          <div class="font-card-meta"></div>
        </div>
        <span class="pill-badge"></span>
      </div>
      <div class="font-specimen ${specCls}" style="margin-top:10px${faceName ? `; font-family:'${faceName}', var(--font-sans)` : ""}"></div>
      ${compact ? "" : '<p class="font-card-desc" style="margin-top:10px"></p>'}
    </div>
    <div class="font-card-actions">
      <a class="mini-btn primary" href="/api/explore/${encodeURIComponent(f.id)}/download.ttf">Download .ttf</a>
      ${!compact && f.has_woff2 ? `<a class="mini-btn" href="/api/explore/${encodeURIComponent(f.id)}/download.woff2">.woff2</a>` : ""}
      ${!compact && !f.bundled ? '<button class="mini-btn" data-act="preview" type="button">Live Preview</button>' : ""}
      ${f.preset_id ? '<button class="mini-btn" data-act="clone" type="button">Open in Lab</button>' : ""}
    </div>`;
  card.querySelector(".font-card-title").textContent = f.name;
  card.querySelector(".font-card-meta").textContent = f.category;
  card.querySelector(".pill-badge").textContent = f.license;
  const specEl = card.querySelector(".font-specimen");
  specEl.textContent = sampleText;
  if (!compact) card.querySelector(".font-card-desc").textContent = f.description;

  if (f.bundled || f.built) {
    loadExploreFontFace(f.id).then((fam) => {
      specEl.style.fontFamily = `'${fam}', var(--font-sans)`;
    }).catch(() => {});
  }

  const previewBtn = card.querySelector('[data-act="preview"]');
  if (previewBtn) {
    previewBtn.onclick = async () => {
      previewBtn.disabled = true;
      previewBtn.textContent = "Loading…";
      try {
        const fam = await loadExploreFontFace(f.id);
        specEl.style.fontFamily = `'${fam}', var(--font-sans)`;
        f.built = true;
        previewBtn.textContent = "Loaded";
      } catch (e) {
        showToast(e.message, "error");
        previewBtn.disabled = false;
        previewBtn.textContent = "Live Preview";
      }
    };
  }

  const cloneBtn = card.querySelector('[data-act="clone"]');
  if (cloneBtn) {
    cloneBtn.onclick = () => cloneExploreFont(f.id, f.name, cloneBtn);
  }
  return card;
}

export function renderExploreView() {
  if (!state.exploreData) return;
  const sample = $("exploreSampleInput").value.trim() || "The quick brown fox jumps over 123 lazy dogs";
  const localFonts = (state.exploreData.fonts || []).filter(
    (f) => state.exploreCategory === "all" || f.category === state.exploreCategory,
  );
  const localGrid = $("exploreLocalGrid");
  localGrid.replaceChildren();
  $("exploreLocalSection").hidden = localFonts.length === 0;
  localFonts.forEach((f) => localGrid.append(buildExploreCard(f, { compact: false, sampleText: sample })));
}

export async function loadExploreView() {
  try {
    await ensureExploreData();
    renderExploreView();
  } catch (e) {
    showToast(e.message, "error");
  }
}

async function runFontFinder(file) {
  if (!file) return;
  $("finderPreviewImg").src = URL.createObjectURL(file);
  $("finderPreviewWrap").hidden = false;
  $("finderResults").innerHTML = `<div class="finder-empty">Analyzing font traits and matching Google Fonts…</div>`;

  const cfg = loadAiConfig();
  const fd = new FormData();
  fd.append("file", file);
  fd.append("provider", cfg.provider);
  fd.append("config", JSON.stringify({ api_key: cfg.api_key, base_url: cfg.base_url, model: cfg.model }));

  try {
    const res = await (await api("/api/explore/find", { method: "POST", body: fd })).json();
    $("finderMethodBadge").textContent = res.method === "ai_vision" ? "AI Vision" : "OpenCV Local";
    const wrap = $("finderResults");
    wrap.replaceChildren();
    (res.matches || []).forEach((m, idx) => {
      const card = document.createElement("div");
      card.className = "finder-match-card";
      card.innerHTML = `
        <div class="finder-match-top">
          <div class="row" style="gap:10px">
            <span class="finder-match-rank">${idx + 1}</span>
            <div>
              <div class="font-card-title"></div>
              <div class="font-card-meta"></div>
            </div>
          </div>
          <div class="row" style="gap:8px">
            <span class="pill-badge up">${m.accuracy}% match</span>
            <a class="mini-btn primary" target="_blank" rel="noopener">Google Fonts &nearr;</a>
          </div>
        </div>
        <div class="finder-acc-track"><div class="finder-acc-fill" style="width:${m.accuracy}%"></div></div>
        <p class="font-card-desc"></p>`;
      card.querySelector(".font-card-title").textContent = m.name;
      card.querySelector(".font-card-meta").textContent = `${m.category} · ${m.license || "SIL OFL 1.1"}`;
      card.querySelector("a").href = m.url;
      card.querySelector(".font-card-desc").textContent = m.reason || "";
      wrap.append(card);
    });
  } catch (e) {
    $("finderResults").innerHTML = `<div class="finder-empty"></div>`;
    $("finderResults").firstElementChild.textContent = e.message;
    showToast(e.message, "error");
  }
}

export function initExploreHandlers() {
  $("exploreFilterPills").onclick = (e) => {
    const btn = e.target.closest("[data-cat]");
    if (!btn) return;
    state.exploreCategory = btn.dataset.cat;
    $("exploreFilterPills").querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c === btn));
    renderExploreView();
  };
  $("exploreSampleInput").addEventListener("input", () => {
    const sample = $("exploreSampleInput").value.trim() || "The quick brown fox jumps over 123 lazy dogs";
    document.querySelectorAll("#viewExplore .font-specimen").forEach((el) => { el.textContent = sample; });
  });

  const finderDrop = $("finderDrop");
  const finderFile = $("finderFile");
  finderDrop.onclick = () => finderFile.click();
  finderDrop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); finderFile.click(); } };
  finderFile.onchange = () => { if (finderFile.files[0]) runFontFinder(finderFile.files[0]); finderFile.value = ""; };
  finderDrop.ondragover = (e) => { e.preventDefault(); finderDrop.classList.add("over"); };
  finderDrop.ondragleave = () => finderDrop.classList.remove("over");
  finderDrop.ondrop = (e) => { e.preventDefault(); finderDrop.classList.remove("over"); if (e.dataTransfer.files[0]) runFontFinder(e.dataTransfer.files[0]); };
}
