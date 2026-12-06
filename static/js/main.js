import { initConfirmDialog, postJSON } from "./api.js";
import { initExploreHandlers, loadExploreView } from "./explore.js";
import { loadDashboard } from "./home.js";
import { checkBuiltFont, initLabHandlers, loadPresets, loadProjectState, syncBuiltFontUI } from "./lab.js";
import { initShellControls, updateProviderLabel } from "./modals.js";
import { initNotesHandlers, loadPaperChoices, previewNotes } from "./notes.js";
import { $, state } from "./state.js";

const LAB_STEPS = new Set(["create", "review", "build"]);

function parseRoute() {
  const raw = (location.hash || "#/").replace(/^#/, "");
  if (raw === "/explore") return { view: "explore", slug: null };
  const m = raw.match(/^\/p\/([a-z0-9][a-z0-9_-]*)(?:\/(create|review|build|notes))?$/);
  if (m) return { view: m[2] || "create", slug: m[1] };
  return { view: "home", slug: null };
}

function updateNavLinks() {
  document.querySelectorAll(".step-pill").forEach((a) => {
    const step = a.dataset.step;
    a.href = `#/p/${state.currentSlug}/${step}`;
    a.classList.toggle("active", step === state.currentStep);
  });
  document.querySelectorAll(".rail-btn[data-rail]").forEach((a) => {
    const r = a.dataset.rail;
    if (r === "lab") {
      a.href = `#/p/${state.currentSlug}/create`;
      a.classList.toggle("active", LAB_STEPS.has(state.currentStep));
    } else if (r === "notes") {
      a.href = `#/p/${state.currentSlug}/notes`;
      a.classList.toggle("active", state.currentStep === "notes");
    } else {
      a.classList.toggle("active", r === state.currentStep);
    }
  });
  $("toReviewLink").href = `#/p/${state.currentSlug}/review`;
  $("toBuildLink").href = `#/p/${state.currentSlug}/build`;
  $("toNotesLink").href = `#/p/${state.currentSlug}/notes`;
  $("qaAiBtn").href = `#/p/${state.currentSlug}/create`;
}

async function renderRoute() {
  const { view, slug } = parseRoute();
  state.currentStep = view;
  ["viewHome", "viewExplore", "viewCreate", "viewReview", "viewBuild", "viewNotes"].forEach((id) => { $(id).hidden = true; });
  $("headerSteps").hidden = !LAB_STEPS.has(view);

  if (view === "home") {
    $("viewHome").hidden = false;
    await loadDashboard();
    updateNavLinks();
    return;
  }

  if (view === "explore") {
    $("viewExplore").hidden = false;
    updateNavLinks();
    await loadExploreView();
    return;
  }

  state.currentSlug = slug;
  updateNavLinks();
  try {
    await postJSON(`/api/projects/${encodeURIComponent(state.currentSlug)}/select`, {});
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
    await loadPaperChoices();
    const hasFont = await checkBuiltFont();
    $("notesNeedBuild").hidden = hasFont;
    $("notesContent").hidden = !hasFont;
    if (hasFont) previewNotes();
  }
}

/* Boot */
initConfirmDialog();
initShellControls({ onDashboardRefresh: loadDashboard });
initExploreHandlers();
initLabHandlers();
initNotesHandlers();
updateProviderLabel();
loadPresets();
window.addEventListener("hashchange", renderRoute);
renderRoute();
