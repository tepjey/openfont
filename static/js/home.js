import { api, askConfirm, showToast } from "./api.js";
import { buildExploreCard, ensureExploreData } from "./explore.js";
import { loadPreviewFontFace } from "./lab.js";
import { openRenameProjectModal } from "./modals.js";
import { $, state } from "./state.js";

function renderHomeExplore() {
  const wrap = $("homeExploreGrid");
  if (!wrap || !state.exploreData) return;
  wrap.replaceChildren();
  (state.exploreData.fonts || []).slice(0, 6).forEach((f) => {
    wrap.append(buildExploreCard(f, { compact: true, sampleText: "Aa Bb Cc 123" }));
  });
}

export async function loadDashboard() {
  const [data] = await Promise.all([
    (await api("/api/projects")).json(),
    ensureExploreData().catch(() => null),
  ]);
  state.projectsList = data.projects || [];
  state.currentSlug = data.active || (state.projectsList[0] && state.projectsList[0].slug) || "default";

  const activeProj = state.projectsList.find((p) => p.slug === state.currentSlug) || state.projectsList[0];

  if (activeProj) {
    $("heroGlyphCount").textContent = `${activeProj.chars} / 83`;
    $("heroFontSub").textContent = `${activeProj.name} · ${activeProj.has_font ? "TTF + WOFF2 built" : "Ready to create"}`;
    $("heroOpenBtn").href = `#/p/${encodeURIComponent(activeProj.slug)}/${activeProj.chars ? "review" : "create"}`;
    $("specimenName").textContent = activeProj.name;
    $("specimenBadge").textContent = activeProj.has_woff2 ? "TTF · WOFF2" : (activeProj.has_font ? "TTF" : "DRAFT");
    $("specimenCard").href = `#/p/${encodeURIComponent(activeProj.slug)}/build`;
    if (activeProj.has_font) {
      loadPreviewFontFace(activeProj.slug);
    }
  }

  const grid = $("projectsGrid");
  grid.replaceChildren();
  for (const p of state.projectsList) {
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
    row.querySelector('[data-act="rename"]').onclick = () => openRenameProjectModal(p);
    row.querySelector('[data-act="del"]').onclick = () => {
      askConfirm("Delete Project", `Delete "${p.name}" and all its glyphs permanently?`, "Delete", async () => {
        await api(`/api/projects/${encodeURIComponent(p.slug)}`, { method: "DELETE" });
        showToast(`Deleted "${p.name}".`, "ok");
        loadDashboard();
      });
    };
    grid.append(row);
  }

  renderHomeExplore();
}
