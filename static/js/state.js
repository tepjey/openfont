export const $ = (id) => document.getElementById(id);

export const AI_CFG_KEY = "openfont_ai_config";
export const THEME_KEY = "openfont_theme";
export const SIDEBAR_KEY = "openfont_sidebar_collapsed";

export const state = {
  currentSlug: "default",
  currentStep: "home",
  projectsList: [],
  presetsList: [],
  exploreData: null,
  exploreCategory: "all",
  loadedExploreFonts: new Set(),
  disabled: new Set(),
  allGlyphs: [],
  uploadedPages: new Set(),
  activeFilter: "all",
  allChars: [],
  lockedStyle: null,
  envStatus: { gemini: false, openai: false, ollama: false },
  activeAbort: null,
  regenCounter: 1,
  inspectorChar: null,
  projectModalMode: { kind: "create", slug: null },
  seed: 7,
};
