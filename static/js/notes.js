import { api, postJSON, projUrl, showToast } from "./api.js";
import { $, state } from "./state.js";

const noteBody = (format) => ({
  text: $("text").value, size: Number($("size").value), color: $("color").value,
  paper: $("paper").value, lined: $("lined").checked, format, seed: state.seed,
  sheet: $("sheet").value, lift: Number($("lift").value), mistakes: Number($("mistakes").value) / 100,
});

let notesTimer;
export function previewNotes() {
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

export function syncPaperControls() {
  const p = $("paper").value;
  const notebook = p === "Notebook";
  const custom = p === "Custom";
  $("sheetLabel").hidden = !notebook;
  $("linedLabel").hidden = notebook || custom;
  $("liftOut").textContent = `${$("lift").value} px`;
  const m = Number($("mistakes").value);
  $("mistakesOut").textContent = m ? `${m.toFixed(1)}% of words` : "Off";
}

export async function loadPaperChoices(selectPaper = null) {
  try {
    const data = await (await api(projUrl("/api/notes/papers"))).json();
    const sel = $("paper");
    const prev = selectPaper || sel.value || "A4";
    sel.replaceChildren();
    (data.papers || ["A4", "Letter"]).forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = p;
      sel.append(opt);
    });
    if (data.has_custom) {
      const opt = document.createElement("option");
      opt.value = "Custom";
      opt.textContent = "Custom Paper";
      sel.append(opt);
    }
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
    syncPaperControls();
  } catch {}
}

async function downloadNotes(format) {
  try {
    const blob = await (await postJSON(projUrl("/notes"), noteBody(format))).blob();
    const ext = blob.type === "application/zip" ? "zip" : format;
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `notes.${ext}` });
    a.click();
  } catch (e) { showToast(e.message, "error"); }
}

export function initNotesHandlers() {
  ["text", "size", "color", "paper", "lined", "sheet", "lift", "mistakes"].forEach((id) => {
    $(id).addEventListener("input", previewNotes);
  });
  document.querySelectorAll(".swatch").forEach((sw) => {
    sw.onclick = () => { $("color").value = sw.dataset.color; previewNotes(); };
  });
  ["paper", "lift", "mistakes"].forEach((id) => $(id).addEventListener("input", syncPaperControls));

  $("uploadPaperBtn").onclick = () => $("customPaperFile").click();
  $("customPaperFile").onchange = async () => {
    const f = $("customPaperFile").files[0];
    $("customPaperFile").value = "";
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f);
    try {
      const res = await (await api(projUrl("/notes/paper"), { method: "POST", body: fd })).json();
      await loadPaperChoices("Custom");
      showToast(res.rules_detected >= 4 ? `Custom paper uploaded (${res.rules_detected} lines detected).` : "Custom paper uploaded.", "ok");
      previewNotes();
    } catch (e) {
      showToast(e.message, "error");
    }
  };

  $("pngBtn").onclick = () => downloadNotes("png");
  $("pdfBtn").onclick = () => downloadNotes("pdf");
}
