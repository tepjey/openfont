import { $, state } from "./state.js";

let toastTimer;
let confirmCallback = null;

export function showToast(msg, kind = "") {
  const el = $("toast");
  el.textContent = msg;
  el.className = "toast" + (kind ? ` ${kind}` : "");
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 3400);
}

export function projUrl(path, slug = state.currentSlug) {
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}project=${encodeURIComponent(slug)}`;
}

export async function api(url, opts = {}) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = r.status === 413 ? "That file is too large. Resize it and try again." : `Request failed (${r.status}).`;
    try { msg = (await r.json()).error || msg; } catch {}
    throw new Error(msg);
  }
  return r;
}

export const postJSON = (url, body, signal) => api(url, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

export function askConfirm(title, body, okLabel, onOk) {
  $("confirmTitle").textContent = title;
  $("confirmBody").textContent = body;
  $("confirmOk").textContent = okLabel;
  confirmCallback = onOk;
  $("confirmModal").showModal();
}

export function initConfirmDialog() {
  $("confirmCancel").onclick = () => $("confirmModal").close();
  $("confirmOk").onclick = async () => {
    $("confirmModal").close();
    if (confirmCallback) await confirmCallback();
  };
}
