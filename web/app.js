"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

let JOB = null;
let PICKED = [];
let DOCS = [];
let NAMES_ACCUM = "";
const STAGES = ["intake", "ocr", "detect", "preview", "burn"];

const CAT_HE = {
  NAME: "שמות", ISRAELI_ID: 'ת"ז', ID: "מזהה", ADDRESS: "כתובת",
  PHONE: "טלפון", FAX: "פקס", EMAIL: 'דוא"ל', ACCOUNT: "חשבון",
  CASE_NUMBER: "מספר תיק", CREDIT_CARD: "אשראי", IBAN: "IBAN",
  CAR_PLATE: "רכב", DATE: "תאריך", WEBSITE: "אתר", OTHER: "אחר",
  MANUAL: "ידני (סומן על ידך)",
};
const catHe = (c) => CAT_HE[c] || c;

// ---------- utils ----------
async function api(path, body) {
  const r = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  return r.json();
}
function toast(msg, kind) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast " + (kind || "");
  setTimeout(() => t.classList.add("hidden"), 3200);
  t.classList.remove("hidden");
}
function show(view) {
  $$(".view").forEach((v) => v.classList.remove("active"));
  $("#" + view).classList.add("active");
}
let BUSY = false;   // האם רץ כרגע עיבוד (משמש את כפתור הסגירה)
function listen(jobId, on) {
  BUSY = true;
  const es = new EventSource(`/api/events/${jobId}`);
  es.onmessage = (e) => {
    const m = JSON.parse(e.data);
    (on[m.type] || (() => {}))(m);
    if (m.type === "end") { BUSY = false; es.close(); (on.end || (() => {}))(m); }
  };
  es.onerror = () => {};
  return es;
}

// ---------- preflight / badge ----------
async function checkGemma() {
  const b = $("#gemma-badge"), t = $("#gemma-text");
  b.className = "badge badge-unknown"; t.textContent = "בודק חיבור…";
  const res = await api("/api/preflight", {});
  if (res.ok) {
    b.className = "badge badge-ok";
    t.textContent = "Gemma מחובר";
  } else {
    b.className = "badge badge-bad";
    const err = (res.info && res.info.error) || "";
    t.textContent = err.includes("401") ? "טוקן שגוי" : "Gemma לא זמין";
  }
}

// ---------- intake ----------
function renderPicked() {
  const el = $("#picked");
  if (!PICKED.length) { el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  el.innerHTML = PICKED.map((p) => {
    const name = p.split(/[\\/]/).pop();
    return `<div class="pf">📄 <b>${name}</b></div>`;
  }).join("");
  $("#btn-run").disabled = false;
}
async function pick(kind) {
  if (!window.pywebview || !window.pywebview.api) {
    toast("דיאלוג הקבצים זמין רק בחלון האפליקציה", "err"); return;
  }
  const res = kind === "folder"
    ? await window.pywebview.api.pick_folder()
    : await window.pywebview.api.pick_files();
  if (res && res.length) { PICKED = res; renderPicked(); detectClient(res); }
}

// ---------- run ----------
function resetStepper() {
  $$("#stepper .step").forEach((s) => s.classList.remove("active", "done"));
}
function markStage(stage) {
  const order = STAGES.indexOf(stage);
  $$("#stepper .step").forEach((s) => {
    const i = STAGES.indexOf(s.dataset.stage);
    s.classList.toggle("done", i < order && order >= 0);
    s.classList.toggle("active", s.dataset.stage === stage);
  });
}
function logLine(msg) {
  const el = $("#log");
  const div = document.createElement("div");
  if (msg.startsWith("==") || msg.startsWith("__stage__")) div.className = "l-stage";
  if (/שגיאה|error|נכשל|401/i.test(msg)) div.className = "l-err";
  div.textContent = msg;
  el.appendChild(div);
  el.scrollTop = el.scrollHeight;
}
function progressHandlers(onPreview) {
  return {
    stage: (m) => markStage(m.stage),
    log: (m) => logLine(m.msg),
    error: (m) => { logLine("שגיאה: " + m.msg); toast("שגיאה: " + m.msg, "err"); },
    preview_ready: (m) => { DOCS = m.docs; onPreview(); },
    done: (m) => onDone(m),
  };
}
async function runJob() {
  if (!PICKED.length) return;
  NAMES_ACCUM = $("#names").value.trim();
  $("#log").innerHTML = ""; resetStepper(); show("view-progress");
  const res = await api("/api/job", {
    paths: PICKED, names: NAMES_ACCUM, allowlist: $("#allowlist").value.trim(),
    client_id: CLIENT_ID || undefined,
  });
  if (res.error) { toast(res.error, "err"); show("view-intake"); return; }
  JOB = res.job_id;
  listen(JOB, progressHandlers(() => { renderReview(); show("view-review"); }));
}

// ---------- review ----------
function renderReview() {
  const wrap = $("#review-docs");
  wrap.innerHTML = "";
  DOCS.forEach((doc) => {
    const block = document.createElement("div");
    block.className = "doc-block";
    block.dataset.key = doc.key;
    block.innerHTML = `
      <div class="doc-title">📄 ${escapeHtml(doc.filename)}
        <span class="count">${doc.box_count} מלבנים</span></div>
      <div class="hint">💡 הוחמצו מילים? סמן אותן — גרור עם העכבר מלבן על העמוד כדי להוסיף הסתרה.</div>
      ${doc.box_level === "line"
        ? `<div class="cloud-warn">☁️ <b>מסמך זה פוענח בענן (Mistral OCR)</b> — התוכן שלו נשלח לשרת חיצוני.
             דיוק המיקום שם הוא <b>ברמת שורה</b>, ולכן כל שורה שנמצא בה פרט מזהה
             מוסתרת <b>במלואה</b> (כולל הלייבל ושאר הטקסט באותה שורה) — הסתרת-יתר מכוונת,
             כדי שלא יישאר פרט חשוף. עברו על העמודים ובטלו מלבנים מיותרים לפני הצריבה.</div>`
        : ""}
      ${(doc.unmapped && doc.unmapped.length)
        ? `<div class="unmapped-warn">⚠️ <b>זוהו אך לא אותרו על העמוד</b> — סמן ידנית: ${doc.unmapped.map(escapeHtml).join(" · ")}</div>`
        : ""}
      <div class="doc-grid"><div class="pages"></div><div class="boxlist"></div></div>`;
    wrap.appendChild(block);

    const pagesEl = block.querySelector(".pages");
    const pws = [];
    doc.pages.forEach((pg) => {
      const pw = document.createElement("div");
      pw.className = "page-wrap";
      pw.dataset.page = pg.num;
      pw.dataset.w = pg.w;
      pw.dataset.h = pg.h;
      pw.innerHTML = `<img loading="lazy" src="${pg.url}" alt="עמוד ${pg.num}"><div class="draw-layer"></div>`;
      pagesEl.appendChild(pw);
      wireDraw(pw, doc, block);
      pws.push(pw);
    });
    renderBoxList(block, doc);      // קודם הרשימה, כדי ש-layoutPage ימצא את ה-checkboxes
    pws.forEach((pw) => layoutPage(pw, doc));
  });
}

function layoutPage(pw, doc) {
  // מיקום באחוזים ממידות העמוד המקורי — עמיד לגודל תצוגה ולשינוי גודל, ללא race.
  const w = parseFloat(pw.dataset.w), h = parseFloat(pw.dataset.h);
  if (!w || !h) return;
  pw.querySelectorAll(".ov").forEach((e) => e.remove());
  const pnum = parseInt(pw.dataset.page, 10);
  const block = pw.closest(".doc-block");
  doc.boxes.filter((b) => b.page === pnum).forEach((b) => {
    const ov = document.createElement("div");
    ov.className = "ov " + (b.manual ? "man" : "det st-" + (b.status || "review"));
    ov.dataset.id = b.id;
    ov.style.left = (b.left / w * 100) + "%";
    ov.style.top = (b.top / h * 100) + "%";
    ov.style.width = (b.width / w * 100) + "%";
    ov.style.height = (b.height / h * 100) + "%";
    const cb = block.querySelector(`.box-item input[data-id="${CSS.escape(b.id)}"]`);
    if (cb && !cb.checked) ov.classList.add("off");
    const x = document.createElement("div");
    x.className = "ov-x";
    x.textContent = "×";
    x.title = "הסר הסתרה";
    x.addEventListener("mousedown", (e) => e.stopPropagation());
    x.addEventListener("click", (e) => {
      e.stopPropagation();
      const c = block.querySelector(`.box-item input[data-id="${CSS.escape(b.id)}"]`);
      if (c) { c.checked = false; c.dispatchEvent(new Event("change")); }
    });
    ov.appendChild(x);
    pw.appendChild(ov);
  });
}

function setAll(block, checked) {
  block.querySelectorAll(".box-item input[type=checkbox]").forEach((cb) => {
    if (cb.checked !== checked) { cb.checked = checked; cb.dispatchEvent(new Event("change")); }
  });
}

function renderBoxList(block, doc) {
  const el = block.querySelector(".boxlist");
  if (!doc.boxes.length) {
    el.innerHTML = '<div class="empty">לא זוהו פרטים. אם צריך — סמן ידנית על העמוד.</div>';
    return;
  }
  const SECTIONS = [
    ["certain", "ודאי", "מכרטיס הלקוח או ממה שהזנת. יושחר."],
    ["review", "לבדיקה", "המערכת מצאה, אבל זה לא בכרטיס. יושחר אם לא תבטל."],
    ["suggested", "הצעות", "כנראה לא של הלקוח (גוף ציבורי, מילה רגילה, או מה שביטלת בעבר). לא יושחר אלא אם תסמן."],
  ];
  const statusOf = (b) => (b.manual ? "certain" : (b.status || "review"));
  let html = `<div class="boxlist-head">
      <button class="mini" data-act="all">סמן הכל</button>
      <button class="mini" data-act="none">נקה הכל</button></div>`;
  for (const [st, title, hint] of SECTIONS) {
    const list = doc.boxes.filter((b) => statusOf(b) === st);
    if (!list.length) continue;
    html += `<div class="st-section st-${st}"><div class="st-h"><span class="st-dot"></span>${title}
      <span class="st-n">${list.length}</span></div><div class="st-hint">${hint}</div>`;
    const groups = {};
    list.forEach((b) => { (groups[b.category] = groups[b.category] || []).push(b); });
    for (const cat of Object.keys(groups)) {
      html += `<div class="cat-group"><div class="cat-h">${catHe(cat)}</div>`;
      html += groups[cat].map((b) =>
        `<label class="box-item"><input type="checkbox" ${st === "suggested" ? "" : "checked"} data-id="${b.id}">
          <span class="val">${escapeHtml(b.value) || "—"}</span>
          <span class="pg">עמ' ${b.page}</span></label>`).join("");
      html += `</div>`;
    }
    html += `</div>`;
  }
  el.innerHTML = html;
  el.querySelector('[data-act="all"]').onclick = () => setAll(block, true);
  el.querySelector('[data-act="none"]').onclick = () => setAll(block, false);
  el.querySelectorAll("input[type=checkbox]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const ov = block.querySelector(`.ov[data-id="${CSS.escape(cb.dataset.id)}"]`);
      if (ov) ov.classList.toggle("off", !cb.checked);
    });
  });
}

function wireDraw(pw, doc, block) {
  const layer = pw.querySelector(".draw-layer");
  layer.addEventListener("mousedown", (e) => {
    e.preventDefault();
    const r0 = layer.getBoundingClientRect();
    const sx = e.clientX - r0.left, sy = e.clientY - r0.top;
    const rect = document.createElement("div");
    rect.className = "sel-rect";
    layer.appendChild(rect);
    function move(ev) {
      const r = layer.getBoundingClientRect();
      let x = Math.max(0, Math.min(ev.clientX - r.left, r.width));
      let y = Math.max(0, Math.min(ev.clientY - r.top, r.height));
      rect.style.left = Math.min(sx, x) + "px";
      rect.style.top = Math.min(sy, y) + "px";
      rect.style.width = Math.abs(x - sx) + "px";
      rect.style.height = Math.abs(y - sy) + "px";
    }
    async function up() {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      const img = pw.querySelector("img");
      const scale = img.naturalWidth / img.clientWidth;
      const dl = parseFloat(rect.style.left) || 0, dt = parseFloat(rect.style.top) || 0;
      const dw = parseFloat(rect.style.width) || 0, dh = parseFloat(rect.style.height) || 0;
      rect.remove();
      if (dw < 4 || dh < 4) return;
      const res = await api("/api/add_box", {
        job_id: JOB, key: doc.key, page: parseInt(pw.dataset.page, 10),
        left: Math.round(dl * scale), top: Math.round(dt * scale),
        width: Math.round(dw * scale), height: Math.round(dh * scale),
      });
      if (res.error) { toast(res.error, "err"); return; }
      doc.boxes.push(Object.assign({ manual: true }, res));
      doc.box_count++;
      block.querySelector(".count").textContent = doc.box_count + " מלבנים";
      renderBoxList(block, doc);
      layoutPage(pw, doc);
      toast("נוסף מלבן ידני", "ok");
    }
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  });
}

let _resizeWired = false;
function wireResize() {
  if (_resizeWired) return;
  _resizeWired = true;
  let t;
  window.addEventListener("resize", () => {
    clearTimeout(t);
    t = setTimeout(() => {
      document.querySelectorAll(".doc-block").forEach((block) => {
        const doc = DOCS.find((d) => d.key === block.dataset.key);
        if (doc) block.querySelectorAll(".page-wrap").forEach((pw) => layoutPage(pw, doc));
      });
    }, 150);
  });
}
function escapeHtml(s) {
  return (s || "").replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
async function refine() {
  const term = $("#add-term").value.trim();
  if (term) NAMES_ACCUM = (NAMES_ACCUM ? NAMES_ACCUM + "\n" : "") + term;
  $("#add-term").value = "";
  $("#log").innerHTML = ""; resetStepper(); show("view-progress");
  await api("/api/refine", {
    job_id: JOB, names: NAMES_ACCUM, allowlist: $("#allowlist").value.trim(), added_term: term,
  });
  listen(JOB, progressHandlers(() => { renderReview(); show("view-review"); }));
}
async function burn() {
  const excluded = $$("#review-docs input[type=checkbox]")
    .filter((c) => !c.checked).map((c) => c.dataset.id);
  $("#log").innerHTML = ""; resetStepper(); show("view-progress");
  await api("/api/burn", { job_id: JOB, excluded });
  listen(JOB, progressHandlers(() => {}));
}

// ---------- done ----------
let RESULT_PDF = null;
function onDone(m) {
  markStage("burn");
  $$("#stepper .step").forEach((s) => s.classList.add("done"));
  RESULT_PDF = m.result;
  const el = $("#done-files");
  el.innerHTML = (m.results || []).map((f) => `<div class="df">📄 ${f}</div>`).join("")
    || '<div class="df">לא נוצר קובץ</div>';
  // באנר אימות אחרי צריבה
  const vb = $("#verify-banner");
  const v = m.verify || { total_residuals: 0 };
  if (v.total_residuals > 0) {
    const items = [];
    (v.documents || []).forEach((d) =>
      (d.residuals || []).forEach((r) => items.push(`עמ' ${r.page}: ${escapeHtml(r.value)}`)));
    vb.className = "verify-banner warn";
    vb.innerHTML = `⚠️ <b>אימות: נמצאו ${v.total_residuals} שאריות אפשריות שעדיין קריאות:</b><br>` +
      items.slice(0, 12).join("<br>") +
      (items.length > 12 ? `<br>…ועוד ${items.length - 12}` : "") +
      `<br><span class="vb-tip">מומלץ לפתוח מחדש, לסמן ידנית בגרירה, ולצרוב שוב.</span>`;
  } else {
    vb.className = "verify-banner ok";
    vb.textContent = "✓ אומת: כל הערכים שזוהו הוסתרו בהצלחה (0 שאריות קריאות).";
  }
  $("#btn-open-pdf").disabled = !RESULT_PDF;
  show("view-done");
}

// ---------- settings ----------
async function loadConfig() {
  // חייב להיות GET: POST עם גוף ריק היה דורס את ההגדרות השמורות בברירות המחדל.
  const c = await (await fetch("/api/config")).json();
  $("#cfg-url").value = c.gemma_base_url || "";
  $("#cfg-model").value = c.gemma_model || "";
  $("#cfg-token").value = c.token || "";
  $("#cfg-mode").value = c.detect_mode || "local";
  $("#cfg-rurl").value = c.remote_base_url || "";
  $("#cfg-rmodel").value = c.remote_model || "";
  toggleRemote();
  loadRemoteStatus();
  $("#cfg-lang").value = c.lang || "";
  $("#cfg-cloud").checked = !!c.ocr_cloud_fallback;
  $("#cfg-updcheck").checked = c.update_check_on_start !== false;
  loadOcrStatus();
  checkUpdate(false);
}
function toggleRemote() {
  $("#remote-section").classList.toggle("hidden", $("#cfg-mode").value !== "remote");
}
async function loadRemoteStatus() {
  try {
    const s = await (await fetch("/api/remote_status")).json();
    $("#cfg-rkey").value = s.key_masked || "";
    $("#cfg-rkey").placeholder = s.configured ? "מוגדר — הקלד ערך חדש כדי להחליף" : "לא הוגדר";
  } catch (e) { /* ללא מפתח מוצג */ }
}
async function saveRemoteKey() {
  await fetch("/api/remote_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ remote_api_key: $("#cfg-rkey").value.trim() }),
  });
}
async function loadOcrStatus() {
  const el = $("#ocr-local-status");
  try {
    const s = await (await fetch("/api/ocr_status")).json();
    if (s.local && s.local.available) {
      el.className = "ocr-status ok";
      el.textContent = "✓ " + (s.local.detail || "זמין");
    } else {
      el.className = "ocr-status bad";
      el.textContent = "✗ לא זמין — " + ((s.local && s.local.detail) || "") +
        ". התקן Tesseract, או הפעל גיבוי ענן למטה.";
    }
    // המפתח מוצג ממוסך בלבד; שליחה חוזרת של המסכה = ללא שינוי
    $("#cfg-mistral").value = (s.cloud && s.cloud.key_masked) || "";
    $("#cfg-mistral").placeholder = (s.cloud && s.cloud.configured)
      ? "מוגדר — הקלד ערך חדש כדי להחליף" : "לא הוגדר";
  } catch (e) {
    el.className = "ocr-status"; el.textContent = "לא ניתן לבדוק";
  }
}
async function saveConfig() {
  await fetch("/api/config", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      gemma_base_url: $("#cfg-url").value.trim(),
      gemma_model: $("#cfg-model").value.trim(),
      token: $("#cfg-token").value,
      detect_mode: $("#cfg-mode").value,
      remote_base_url: $("#cfg-rurl").value.trim(),
      remote_model: $("#cfg-rmodel").value.trim(),
      lang: $("#cfg-lang").value.trim() || "heb+eng",
      ocr_cloud_fallback: $("#cfg-cloud").checked,
      update_check_on_start: $("#cfg-updcheck").checked,
    }),
  });
  await saveRemoteKey();
  await fetch("/api/ocr_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mistral_api_key: $("#cfg-mistral").value.trim() }),
  });
  await fetch("/api/update/token", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ github_token: $("#cfg-github").value.trim() }),
  });
  $("#settings-modal").classList.add("hidden");
  toast("ההגדרות נשמרו", "ok");
  checkGemma();
}
async function testOcrCloud() {
  const st = $("#settings-status");
  st.textContent = "בודק Mistral…"; st.style.color = "var(--muted)";
  // שומרים קודם את המפתח כדי שהבדיקה תרוץ מולו
  await fetch("/api/ocr_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mistral_api_key: $("#cfg-mistral").value.trim() }),
  });
  const res = await api("/api/ocr_check", {});
  if (res.ok) {
    st.textContent = "✓ Mistral OCR זמין (" + ((res.info && res.info.model) || "") + ")";
    st.style.color = "var(--ok)";
  } else {
    st.textContent = "✗ " + ((res.info && res.info.error) || "לא זמין");
    st.style.color = "var(--danger)";
  }
  loadOcrStatus();
}
async function testConn() {
  const st = $("#settings-status");
  st.textContent = "בודק…"; st.style.color = "var(--muted)";
  await saveRemoteKey();
  const res = await api("/api/preflight", {
    gemma_base_url: $("#cfg-url").value.trim(),
    gemma_model: $("#cfg-model").value.trim(),
    token: $("#cfg-token").value,
    detect_mode: $("#cfg-mode").value,
    remote_base_url: $("#cfg-rurl").value.trim(),
    remote_model: $("#cfg-rmodel").value.trim(),
  });
  if (res.ok) {
    const models = (res.info && res.info.models || []).join(", ");
    st.textContent = "✓ מחובר. מודלים: " + models; st.style.color = "var(--ok)";
  } else {
    const e = (res.info && res.info.error) || "לא זמין";
    st.textContent = "✗ " + e; st.style.color = "var(--danger)";
  }
}

// ---------- עדכוני גרסה ----------
let UPDATE_INFO = null;
async function checkUpdate(verbose) {
  const el = $("#upd-status");
  if (el) { el.className = "ocr-status"; el.textContent = "בודק…"; }
  let u;
  try {
    u = await (await fetch("/api/update/check")).json();
  } catch (e) {
    if (el) { el.className = "ocr-status bad"; el.textContent = "בדיקת העדכון נכשלה"; }
    return null;
  }
  UPDATE_INFO = u;
  const kind = { git: "מקור (git)", exe: "גרסה ארוזה", source: "מקור" }[u.kind] || u.kind;
  if (el) {
    if (u.error) {
      el.className = "ocr-status bad";
      el.textContent = `גרסה ${u.current} · ${u.error}`;
    } else if (u.available) {
      el.className = "ocr-status ok";
      el.textContent = `יש ריליס חדש: ${u.latest} (מותקן: ${u.current}, ${kind})`;
    } else {
      el.className = "ocr-status";
      el.textContent = `הגרסה ${u.current} עדכנית (${kind})`;
    }
  }
  const btn = $("#btn-upd-apply");
  if (btn) btn.disabled = !u.available;
  if (u.token_masked !== undefined && $("#cfg-github") && !$("#cfg-github").value) {
    $("#cfg-github").value = u.token_masked || "";
  }
  if (u.available) showUpdateBanner(u);
  else if (verbose && !u.error) toast("אין עדכון — הגרסה שלך עדכנית", "ok");
  return u;
}
function showUpdateBanner(u) {
  let b = $("#update-banner");
  if (!b) {
    b = document.createElement("div");
    b.id = "update-banner";
    b.className = "update-banner";
    document.body.appendChild(b);
  }
  b.innerHTML = `⬆️ <b>גרסה חדשה זמינה: ${escapeHtml(u.latest)}</b>
    <span class="ub-cur">(מותקן: ${escapeHtml(u.current)})</span>
    <button id="ub-go" class="btn btn-gold btn-sm">עדכן</button>
    <button id="ub-x" class="icon-btn">✕</button>`;
  $("#ub-go").onclick = applyUpdate;
  $("#ub-x").onclick = () => b.remove();
}
async function applyUpdate() {
  if (jobInProgress()) { toast("יש עיבוד פעיל — סיים אותו לפני עדכון", "err"); return; }
  const st = $("#upd-status");
  if (st) { st.className = "ocr-status"; st.textContent = "מעדכן…"; }
  toast("מבצע עדכון…");
  let r;
  try {
    r = await api("/api/update/apply", {});
  } catch (e) { toast("העדכון נכשל", "err"); return; }
  if (r.ok) {
    toast(r.msg, "ok");
    if (st) { st.className = "ocr-status ok"; st.textContent = r.msg; }
    const b = $("#update-banner"); if (b) b.remove();
  } else {
    toast("העדכון נכשל", "err");
    if (st) { st.className = "ocr-status bad"; st.textContent = r.msg || "העדכון נכשל"; }
  }
}

// ---------- סגירת התוכנה ----------
let QUIT_ARMED = false;
function jobInProgress() {
  return BUSY;
}
async function quitApp() {
  // בזמן עיבוד — דורש לחיצה שנייה, כדי לא לאבד עבודה בטעות
  if (jobInProgress() && !QUIT_ARMED) {
    QUIT_ARMED = true;
    toast("יש עיבוד פעיל — לחץ שוב על ✕ כדי לסגור בכל זאת", "err");
    setTimeout(() => { QUIT_ARMED = false; }, 5000);
    return;
  }
  if (window.pywebview && window.pywebview.api && window.pywebview.api.close_app) {
    try { await window.pywebview.api.close_app(); return; } catch (e) { /* נופלים לסגירה רגילה */ }
  }
  window.close();
}


// ---------- כרטיסי לקוח ----------
let CLIENT_ID = "";
let EDITING_CLIENT = null;
let EDITING_FOLDER = "";
const CC_LIST = ["aliases", "addresses", "phones", "emails", "accounts", "employers", "other_ids", "places", "case_numbers"];
const CC_TEXT = ["full_name", "id_number", "birth_date"];

async function apiGet(path) { return (await fetch(path)).json(); }
async function apiDelete(path) { return (await fetch(path, { method: "DELETE" })).json(); }

async function loadClients(selectId) {
  const res = await apiGet("/api/clients");
  const sel = $("#client-select");
  sel.innerHTML = '<option value="">ללא לקוח (הזנה חד-פעמית)</option>';
  (res.clients || []).forEach((c) => {
    const o = document.createElement("option");
    o.value = c.id;
    o.textContent = c.full_name + (c.case_numbers.length ? ` · ${c.case_numbers[0]}` : "") +
      (c.documents ? ` · ${c.documents} מסמכים` : "");
    sel.appendChild(o);
  });
  sel.value = selectId || "";
  onClientChange();
}
async function onClientChange() {
  CLIENT_ID = $("#client-select").value;
  $("#btn-client-edit").classList.toggle("hidden", !CLIENT_ID);
  const sum = $("#client-summary");
  if (!CLIENT_ID) { sum.textContent = ""; return; }
  const rec = await apiGet(`/api/clients/${CLIENT_ID}`);
  const t = rec.terms || { certain: [], ambiguous: [] };
  sum.textContent = `${t.certain.length + t.ambiguous.length} פרטים מהכרטיס יושחרו בכל המסמכים של הלקוח.`;
}
function openClientModal(rec) {
  EDITING_CLIENT = rec ? (rec.id || null) : null;
  const card = rec ? rec.card : {};
  EDITING_FOLDER = card.folder || "";
  CC_TEXT.forEach((k) => { $("#cc-" + k).value = card[k] || ""; });
  CC_LIST.forEach((k) => { $("#cc-" + k).value = (card[k] || []).join("\n"); });
  $("#cc-family").value = (card.family || []).map((m) =>
    [m.name, m.relation || "", m.id_number || "", ...(m.phones || [])]
      .filter((x, i) => x || i === 1).join(", ").replace(/, $/, "")).join("\n");
  $("#client-modal-title").textContent = EDITING_CLIENT ? "עריכת כרטיס לקוח"
    : (rec && rec.source ? "לקוח חדש, מולא מכרטיס התיק. בדוק ואשר" : "לקוח חדש");
  $("#btn-client-delete").classList.toggle("hidden", !EDITING_CLIENT);
  const docs = (rec && rec.documents) || [];
  $("#client-docs").textContent = docs.length ? `${docs.length} מסמכים משויכים ללקוח.` : "";
  $("#client-modal").classList.remove("hidden");
  $("#cc-full_name").focus();
}
function readClientForm() {
  const card = {};
  CC_TEXT.forEach((k) => { card[k] = $("#cc-" + k).value.trim(); });
  CC_LIST.forEach((k) => { card[k] = $("#cc-" + k).value.split("\n").map((x) => x.trim()).filter(Boolean); });
  card.folder = EDITING_FOLDER;
  // "שם, קרבה, ת"ז/טלפון..." — חלק עם ספרות הוא ת"ז (9 ספרות) או טלפון
  card.family = $("#cc-family").value.split("\n").map((x) => x.trim()).filter(Boolean).map((line) => {
    const parts = line.split(",").map((x) => x.trim());
    const m = { name: parts[0], relation: "", id_number: "", phones: [] };
    parts.slice(1).forEach((p) => {
      const d = p.replace(/\D/g, "");
      if (d.length >= 7) {
        if (d.length === 9 && !/^0[5-9]/.test(d) && !/[-+]/.test(p)) m.id_number = p; else m.phones.push(p);
      } else if (p && !m.relation) m.relation = p;
    });
    return m;
  });
  return card;
}
async function saveClient() {
  const card = readClientForm();
  if (!card.full_name) { toast("חסר שם הלקוח", "err"); return; }
  const res = await api("/api/clients", { id: EDITING_CLIENT, card });
  if (res.error) { toast(res.error, "err"); return; }
  $("#client-modal").classList.add("hidden");
  toast("הכרטיס נשמר", "ok");
  loadClients(res.id);
}
async function deleteClient() {
  if (!EDITING_CLIENT) return;
  if ($("#btn-client-delete").dataset.armed !== "1") {
    $("#btn-client-delete").dataset.armed = "1";
    $("#btn-client-delete").textContent = "לחץ שוב למחיקה סופית";
    return;
  }
  await apiDelete(`/api/clients/${EDITING_CLIENT}`);
  $("#btn-client-delete").dataset.armed = "";
  $("#btn-client-delete").textContent = "מחק לקוח";
  $("#client-modal").classList.add("hidden");
  toast("הלקוח נמחק");
  loadClients("");
}
async function detectClient(paths) {
  const res = await api("/api/clients/detect", { paths });
  if (!res.found) return;
  if (res.client_id) {
    await loadClients(res.client_id);
    toast("זוהה לקוח קיים מתיקיית הלקוח", "ok");
  } else {
    openClientModal({ card: res.card, source: res.source });
    toast("נמצא כרטיס התיק. בדוק את הפרטים ושמור", "ok");
  }
}
function wireClients() {
  $("#client-select").onchange = onClientChange;
  $("#btn-client-new").onclick = () => openClientModal(null);
  $("#btn-client-edit").onclick = async () => openClientModal(await apiGet(`/api/clients/${CLIENT_ID}`));
  $("#btn-close-client").onclick = $("#btn-client-cancel").onclick = () => $("#client-modal").classList.add("hidden");
  $("#btn-client-save").onclick = saveClient;
  $("#btn-client-delete").onclick = deleteClient;
  loadClients("");
}

// ---------- wire ----------
function init() {
  $("#btn-pick-files").onclick = () => pick("files");
  $("#btn-pick-folder").onclick = () => pick("folder");
  $("#btn-run").onclick = runJob;
  $("#btn-refine").onclick = refine;
  $("#add-term").addEventListener("keydown", (e) => { if (e.key === "Enter") refine(); });
  $("#btn-burn").onclick = burn;
  $("#btn-cancel").onclick = () => show("view-intake");
  $("#btn-new").onclick = () => { PICKED = []; DOCS = []; renderPicked(); $("#btn-run").disabled = true; show("view-intake"); };
  $("#btn-open-pdf").onclick = () => RESULT_PDF && api("/api/open", { path: RESULT_PDF });
  $("#btn-open-folder").onclick = () => RESULT_PDF && api("/api/open", { path: RESULT_PDF, reveal: true });
  $("#gemma-badge").onclick = checkGemma;
  $("#cfg-mode").onchange = toggleRemote;
  $("#btn-settings").onclick = () => { loadConfig(); $("#settings-status").textContent = ""; $("#settings-modal").classList.remove("hidden"); };
  $("#btn-close-settings").onclick = () => $("#settings-modal").classList.add("hidden");
  $("#btn-save-settings").onclick = saveConfig;
  $("#btn-test-ocr").onclick = testOcrCloud;
  $("#btn-quit").onclick = quitApp;
  $("#btn-upd-check").onclick = () => checkUpdate(true);
  $("#btn-upd-apply").onclick = applyUpdate;
  // בדיקת עדכון ברקע בעת הפעלה (אם מופעל בהגדרות)
  fetch("/api/config").then((r) => r.json()).then((c) => {
    if (c.update_check_on_start !== false) setTimeout(() => checkUpdate(false), 1500);
  }).catch(() => {});
  $("#btn-test").onclick = testConn;
  wireResize();
  wireClients();
  checkGemma();
}
window.addEventListener("DOMContentLoaded", init);
