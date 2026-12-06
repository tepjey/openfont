import { api, postJSON, showToast } from "./api.js";
import { $, AI_CFG_KEY, SIDEBAR_KEY, THEME_KEY, state } from "./state.js";

export function loadAiConfig() {
  try {
    return JSON.parse(localStorage.getItem(AI_CFG_KEY) || "null") || {
      provider: "procedural", api_key: "", base_url: "", model: "",
    };
  } catch {
    return { provider: "procedural", api_key: "", base_url: "", model: "" };
  }
}

export function updateProviderLabel() {
  const cfg = loadAiConfig();
  const labels = {
    procedural: ["Offline Style Engine", "Rule-based · No API key"],
    gemini: ["Google Gemini", cfg.model || "gemini-2.5-flash"],
    openai: ["OpenAI-Compatible", cfg.model || "gpt-4o-mini"],
    ollama: ["Ollama Local", cfg.model || "llama3.2"],
  };
  const [name, sub] = labels[cfg.provider] || labels.procedural;
  $("providerLabel").textContent = `${name} (${sub})`;
}

function saveAiConfig(cfg) {
  localStorage.setItem(AI_CFG_KEY, JSON.stringify(cfg));
  updateProviderLabel();
}

function syncModalFields() {
  const p = $("cfgProvider").value;
  $("cfgKeyWrap").hidden = p === "procedural" || p === "ollama";
  $("cfgUrlWrap").hidden = p === "procedural" || p === "gemini";
  $("cfgModelWrap").hidden = p === "procedural";
  if (p === "gemini") {
    $("cfgModel").placeholder = "gemini-2.5-flash";
    $("cfgEnvHint").textContent = state.envStatus.gemini ? "(GEMINI_API_KEY detected in .env)" : "";
  } else if (p === "openai") {
    $("cfgBaseUrl").placeholder = "https://api.openai.com/v1";
    $("cfgModel").placeholder = "gpt-4o-mini";
    $("cfgEnvHint").textContent = state.envStatus.openai ? "(OPENAI_API_KEY detected in .env)" : "";
  } else if (p === "ollama") {
    $("cfgBaseUrl").placeholder = "http://localhost:11434";
    $("cfgModel").placeholder = "llama3.2";
  }
}

export function openAiModal() {
  const cfg = loadAiConfig();
  $("cfgProvider").value = cfg.provider || "procedural";
  $("cfgApiKey").value = cfg.api_key || "";
  $("cfgBaseUrl").value = cfg.base_url || "";
  $("cfgModel").value = cfg.model || "";
  syncModalFields();
  $("aiModal").showModal();
}

export function openNewProjectModal() {
  state.projectModalMode = { kind: "create", slug: null };
  $("projectModalTitle").textContent = "New Font Project";
  $("projectModalSave").textContent = "Create";
  $("projectNameInput").value = "";
  $("projectNameError").hidden = true;
  $("projectModal").showModal();
}

export function openRenameProjectModal(p) {
  state.projectModalMode = { kind: "rename", slug: p.slug };
  $("projectModalTitle").textContent = "Rename Font Project";
  $("projectModalSave").textContent = "Save";
  $("projectNameInput").value = p.name;
  $("projectNameError").hidden = true;
  $("projectModal").showModal();
}

export function initShellControls({ onDashboardRefresh }) {
  const saved = localStorage.getItem(THEME_KEY);
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = saved || (prefersDark ? "dark" : "light");

  $("themeBtn").onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
  };

  const applySidebarState = (collapsed) => {
    $("shellBody").classList.toggle("sidebar-collapsed", collapsed);
    const btn = $("sidebarToggleBtn");
    btn.setAttribute("aria-expanded", String(!collapsed));
    btn.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  };
  applySidebarState(localStorage.getItem(SIDEBAR_KEY) === "1");
  $("sidebarToggleBtn").onclick = () => {
    const next = !$("shellBody").classList.contains("sidebar-collapsed");
    localStorage.setItem(SIDEBAR_KEY, next ? "1" : "0");
    applySidebarState(next);
  };

  $("licenseBtn").onclick = () => $("licenseModal").showModal();
  $("licenseModalClose").onclick = () => $("licenseModal").close();

  $("aiSettingsBtn").onclick = openAiModal;
  $("openAiSettingsBtn").onclick = openAiModal;
  $("railSettingsBtn").onclick = openAiModal;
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
    if (state.projectModalMode.kind === "create") {
      const created = await (await postJSON("/api/projects", { name })).json();
      showToast(`Created "${created.name}".`, "ok");
      location.hash = `#/p/${created.slug}/create`;
    } else {
      await api(`/api/projects/${encodeURIComponent(state.projectModalMode.slug)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      showToast("Project renamed.", "ok");
      onDashboardRefresh();
    }
  };

  const triggerImport = () => $("importZipFile").click();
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
      if (state.currentStep === "home") onDashboardRefresh();
      else location.hash = `#/p/${res.slug}/review`;
    } catch (e) {
      showToast(e.message, "error");
    }
  };
}
