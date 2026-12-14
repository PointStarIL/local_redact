"use strict";

const $ = (s, root) => (root || document).querySelector(s);
const $$ = (s, root) => Array.from((root || document).querySelectorAll(s));

let JOB = null;
let PICKED = [];            // נתיבים שנבחרו (קבצים/תיקיות)
let DOCS = [];              // נתוני תצוגה מהשרת
let CUR = 0;                // אינדקס המסמך המוצג בסקירה
let EXCLUDED = new Set();   // מזהי מלבנים שהמשתמש ביטל
let REVIEWED = new Set();   // מפתחות מסמכים שהמשתמש אישר שבדק
let ZOOM = 1;               // 1 = רוחב מלא של אזור הצפייה
let NAMES_ACCUM = "";
let CONFIG = {};
let RETURN_VIEW = "view-intake";   // לאן חוזרים אם העיבוד נכשל

const CAT_HE = {
  NAME: "שמות", ISRAELI_ID: 'ת"ז', ID: "מזהה", ADDRESS: "כתובות",
  PHONE: "טלפונים", FAX: "פקס", EMAIL: 'דוא"ל', ACCOUNT: "חשבונות",
  CASE_NUMBER: "מספרי תיק", CREDIT_CARD: "אשראי", IBAN: "IBAN",
  CAR_PLATE: "רכב", DATE: "תאריכים", WEBSITE: "אתרים", OTHER: "אחר",
  MANUAL: "סימונים ידניים",
};
const catHe = (c) => CAT_HE[c] || c;
const STAGE_HE = {
  intake: "קולט את הקבצים…", ocr: "מזהה טקסט בעמודים (OCR)…",
  detect: "מאתר פרטים מזהים…", preview: "מכין תצוגה לסקירה…",
  burn: "צורב את ההשחרה…", verify: "מוודא שלא נשארו פרטים קריאים…", done: "הושלם",
};
const STAGES = ["intake", "ocr", "detect", "preview", "burn", "verify"];

// ---------- utils ----------
async function api(path, body) {
  const r = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  return r.json();
}
let _toastT;
function toast(msg, kind) {
  const t = $("#toast");
  const ic = kind === "err" ? "alert-circle" : kind === "ok" ? "circle-check" : "info-circle";
  t.innerHTML = icon(ic) + `<span>${escapeHtml(msg)}</span>` +
    (kind === "err" ? `<button class="icon-btn" aria-label="סגור">${icon("x")}</button>` : "");
  t.className = "toast " + (kind || "");
  t.setAttribute("role", kind === "err" ? "alert" : "status");
  clearTimeout(_toastT);
  const close = $(".icon-btn", t);
  if (close) close.onclick = () => t.classList.add("hidden");
  // שגיאה נשארת יותר זמן; הודעה רגילה לפי אורכה
  const ms = kind === "err" ? 9000 : Math.min(8000, 3000 + msg.length * 40);
  _toastT = setTimeout(() => t.classList.add("hidden"), ms);
}
function escapeHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const baseName = (p) => String(p).split(/[\\/]/).pop();
const dirName = (p) => { const a = String(p).split(/[\\/]/); a.pop(); return a.pop() || ""; };
// אייקון Tabler מתוך ה-sprite שב-index.html (בלי אמוג'י בממשק)
const icon = (name, cls) => `<svg class="i${cls ? " " + cls : ""}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

function show(view) {
  $$(".view").forEach((v) => v.classList.remove("active"));
  $("#" + view).classList.add("active");
  document.body.classList.toggle("wide", view === "view-review");
  if (view === "view-intake") setFlow("intake");
  else if (view === "view-review") setFlow("review");
  else if (view === "view-done") setFlow("done");
}
// ---------- ניווט בין שלבים ----------
const FLOW = ["intake", "process", "review", "burn", "done"];
let FLOW_MAX = 0;          // השלב הרחוק ביותר שהגענו אליו בעבודה הנוכחית
let FLOW_CUR = "intake";
let BURNED = false;        // אחרי צריבה, חזרה לסקירה משחזרת את הסימונים מהשרת (reopenReview)
let REBURN = false;        // הסקירה נפתחה מחדש אחרי צריבה: צריבה חוזרת תחליף את הקובץ המושחר
let PROCESS_LOG = "";      // יומן שלב העיבוד, נשמר כשהצריבה מתחילה
let BURN_LOG = "";         // יומן הצריבה, נשמר בסיום
function setFlow(step) {
  const i = FLOW.indexOf(step);
  FLOW_CUR = step;
  FLOW_MAX = Math.max(FLOW_MAX, i);
  $$("#flow li").forEach((li) => {
    const j = FLOW.indexOf(li.dataset.step);
    const done = step === "done" ? true : (j <= FLOW_MAX && j !== i);
    li.classList.toggle("done", done);
    li.classList.toggle("active", j === i && step !== "done");
    const nav = j !== i && canGo(li.dataset.step);
    li.classList.toggle("nav", nav);
    li.title = nav ? "לחץ כדי לחזור לשלב הזה" : "";
    if (j === i && step !== "done") li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    if (nav) { li.setAttribute("role", "button"); li.tabIndex = 0; } else { li.removeAttribute("role"); li.removeAttribute("tabindex"); }
  });
  renderResume();
}
function canGo(step) {
  if (BUSY) return false;
  const j = FLOW.indexOf(step);
  if (j > FLOW_MAX) return false;
  if (step === "intake") return true;
  if (step === "process") return FLOW_MAX >= 2;   // העיבוד הסתיים (הגענו לסקירה)
  if (step === "review") return DOCS.length > 0;
  return BURNED;   // burn / done
}
function goStep(step) {
  if (!canGo(step) || step === FLOW_CUR) return;
  if (step === "intake") show("view-intake");
  else if (step === "review") (BURNED ? reopenReview(JOB) : enterReview());
  else if (step === "done") show("view-done");
  else showProgressReadonly(step);
}
// מסך העיבוד במצב צפייה: מה רץ, מה היה ביומן, וכפתור חזרה
function showProgressReadonly(step) {
  const burnView = step === "burn";
  $("#view-progress").classList.toggle("burning", burnView || BURNED);
  if (burnView) $("#log").innerHTML = BURN_LOG;
  else if (BURNED) $("#log").innerHTML = PROCESS_LOG;
  $("#prog-spinner").classList.add("hidden");
  $("#prog-title").textContent = burnView ? "הצריבה הסתיימה" : "העיבוד הסתיים";
  $("#prog-sub").textContent = "זה תיעוד של מה שרץ. אפשר לחזור לשלב הנוכחי בכפתור למטה או בסרגל השלבים.";
  $$("#stepper li").forEach((s) => {
    const k = STAGES.indexOf(s.dataset.stage);
    const last = burnView ? STAGES.length : STAGES.indexOf("burn");
    s.classList.toggle("done", k < last);
    s.classList.remove("active");
  });
  const back = $("#prog-back");
  back.classList.remove("hidden");
  back.textContent = BURNED ? "חזרה לסיום" : "חזרה לסקירה";
  back.onclick = () => (BURNED ? show("view-done") : enterReview());
  $(".tech-log").open = true;
  $$(".view").forEach((v) => v.classList.remove("active"));
  $("#view-progress").classList.add("active");
  document.body.classList.remove("wide");
  setFlow(step);
}
function renderResume() {
  const el = $("#resume-banner");
  if (!el) return;
  const open = FLOW_CUR === "intake" && DOCS.length > 0 && !BURNED && !BUSY;
  el.classList.toggle("hidden", !open);
}

let BUSY = false;   // האם רץ כרגע עיבוד (משמש את כפתור הסגירה)
function listen(jobId, on) {
  BUSY = true;
  const es = new EventSource(`/api/events/${jobId}`);
  es.onmessage = (e) => {
    const m = JSON.parse(e.data);
    (on[m.type] || (() => {}))(m);
    if (m.type === "end") { BUSY = false; es.close(); (on.end || (() => {}))(m); setFlow(FLOW_CUR); }
  };
  es.onerror = () => {};
  return es;
}

// ---------- מצב חיבור ----------
const isRemote = () => (CONFIG.detect_mode || "local") === "remote";
async function loadCfgQuiet() {
  try { CONFIG = await (await fetch("/api/config")).json(); } catch (e) { CONFIG = {}; }
  renderModeCard();
}
// בשרת RunPod כל בדיקה (פתיחה, שמירת הגדרות, לחיצה על התג) היא /health בלבד:
// היא לא מדליקה את המכונה ולא עולה כסף. אם אין worker ער, מציגים "מכונה כבויה".
// המכונה נדלקת רק כשמתחילים עיבוד. בשרת LM Studio הבדיקה המלאה כרגיל.
async function checkGemma() {
  const b = $("#gemma-badge"), t = $("#gemma-text");
  const where = isRemote() ? "שרת מרוחק" : "מקומי";
  b.className = "badge badge-unknown";
  t.textContent = where + " · בודק…";
  const res = await api("/api/preflight", { light: true });
  const info = res.info || {};
  MODEL_DOWN = !res.ok || !!info.none;
  renderIntakeStatus();
  if (res.ok && info.none) {
    b.className = "badge badge-ok";
    t.textContent = "זיהוי: בסיסי · בלי שרת מודל";
    b.title = info.message || "לא הוגדר שרת מודל. הזיהוי ירוץ בכללים ומכרטיס הלקוח.";
  } else if (res.ok && info.light && !info.awake) {
    b.className = "badge badge-ok";
    t.textContent = "זיהוי: " + where + " · מכונה כבויה";
    b.title = "המכונה תידלק כשתתחיל עיבוד (2-3 דקות בפעם הראשונה). הבדיקה לא מדליקה אותה ולא עולה כסף.";
  } else if (res.ok) {
    b.className = "badge badge-ok";
    t.textContent = "זיהוי: " + where + " · מחובר";
    b.title = "לחץ לבדיקה חוזרת";
  } else {
    b.className = "badge badge-bad";
    const err = info.error || "";
    t.textContent = "זיהוי: " + where + " · " + (err.includes("401") ? "טוקן שגוי" : "לא זמין");
    b.title = err || "לחץ לבדיקה חוזרת";
  }
}
function renderModeCard() {
  const el = $("#mode-card");
  if (!el) return;
  if (isRemote()) {
    el.className = "mode-card remote";
    el.innerHTML = `<div class="mc-h">${icon("cloud-lock")}הזיהוי ירוץ בשרת מרוחק</div>
      <div class="side-sub">הטקסט עובר חיטוי מקומי לפני השליחה. ההשחרה עצמה נעשית במחשב.</div>
      <button class="link-btn" id="mc-change">שנה מצב זיהוי</button>`;
  } else if (!((CONFIG && CONFIG.gemma_base_url) || "").trim()) {
    el.className = "mode-card local";
    el.innerHTML = `<div class="mc-h">${icon("building")}הזיהוי ירוץ במחשב הזה</div>
      <div class="side-sub">בכללים ומכרטיס הלקוח, בלי שרת מודל. שום תוכן לא יוצא מהמחשב.</div>
      <button class="link-btn" id="mc-change">שנה מצב זיהוי</button>`;
  } else {
    el.className = "mode-card local";
    el.innerHTML = `<div class="mc-h">${icon("building")}הזיהוי ירוץ ברשת המשרד</div>
      <div class="side-sub">שום תוכן לא יוצא מהרשת הפנימית.</div>
      <button class="link-btn" id="mc-change">שנה מצב זיהוי</button>`;
  }
  $("#mc-change").onclick = () => openSettings("tab-detect");
}

// ---------- קליטה ----------
function renderPicked() {
  const box = $("#picked");
  const has = PICKED.length > 0;
  box.classList.toggle("hidden", !has);
  document.body.classList.toggle("has-picked", has);
  $("#btn-run").disabled = !has;
  $("#run-hint").textContent = has ? "" : "בחר לפחות קובץ אחד כדי להמשיך";
  renderIntakeStatus();
  if (!has) return;
  $("#picked-count").textContent = PICKED.length === 1 ? "נבחר פריט אחד" : `נבחרו ${PICKED.length} פריטים`;
  $("#picked-list").innerHTML = PICKED.map((p, i) => {
    const isDir = !/\.[a-z0-9]{2,5}$/i.test(p);
    return `<div class="pf">${isDir ? icon("folder", "is-dir") : icon("file-type-pdf")}
      <b title="${escapeHtml(p)}"><bdi dir="auto">${escapeHtml(baseName(p))}</bdi></b>
      <span class="pf-path" title="${escapeHtml(p)}">${isDir ? "תיקייה" : escapeHtml(dirName(p))}</span>
      <button class="pf-x" data-i="${i}" title="הסר" aria-label="הסר את ${escapeHtml(baseName(p))}">${icon("x")}</button></div>`;
  }).join("");
  $$(".pf-x").forEach((b) => b.onclick = () => {
    PICKED.splice(parseInt(b.dataset.i, 10), 1); renderPicked();
  });
}
// סיכום בסרגל הפעולות של הקליטה: מה ייכנס לזיהוי, ואזהרה אם המודל לא זמין
let MODEL_DOWN = false;
function renderIntakeStatus() {
  const el = $("#intake-status");
  if (!el) return;
  const parts = [];
  if (PICKED.length) parts.push(PICKED.length === 1 ? "נבחר פריט אחד" : `נבחרו ${PICKED.length} פריטים`);
  const opt = $("#client-select") && $("#client-select").selectedOptions[0];
  if (CLIENT_ID && opt) parts.push(`לקוח: ${escapeHtml(opt.textContent.split(" · ")[0])}`);
  el.innerHTML = parts.join('<span class="sep">·</span>');
  const hint = $("#run-hint");
  if (PICKED.length && MODEL_DOWN) {
    hint.textContent = "המודל לא זמין כרגע. הזיהוי ירוץ במצב בסיסי (ת\"ז, טלפון, דוא\"ל, חשבון ושמות שהזנת).";
    hint.classList.add("warn");
  } else if (PICKED.length) { hint.textContent = ""; hint.classList.remove("warn"); }
}
function addPicked(paths) {
  const fresh = (paths || []).filter((p) => p && !PICKED.includes(p));
  fresh.forEach((p) => PICKED.push(p));
  renderPicked();
  if (fresh.length && !CLIENT_ID) detectClient(fresh);
}
async function pick(kind) {
  if (!window.pywebview || !window.pywebview.api) {
    toast("דיאלוג הקבצים זמין רק בחלון האפליקציה", "err"); return;
  }
  const res = kind === "folder"
    ? await window.pywebview.api.pick_folder()
    : await window.pywebview.api.pick_files();
  if (res && res.length) addPicked(res);
}
// גרירה מהסייר: pywebview מעביר את הנתיבים המלאים דרך צד ה-Python (app.py)
let _dropT = null;
window.onNativeDrop = (paths) => {
  clearTimeout(_dropT);
  $("#dropzone").classList.remove("drag");
  if (paths && paths.length) { addPicked(paths); toast(`נוספו ${paths.length} פריטים`, "ok"); }
};
function wireDrop() {
  const dz = $("#dropzone");
  ["dragenter", "dragover"].forEach((ev) => window.addEventListener(ev, (e) => {
    e.preventDefault();
    if ($("#view-intake").classList.contains("active")) dz.classList.add("drag");
  }));
  window.addEventListener("dragleave", (e) => { if (!e.relatedTarget) dz.classList.remove("drag"); });
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("drag");
    if (!$("#view-intake").classList.contains("active")) return;
    clearTimeout(_dropT);
    _dropT = setTimeout(() => toast("לא התקבלו נתיבים מהגרירה. השתמש בכפתור 'בחר קבצים'.", "err"), 1200);
  });
}

// ---------- עיבוד ----------
function resetProgress(title) {
  $("#log").innerHTML = "";
  $("#prog-back").classList.add("hidden");
  $("#prog-sub").textContent = "אפשר להמשיך לעבוד במחשב. בסיום תעבור לסקירה, ושום דבר לא נצרב בלי אישורך.";
  ENGINE_INFO = { used: "", requested: "", errors: [] };
  $("#prog-title").textContent = title || "מתחיל…";
  $("#prog-error").classList.add("hidden");
  $("#prog-err-actions").classList.add("hidden");
  $("#view-progress").classList.remove("burning");
  $("#prog-spinner").classList.remove("hidden");
  $$("#stepper li").forEach((s) => s.classList.remove("active", "done"));
  show("view-progress");
}
function markStage(stage, label) {
  const order = STAGES.indexOf(stage);
  $$("#stepper li").forEach((s) => {
    const i = STAGES.indexOf(s.dataset.stage);
    if (order >= 0) {
      s.classList.toggle("done", i < order);
      s.classList.toggle("active", i === order);
    }
  });
  if (stage === "done") $$("#stepper li").forEach((s) => s.classList.add("done"));
  if (stage === "burn" || stage === "verify") $("#view-progress").classList.add("burning");
  $("#prog-title").textContent = STAGE_HE[stage] || label || stage;
  setFlow(stage === "burn" || stage === "verify" || stage === "done" ? "burn" : "process");
}
// מה המנוע דיווח בפועל (מוצג בסקירה, כדי שלא ייראה כאילו "לא זוהה כלום" בלי הסבר)
let ENGINE_INFO = { used: "", requested: "", errors: [] };
function logLine(msg) {
  const m = msg.match(/מנוע:\s*(\w+)\s*\(התבקש\s*(\w+)/);
  if (m) { ENGINE_INFO.used = m[1]; ENGINE_INFO.requested = m[2]; }
  if (/\[שגיאה\]|Traceback|שגיאה:/.test(msg)) ENGINE_INFO.errors.push(msg);
  const el = $("#log");
  const div = document.createElement("div");
  div.dir = "auto";
  if (msg.startsWith("==") || msg.startsWith("__stage__")) div.className = "l-stage";
  if (/שגיאה|error|נכשל|401/i.test(msg)) div.className = "l-err";
  div.textContent = msg;
  el.appendChild(div);
  el.scrollTop = el.scrollHeight;
}
function showError(msg) {
  $("#prog-spinner").classList.add("hidden");
  $("#prog-title").textContent = "משהו השתבש";
  $("#prog-error-msg").textContent = msg;
  $("#prog-error").classList.remove("hidden");
  $("#prog-err-actions").classList.remove("hidden");
  $(".tech-log").open = true;
}
function progressHandlers(onPreview) {
  return {
    stage: (m) => markStage(m.stage, m.label),
    log: (m) => logLine(m.msg),
    error: (m) => { logLine("שגיאה: " + m.msg); showError(m.msg); },
    preview_ready: (m) => { onPreview(m.docs); },
    done: (m) => onDone(m),
  };
}
let RUN_ARMED = false;
async function runJob() {
  if (!PICKED.length) return;
  if (DOCS.length && !BURNED && !RUN_ARMED) {
    RUN_ARMED = true;
    toast("יש סקירה פתוחה שעוד לא נצרבה. לחץ שוב כדי להתחיל עיבוד חדש במקומה.", "err");
    setTimeout(() => { RUN_ARMED = false; }, 5000);
    return;
  }
  RUN_ARMED = false;
  FLOW_MAX = 0; BURNED = false; REBURN = false; PROCESS_LOG = ""; DOCS = [];
  NAMES_ACCUM = $("#names").value.trim();
  RETURN_VIEW = "view-intake";
  resetProgress();
  setFlow("process");
  const res = await api("/api/job", {
    paths: PICKED, names: NAMES_ACCUM, allowlist: $("#allowlist").value.trim(),
    client_id: CLIENT_ID || undefined,
  });
  if (res.error) { toast(res.error, "err"); show("view-intake"); return; }
  JOB = res.job_id;
  EXCLUDED = new Set(); REVIEWED = new Set(); CUR = 0;
  listen(JOB, progressHandlers((docs) => { DOCS = docs; excludeSuggested(DOCS); enterReview(); }));
}

// ---------- סקירה ----------
function curDoc() { return DOCS[CUR]; }
function enterReview() {
  if (CUR >= DOCS.length) CUR = 0;
  renderDocNav();
  renderDoc();
  updateGate();
  show("view-review");
}
function docStats(doc) {
  const on = doc.boxes.filter((b) => !EXCLUDED.has(b.id)).length;
  return { on, off: doc.boxes.length - on };
}
function renderDocNav() {
  $("#doc-list").innerHTML = DOCS.map((d, i) => {
    const st = docStats(d);
    const ok = REVIEWED.has(d.key);
    const warn = splitUnmapped(d).found.length || d.box_level === "line";
    return `<button class="doc-item ${i === CUR ? "cur" : ""} ${ok ? "ok" : ""}" data-i="${i}">
      <span class="di-name" title="${escapeHtml(d.filename)}">${warn ? icon("alert-triangle") : ""}<bdi dir="auto">${escapeHtml(d.filename)}</bdi></span>
      <span class="di-meta">${d.pages.length} עמ' · ${st.on} להסתרה</span>
      <span class="di-state">${ok ? icon("circle-check") + "נבדק" : icon("clock") + "ממתין לבדיקה"}</span>
    </button>`;
  }).join("");
  $$(".doc-item").forEach((b) => b.onclick = () => {
    CUR = parseInt(b.dataset.i, 10); renderDocNav(); renderDoc();
  });
}
function renderDoc() {
  const doc = curDoc();
  if (!doc) return;
  $("#vb-title").innerHTML = `<bdi dir="auto">${escapeHtml(doc.filename)}</bdi> · ${doc.pages.length === 1 ? "עמוד אחד" : doc.pages.length + " עמודים"}`;

  let warns = "";
  if (ENGINE_INFO.errors.length) {
    warns += `<div class="unmapped-warn">${icon("alert-triangle")}<b>חלק מהעיבוד נכשל (${ENGINE_INFO.errors.length} שגיאות),</b>
      ולכן ייתכן שפרטים לא זוהו. <button class="link-btn" data-showlog>הצג יומן עיבוד</button></div>`;
  }
  if (ENGINE_INFO.used === "regex" && ENGINE_INFO.requested !== "regex") {
    warns += `<div class="cloud-warn">${icon("info-circle")}<b>הזיהוי רץ במצב בסיסי, בלי מודל</b> (המודל לא היה זמין).
      זוהו רק פרטים בתבנית קבועה (ת"ז, טלפון, דוא"ל, חשבון) והשמות שהזנת בשדה "שמות שחובה להסתיר".
      <button class="link-btn" data-showlog>הצג יומן עיבוד</button></div>`;
  }
  if (doc.box_level === "line") {
    warns += `<div class="cloud-warn">${icon("cloud")}<b>מסמך זה פוענח בענן (Mistral OCR).</b>
      הדיוק שם ברמת שורה, ולכן כל שורה עם פרט מזהה מוסתרת במלואה. בטל מלבנים מיותרים לפני הצריבה.</div>`;
  }
  const um = splitUnmapped(doc);
  if (um.found.length) {
    warns += `<div class="unmapped-warn">${icon("alert-triangle")}<b>זוהו פרטים שלא אותרו על העמוד, סמן אותם ידנית בגרירה:</b>
      ${um.found.map((u) => `<span class="chip">${escapeHtml(u)}</span>`).join(" ")}</div>`;
  }
  if (um.typed.length) {
    warns += `<div class="info-note">${icon("info-circle")}שמות שהזנת ולא נמצאו בטקסט של המסמך הזה:
      ${um.typed.map((u) => `<span class="chip chip-soft">${escapeHtml(u)}</span>`).join(" ")}
      <br><span class="muted">אם הם לא מופיעים בו, אין צורך לעשות דבר. אם הם כן מופיעים (למשל בסריקה חלשה שה-OCR לא קרא), סמן אותם בגרירה.</span></div>`;
  }
  $("#doc-warns").innerHTML = warns;
  $$("[data-showlog]").forEach((b) => b.onclick = showLog);

  const pagesEl = $("#pages");
  pagesEl.innerHTML = "";
  doc.pages.forEach((pg) => {
    const pw = document.createElement("div");
    pw.className = "page-wrap";
    pw.dataset.page = pg.num;
    pw.dataset.w = pg.w;
    pw.dataset.h = pg.h;
    pw.innerHTML = `<div class="page-num">עמוד ${pg.num} מתוך ${doc.pages.length}</div>
      <div class="page-inner"><img loading="lazy" src="${pg.url}" alt="עמוד ${pg.num}">
      <div class="draw-layer"></div></div>`;
    pagesEl.appendChild(pw);
    wireDraw(pw, doc);
    layoutPage(pw, doc);
  });
  applyZoom();
  renderBoxList(doc);
  pagesEl.scrollTop = 0;
  const ok = REVIEWED.has(doc.key);
  $("#btn-doc-ok").innerHTML = icon("circle-check") + (ok ? "המסמך סומן כנבדק" : "סיימתי לבדוק מסמך זה");
  $("#btn-doc-ok").classList.toggle("is-done", ok);
}

function layoutPage(pw, doc) {
  // מיקום באחוזים ממידות העמוד המקורי — עמיד לזום ולשינוי גודל.
  const w = parseFloat(pw.dataset.w), h = parseFloat(pw.dataset.h);
  if (!w || !h) return;
  const inner = $(".page-inner", pw);
  $$(".ov", inner).forEach((e) => e.remove());
  const pnum = parseInt(pw.dataset.page, 10);
  doc.boxes.filter((b) => b.page === pnum).forEach((b) => {
    const ov = document.createElement("div");
    ov.className = "ov " + (b.manual ? "man" : "det st-" + (b.status || "review")) + (EXCLUDED.has(b.id) ? " off" : "");
    ov.dataset.id = b.id;
    ov.style.left = (b.left / w * 100) + "%";
    ov.style.top = (b.top / h * 100) + "%";
    ov.style.width = (b.width / w * 100) + "%";
    ov.style.height = (b.height / h * 100) + "%";
    ov.title = (b.value ? b.value + " · " : "") + (EXCLUDED.has(b.id) ? "לא יוסתר (לחץ להחזרה)" : "יוסתר (לחץ לביטול)");
    ov.addEventListener("mousedown", (e) => e.stopPropagation());
    ov.addEventListener("click", (e) => { e.stopPropagation(); toggleBox(b.id); });
    inner.appendChild(ov);
  });
}

function toggleBox(id, forceOn) {
  const on = forceOn === undefined ? EXCLUDED.has(id) : forceOn;
  if (on) EXCLUDED.delete(id); else EXCLUDED.add(id);
  syncBox(id);
}
function syncBox(id) {
  const off = EXCLUDED.has(id);
  $$(`.ov[data-id="${CSS.escape(id)}"]`).forEach((ov) => {
    ov.classList.toggle("off", off);
    ov.title = off ? "לא יוסתר (לחץ להחזרה)" : "יוסתר (לחץ לביטול)";
  });
  refreshChecks();
  renderDocNavCounts();
  updateGate();
}
function renderDocNavCounts() {
  $$(".doc-item").forEach((b) => {
    const d = DOCS[parseInt(b.dataset.i, 10)];
    $(".di-meta", b).textContent = `${d.pages.length} עמ' · ${docStats(d).on} להסתרה`;
  });
}

// פרטים שלא אותרו: מה שהמודל זיהה (אזהרה) מול שמות שהמשתמש הקליד ואולי פשוט לא במסמך (מידע)
function splitUnmapped(doc) {
  const typed = new Set(NAMES_ACCUM.split(/\n/).map(normVal).filter(Boolean));
  const out = { found: [], typed: [] };
  (doc.unmapped || []).forEach((u) => (typed.has(normVal(u)) ? out.typed : out.found).push(u));
  return out;
}
// מצב הזיהוי: ודאי (מהכרטיס או ממה שהוזן), לבדיקה (נמצא ולא בכרטיס), הצעה (כנראה לא של הלקוח)
const ST_LABEL = {
  certain: ["ודאי", "מכרטיס הלקוח או ממה שהזנת"],
  review: ["לבדיקה", "נמצא, אבל לא בכרטיס הלקוח"],
  suggested: ["הצעה", "כנראה לא של הלקוח. לא יוסתר אלא אם תסמן"],
};
const statusOf = (b) => (b.manual ? "certain" : (b.status || "review"));
function stBadge(occ) {
  const st = statusOf(occ[0]);
  if (st === "review" && !occ[0].status) return "";   // מנוע בלי כרטיס: אין מה להציג
  const [t, hint] = ST_LABEL[st] || ST_LABEL.review;
  return `<span class="st-badge st-${st}" title="${hint}">${t}</span>`;
}
// הצעות מתחילות כלא-מסומנות: הן יושחרו רק אם המשתמש יסמן
function excludeSuggested(docs) {
  docs.forEach((d) => d.boxes.forEach((b) => { if (statusOf(b) === "suggested") EXCLUDED.add(b.id); }));
}
// ערך מנורמל: אותו שם/מספר שמופיע כמה פעמים מקובץ לשורה אחת
const normVal = (v) => String(v || "").replace(/\s+/g, " ").trim();
function renderBoxList(doc) {
  const el = $("#boxlist");
  if (!doc.boxes.length) {
    el.innerHTML = '<div class="empty">לא זוהו פרטים מזהים במסמך זה.<br>אם יש מה להסתיר, גרור מלבן על העמוד.</div>';
    return;
  }
  // קטגוריה -> ערך -> הופעות. סימון ידני בלי טקסט נשאר שורה נפרדת.
  const cats = {};
  doc.boxes.forEach((b) => {
    const v = normVal(b.value);
    const gk = v ? "v:" + v : "id:" + b.id;
    const c = (cats[b.category] = cats[b.category] || {});
    (c[gk] = c[gk] || []).push(b);
  });
  let html = "";
  for (const cat of Object.keys(cats)) {
    const groups = Object.values(cats[cat]);
    const allIds = groups.flat().map((b) => b.id);
    html += `<div class="cat-group" data-ids="${escapeHtml(JSON.stringify(allIds))}">
      <label class="cat-h"><input type="checkbox" class="cat-cb">
        <span>${escapeHtml(catHe(cat))}</span><span class="cat-n">${groups.length}</span></label>`;
    html += groups.map((occ) => {
      const ids = occ.map((b) => b.id);
      const v = normVal(occ[0].value);
      const pages = [...new Set(occ.map((b) => b.page))].sort((x, y) => x - y);
      const others = v ? otherDocsWith(doc, v) : 0;
      const multi = occ.length > 1;
      return `<div class="val-group" data-ids="${escapeHtml(JSON.stringify(ids))}" data-val="${escapeHtml(v)}">
        <div class="box-item">
          <input type="checkbox" class="g-cb" title="${multi ? `להסתיר את כל ${occ.length} ההופעות?` : "להסתיר?"}">
          <span class="val" dir="auto">${escapeHtml(occ[0].value) || "—"}</span>
          ${stBadge(occ)}
          ${multi ? `<span class="cnt" title="מספר הופעות במסמך">${occ.length} הופעות</span>` : ""}
          ${multi
            ? `<button class="pg exp" title="הצג כל הופעה בנפרד">עמ' ${pages.join(", ")} ${icon("chevron-down")}</button>`
            : `<button class="pg" data-goto="${escapeHtml(ids[0])}" title="הצג על העמוד">עמ' ${occ[0].page}</button>`}
        </div>
        ${others ? `<button class="all-docs" data-others="${others}" title="מחיל את אותה החלטה על הערך הזה בכל המסמכים"></button>` : ""}
        ${v.length >= 2 && !occ.every((b) => b.source === "card")
          ? `<button class="case-all" title="מסמן את כל ההופעות בכל המסמכים, ושומר בכרטיס הלקוח כך שיושחר בכל מסמכי התיק מעכשיו">${icon("repeat")}השחר בכל מסמכי התיק</button>` : ""}
        ${multi ? `<div class="occ hidden">${occ.map((b) =>
          `<div class="box-item sub" data-id="${escapeHtml(b.id)}">
            <input type="checkbox" class="o-cb" data-id="${escapeHtml(b.id)}">
            <span class="val">הופעה בעמוד ${b.page}</span>
            <button class="pg" data-goto="${escapeHtml(b.id)}" title="הצג על העמוד">הצג</button></div>`).join("")}</div>` : ""}
      </div>`;
    }).join("");
    html += `</div>`;
  }
  el.innerHTML = html;
  const idsOf = (node) => JSON.parse(node.dataset.ids);

  $$(".cat-group", el).forEach((g) => {
    $(".cat-cb", g).addEventListener("change", (e) => idsOf(g).forEach((id) => toggleBox(id, e.target.checked)));
  });
  $$(".val-group", el).forEach((g) => {
    const ids = idsOf(g);
    $(".g-cb", g).addEventListener("change", (e) => ids.forEach((id) => toggleBox(id, e.target.checked)));
    const row = $(".box-item", g);
    row.addEventListener("mouseenter", () => ids.forEach((id) => hl(id, true)));
    row.addEventListener("mouseleave", () => ids.forEach((id) => hl(id, false)));
    $(".val", row).addEventListener("click", () => gotoBox(ids[0]));
    const exp = $(".exp", g);
    if (exp) exp.onclick = () => $(".occ", g).classList.toggle("hidden");
    const ad = $(".all-docs", g);
    if (ad) ad.onclick = () => applyToAllDocs(g.dataset.val, !ids.some((id) => EXCLUDED.has(id)));
    const ca = $(".case-all", g);
    if (ca) ca.onclick = () => {
      const b0 = doc.boxes.find((b) => b.id === ids[0]) || {};
      ids.forEach((id) => toggleBox(id, true));
      caseWide(b0.value, b0.category === "MANUAL" ? "" : b0.category);
    };
  });
  $$(".o-cb", el).forEach((cb) => cb.addEventListener("change", () => toggleBox(cb.dataset.id, cb.checked)));
  $$(".box-item.sub", el).forEach((it) => {
    it.addEventListener("mouseenter", () => hl(it.dataset.id, true));
    it.addEventListener("mouseleave", () => hl(it.dataset.id, false));
  });
  $$("[data-goto]", el).forEach((b) => b.onclick = () => gotoBox(b.dataset.goto));
  refreshChecks();
}
function otherDocsWith(doc, v) {
  return DOCS.filter((d) => d !== doc && d.boxes.some((b) => normVal(b.value) === v)).length;
}
// מחיל על כל ההופעות של הערך בכל המסמכים את מצב השורה הנוכחית
function applyToAllDocs(v, on) {
  let n = 0;
  DOCS.forEach((d) => d.boxes.forEach((b) => {
    if (normVal(b.value) === v) { toggleBox(b.id, on); n++; }
  }));
  toast(`"${v}" ${on ? "יוסתר" : "לא יוסתר"} בכל המסמכים (${n} הופעות)`, "ok");
}
// מצב כל תיבות הסימון נגזר תמיד מ-EXCLUDED (כולל מצב חלקי)
function refreshChecks() {
  const setCb = (cb, ids) => {
    const n = ids.filter((id) => !EXCLUDED.has(id)).length;
    cb.checked = n === ids.length;
    cb.indeterminate = n > 0 && n < ids.length;
    return n;
  };
  $$("#boxlist .cat-group").forEach((g) => setCb($(".cat-cb", g), JSON.parse(g.dataset.ids)));
  $$("#boxlist .val-group").forEach((g) => {
    const n = setCb($(".g-cb", g), JSON.parse(g.dataset.ids));
    $(".box-item", g).classList.toggle("off", n === 0);
    const ad = $(".all-docs", g);
    if (ad) ad.textContent = `${n === 0 ? "בטל" : "הסתר"} גם ב-${ad.dataset.others} מסמכים נוספים`;
  });
  $$("#boxlist .o-cb").forEach((cb) => {
    const off = EXCLUDED.has(cb.dataset.id);
    cb.checked = !off;
    cb.closest(".box-item").classList.toggle("off", off);
  });
}
function hl(id, on) {
  $$(`.ov[data-id="${CSS.escape(id)}"]`).forEach((ov) => ov.classList.toggle("hl", on));
}
function gotoBox(id) {
  const ov = $(`.ov[data-id="${CSS.escape(id)}"]`);
  if (!ov) return;
  ov.scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
  ov.classList.remove("flash"); void ov.offsetWidth; ov.classList.add("flash");
}
function setAll(checked) {
  curDoc().boxes.forEach((b) => toggleBox(b.id, checked));
}

function applyZoom() {
  $$("#pages .page-wrap").forEach((pw) => { pw.style.width = (ZOOM * 100) + "%"; });
  $("#zoom-val").textContent = Math.round(ZOOM * 100) + "%";
}
function zoomBy(d) {
  ZOOM = Math.max(0.4, Math.min(3, Math.round((ZOOM + d) * 10) / 10));
  applyZoom();
}

function wireDraw(pw, doc) {
  const layer = $(".draw-layer", pw);
  layer.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const r0 = layer.getBoundingClientRect();
    const sx = e.clientX - r0.left, sy = e.clientY - r0.top;
    const rect = document.createElement("div");
    rect.className = "sel-rect";
    layer.appendChild(rect);
    function move(ev) {
      const r = layer.getBoundingClientRect();
      const x = Math.max(0, Math.min(ev.clientX - r.left, r.width));
      const y = Math.max(0, Math.min(ev.clientY - r.top, r.height));
      rect.style.left = Math.min(sx, x) + "px";
      rect.style.top = Math.min(sy, y) + "px";
      rect.style.width = Math.abs(x - sx) + "px";
      rect.style.height = Math.abs(y - sy) + "px";
    }
    async function up() {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      const img = $("img", pw);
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
      doc.box_count = doc.boxes.length;
      renderBoxList(doc);
      layoutPage(pw, doc);
      renderDocNavCounts();
      updateGate();
      toast("נוסף סימון ידני", "ok");
    }
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  });
}

function markReviewed() {
  const doc = curDoc();
  REVIEWED.add(doc.key);
  const next = DOCS.findIndex((d) => !REVIEWED.has(d.key));
  if (next >= 0) {
    CUR = next;
    renderDocNav(); renderDoc();
    toast(`המסמך סומן כנבדק. עוברים למסמך הבא (${REVIEWED.size}/${DOCS.length})`, "ok");
  } else {
    renderDocNav(); renderDoc();
    toast("כל המסמכים נבדקו. אפשר להמשיך לצריבה.", "ok");
  }
  updateGate();
}

function totals() {
  let on = 0, off = 0;
  DOCS.forEach((d) => { const s = docStats(d); on += s.on; off += s.off; });
  return { on, off, reviewed: DOCS.filter((d) => REVIEWED.has(d.key)).length };
}
function updateGate() {
  const t = totals();
  const all = t.reviewed === DOCS.length && DOCS.length > 0;
  $("#gate-summary").innerHTML =
    `<span class="g-pill ${all ? "ok" : ""}">נבדקו ${t.reviewed} מתוך ${DOCS.length} מסמכים</span>
     <span><b>${t.on}</b> סימונים יושחרו</span>` +
    (t.off ? `<span class="muted">${t.off} בוטלו על ידך</span>` : "");
  const btn = $("#btn-burn");
  btn.disabled = !all;
  $(".gate-bar").classList.toggle("all-reviewed", all);
  btn.title = all ? "" : "יש לסמן כל מסמך כ'נבדק' לפני הצריבה";
}

// שמירת ביטולים בין הרצות זיהוי (מזהי מלבנים מזוהים עשויים להשתנות)
const sig = (d, b) => `${d.key}|${b.page}|${b.value}|${b.left}|${b.top}`;
async function refine() {
  const term = $("#add-term").value.trim();
  if (!term) { toast("הקלד פרט להוספה", "err"); $("#add-term").focus(); return; }
  $("#add-term").value = "";
  await refineWith(term);
}
// "השחר בכל מסמכי התיק": סימון אחד => כל ההופעות בכל המסמכים שבסקירה, ונשמר בכרטיס הלקוח
// (בשדה המתאים) כך שיושחר אוטומטית בכל מסמך עתידי של הלקוח.
async function caseWide(value, category) {
  value = (value || "").trim();
  if (value.length < 2) { toast("אין טקסט בסימון הזה. סמן מלבן שמכסה מילים.", "err"); return; }
  await refineWith(value, { case_wide: true, category });
}
async function refineWith(term, extra) {
  NAMES_ACCUM = (NAMES_ACCUM ? NAMES_ACCUM + "\n" : "") + term;
  const offSigs = new Set();
  const before = {};
  DOCS.forEach((d) => {
    before[d.key] = d.boxes.map((b) => sig(d, b)).sort().join("\n");
    d.boxes.forEach((b) => { if (EXCLUDED.has(b.id)) offSigs.add(sig(d, b)); });
  });
  RETURN_VIEW = "view-review";
  resetProgress("מעדכן זיהוי…");
  const res = await api("/api/refine", Object.assign({
    job_id: JOB, names: NAMES_ACCUM, allowlist: $("#allowlist").value.trim(), added_term: term,
  }, extra || {}));
  if (extra && extra.case_wide) caseWideNotice(term, res);
  listen(JOB, progressHandlers((docs) => {
    DOCS = docs;
    EXCLUDED = new Set();
    DOCS.forEach((d) => {
      const prev = new Set(before[d.key].split("\n"));
      d.boxes.forEach((b) => {
        const k = sig(d, b);
        if (offSigs.has(k) || (!prev.has(k) && b.status === "suggested" && !b.manual)) EXCLUDED.add(b.id);
      });
      const after = d.boxes.map((b) => sig(d, b)).sort().join("\n");
      if (after !== before[d.key]) REVIEWED.delete(d.key);   // השתנה => צריך לבדוק שוב
    });
    enterReview();
  }));
}

function caseWideNotice(term, res) {
  if (!res || !res.has_client) {
    toast(`"${term}" יושחר בכל המסמכים שבסקירה. כדי שיישמר גם למסמכים הבאים, בחר לקוח לפני העיבוד.`, "ok");
    return;
  }
  const prev = CDOCS.filter((d) => d.job_id !== JOB).length;
  const where = res.saved_field
    ? `נשמר בכרטיס הלקוח (${CARD_FIELD_HE[res.saved_field] || res.saved_field})` : "כבר קיים בכרטיס הלקוח";
  toast(`"${term}" ${where} ויושחר בכל המסמכים שבסקירה ובכל מסמך חדש של הלקוח.` +
    (prev ? ` ל-${prev} מסמכים שעובדו קודם: "מסמכים קיימים" ← השחר מחדש.` : ""), "ok");
}
const CARD_FIELD_HE = { aliases: "כינויים", addresses: "כתובות", phones: "טלפונים", emails: 'דוא"ל',
  accounts: "חשבונות", other_ids: "מזהים נוספים", employers: "מעסיקים", places: "מקומות" };

// ---------- חזרה לסקירה אחרי צריבה ----------
// בלי OCR ובלי זיהוי חוזרים: השרת משחזר את תוכנית הסקירה ואת הביטולים מהצריבה הקודמת.
// שער האישור נשאר: כל מסמך מסומן שוב כ"נבדק" לפני צריבה חוזרת.
async function reopenReview(jobId, focusKey, clientId) {
  if (!jobId || BUSY) return;
  if (DOCS.length && !BURNED && jobId !== JOB && !RUN_ARMED) {
    RUN_ARMED = true;
    toast("יש סקירה פתוחה שעוד לא נצרבה. לחץ שוב כדי לפתוח את המסמך הזה במקומה.", "err");
    setTimeout(() => { RUN_ARMED = false; }, 5000);
    return;
  }
  RUN_ARMED = false;
  const res = await api("/api/job/reopen", { job_id: jobId, client_id: clientId || CLIENT_ID || undefined });
  if (res.error) { toast(res.error, "err"); return; }
  $("#docs-modal").classList.add("hidden");
  const sameJob = res.job_id === JOB && DOCS.length;
  JOB = res.job_id;
  DOCS = res.docs || [];
  EXCLUDED = new Set(res.excluded || []);
  REVIEWED = new Set();
  BURNED = false; REBURN = true;
  if (!sameJob) {
    NAMES_ACCUM = res.names || $("#names").value.trim();
    ENGINE_INFO = { used: "", requested: "", errors: [] };
    PROCESS_LOG = ""; BURN_LOG = "";
  }
  FLOW_MAX = Math.max(FLOW_MAX, FLOW.indexOf("review"));
  const i = focusKey ? DOCS.findIndex((d) => d.key === focusKey) : -1;
  CUR = i >= 0 ? i : 0;
  enterReview();
  toast("הסימונים מהצריבה הקודמת נפתחו, בלי עיבוד חוזר. סמן את מה שחסר, סמן כל מסמך כנבדק וצרוב שוב.", "ok");
}

let CANCEL_ARMED = false;
function cancelReview() {
  if (!CANCEL_ARMED) {
    CANCEL_ARMED = true;
    toast("לחץ שוב על 'ביטול' כדי לחזור למסך הבחירה. הסימונים יאבדו.", "err");
    setTimeout(() => { CANCEL_ARMED = false; }, 4000);
    return;
  }
  CANCEL_ARMED = false;
  show("view-intake");
}

// ---------- שער אישור לפני צריבה ----------
function openConfirm() {
  const t = totals();
  if (t.reviewed !== DOCS.length) return;
  $("#confirm-summary").innerHTML = `<table class="sum-table">
    <tr><th>מסמך</th><th>יושחרו</th><th>בוטלו</th></tr>
    ${DOCS.map((d) => { const s = docStats(d); return `<tr class="${s.on ? "" : "zero"}"><td><bdi dir="auto">${escapeHtml(d.filename)}</bdi></td><td>${s.on}</td><td>${s.off}</td></tr>`; }).join("")}
    </table>`;
  const warns = [];
  DOCS.forEach((d) => {
    const um = splitUnmapped(d);
    if (um.found.length) warns.push(`<b><bdi>${escapeHtml(d.filename)}</bdi></b>: ${um.found.length} פרטים זוהו אך לא אותרו על העמוד. ודא שסימנת אותם ידנית.`);
    if (docStats(d).on === 0) warns.push(`<b><bdi>${escapeHtml(d.filename)}</bdi></b>: אין במסמך אף סימון. הוא ייצא ללא השחרה.`);
  });
  if (REBURN) warns.unshift("הקבצים המושחרים מהצריבה הקודמת יוחלפו בקבצים החדשים.");
  $("#confirm-warns").innerHTML = warns.length ? `<div class="unmapped-warn">${warns.join("<br>")}</div>` : "";
  $("#confirm-check").checked = false;
  $("#btn-burn-go").disabled = true;
  $("#confirm-modal").classList.remove("hidden");
  setTimeout(() => $("#confirm-check").focus(), 50);
}
async function burn() {
  $("#confirm-modal").classList.add("hidden");
  RETURN_VIEW = "view-review";
  PROCESS_LOG = $("#log").innerHTML;
  resetProgress("צורב את ההשחרה…");
  $("#view-progress").classList.add("burning");
  $("#prog-sub").textContent = "הצריבה רצה במחשב הזה. בסיום תופיע בדיקה שאין שאריות קריאות.";
  setFlow("burn");
  await api("/api/burn", { job_id: JOB, excluded: Array.from(EXCLUDED) });
  listen(JOB, progressHandlers(() => {}));
}

function showLog() {
  $("#log-view").innerHTML = $("#log").innerHTML || '<div class="muted">היומן ריק.</div>';
  $("#log-modal").classList.remove("hidden");
}
async function copyLog() {
  try { await navigator.clipboard.writeText($("#log").innerText); toast("היומן הועתק", "ok"); }
  catch (e) { toast("ההעתקה נכשלה. סמן את הטקסט והעתק ידנית.", "err"); }
}

// ---------- סיום ----------
function onDone(m) {
  markStage("done");
  BURNED = true;
  BURN_LOG = $("#log").innerHTML;
  const paths = m.result_paths || (m.result ? [m.result] : []);
  const names = m.results || paths.map(baseName);
  $("#done-files").innerHTML = names.length
    ? names.map((n, i) => `<div class="df"><span class="df-name">${icon("file-type-pdf")}<bdi dir="auto">${escapeHtml(n)}</bdi></span>
        ${paths[i] ? `<span class="df-act"><button class="btn btn-sm btn-primary" data-open="${i}">${icon("external-link")}פתח</button>
        <button class="btn btn-sm btn-outline" data-reveal="${i}">${icon("folder-search")}הצג בתיקייה</button></span>` : ""}</div>`).join("")
    : '<div class="df">לא נוצר קובץ</div>';
  $$("[data-open]").forEach((b) => b.onclick = () => api("/api/open", { path: paths[+b.dataset.open] }));
  $$("[data-reveal]").forEach((b) => b.onclick = () => api("/api/open", { path: paths[+b.dataset.reveal], reveal: true }));

  const vb = $("#verify-banner");
  const v = m.verify || { total_residuals: 0 };
  if (v.total_residuals > 0) {
    const items = [];
    (v.documents || []).forEach((d) =>
      (d.residuals || []).forEach((r) => items.push(`עמ' ${r.page}: ${escapeHtml(r.value)}`)));
    vb.className = "verify-banner warn";
    vb.innerHTML = `${icon("alert-triangle")}<b>נמצאו ${v.total_residuals} שאריות אפשריות שעדיין קריאות:</b><br>` +
      items.slice(0, 12).join("<br>") +
      (items.length > 12 ? `<br>…ועוד ${items.length - 12}` : "") +
      `<br><span class="vb-tip">פתח את הקובץ ובדוק. אם צריך, הרץ שוב וסמן ידנית את מה שנשאר.</span>`;
  } else {
    vb.className = "verify-banner ok";
    vb.innerHTML = icon("shield-check") + "אומת: כל הפרטים שסומנו הוסתרו, ולא נמצאו שאריות קריאות.";
  }
  show("view-done");
}

// ---------- הגדרות ----------
function openSettings(tab) {
  loadConfig();
  $("#settings-status").textContent = "";
  $("#test-status").textContent = "";
  $("#ocr-test-status").textContent = "";
  selectTab(tab || "tab-detect");
  $("#settings-modal").classList.remove("hidden");
}
function selectTab(id) {
  $$(".tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.tab === id);
    t.setAttribute("aria-selected", t.dataset.tab === id ? "true" : "false");
  });
  $$(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === id));
}
const modeVal = () => ($("input[name=cfg-mode]:checked") || {}).value || "local";
async function loadConfig() {
  // חייב להיות GET: POST עם גוף ריק היה דורס את ההגדרות השמורות בברירות המחדל.
  const c = await (await fetch("/api/config")).json();
  CONFIG = c;
  $("#cfg-url").value = c.gemma_base_url || "";
  $("#cfg-model").value = c.gemma_model || "";
  $("#cfg-token").value = c.token || "";
  const r = $(`input[name=cfg-mode][value="${c.detect_mode || "local"}"]`);
  if (r) r.checked = true;
  $("#cfg-rurl").value = c.remote_base_url || "";
  $("#cfg-rmodel").value = c.remote_model || "";
  toggleRemote();
  loadRemoteStatus();
  $("#cfg-lang").value = c.lang || "";
  $("#cfg-cloud").checked = !!c.ocr_cloud_fallback;
  toggleCloud();
  $("#cfg-updcheck").checked = c.update_check_on_start !== false;
  loadOcrStatus();
  checkUpdate(false);
  apiGet("/api/env").then((e) => { if (e && e.path) $("#env-path").textContent = e.path; }).catch(() => {});
}
function toggleRemote() {
  const remote = modeVal() === "remote";
  $("#remote-section").classList.toggle("hidden", !remote);
  $("#local-section").classList.toggle("hidden", remote);
  $$(".radio-card").forEach((c) => c.classList.toggle("sel", $("input", c).checked));
}
function toggleCloud() {
  $("#cloud-section").classList.toggle("dim", !$("#cfg-cloud").checked);
}
async function loadRemoteStatus() {
  try {
    const s = await (await fetch("/api/remote_status")).json();
    setKeyField("#cfg-rkey", s.key_masked || "");
    $("#cfg-rkey").placeholder = s.configured ? "מוגדר — הקלד ערך חדש כדי להחליף" : "לא הוגדר";
  } catch (e) { /* ללא מפתח מוצג */ }
}
async function saveRemoteKey() {
  await fetch("/api/remote_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ remote_api_key: $("#cfg-rkey").value.trim() }),
  });
  $("#cfg-rkey").dataset.orig = $("#cfg-rkey").value;
}
// שדות המפתחות: שומרים בשרת רק שדה שהמשתמש שינה כאן. כך מפתח שנוסף ידנית
// בקובץ הסודות (בפנקס רשימות) לא יימחק כשלוחצים "שמור" על שדה שנשאר ריק.
function setKeyField(sel, val) {
  const el = $(sel);
  if (!el) return;
  el.value = val;
  el.dataset.orig = val;
}
const keyChanged = (sel) => { const el = $(sel); return !!el && el.value !== (el.dataset.orig || ""); };
async function refreshKeyFields() {
  try {
    const s = await apiGet("/api/env");
    if (s.path) $("#env-path").textContent = s.path;
    const k = s.keys || {};
    [["#cfg-rkey", "REMOTE_LLM_API_KEY"], ["#cfg-mistral", "MISTRAL_API_KEY"], ["#cfg-github", "GITHUB_TOKEN"]]
      .forEach(([sel, name]) => {
        if (keyChanged(sel)) return;          // המשתמש הקליד כאן ערך: לא דורסים
        setKeyField(sel, k[name] || "");
        $(sel).placeholder = k[name] ? "מוגדר — הקלד ערך חדש כדי להחליף" : "לא הוגדר";
      });
  } catch (e) { /* נשארים עם הערכים שנטענו */ }
}
let ENV_OPENED = false;
async function openEnvFile() {
  const r = await api("/api/env/open");
  if (r.error) { toast("לא ניתן לפתוח את קובץ הסודות: " + r.error, "err"); return; }
  ENV_OPENED = true;
  toast((r.created ? "נוצר קובץ סודות חדש ונפתח" : "קובץ הסודות נפתח") +
    " בפנקס רשימות. אחרי השמירה שם, השדות כאן יתעדכנו כשתחזור לחלון.", "ok");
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
    setKeyField("#cfg-mistral", (s.cloud && s.cloud.key_masked) || "");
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
      detect_mode: modeVal(),
      remote_base_url: $("#cfg-rurl").value.trim(),
      remote_model: $("#cfg-rmodel").value.trim(),
      lang: $("#cfg-lang").value.trim() || "heb+eng",
      ocr_cloud_fallback: $("#cfg-cloud").checked,
      update_check_on_start: $("#cfg-updcheck").checked,
    }),
  });
  if (keyChanged("#cfg-rkey")) await saveRemoteKey();
  if (keyChanged("#cfg-mistral")) await fetch("/api/ocr_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mistral_api_key: $("#cfg-mistral").value.trim() }),
  });
  if (keyChanged("#cfg-github")) await fetch("/api/update/token", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ github_token: $("#cfg-github").value.trim() }),
  });
  $("#settings-modal").classList.add("hidden");
  toast("ההגדרות נשמרו", "ok");
  await loadCfgQuiet();
  checkGemma();
}
function setStatus(el, text, kind) {
  el.textContent = text;
  el.className = "test-status " + (kind || "");
}
async function testOcrCloud() {
  const st = $("#ocr-test-status");
  setStatus(st, "בודק…");
  // שומרים קודם את המפתח (אם שונה כאן) כדי שהבדיקה תרוץ מולו
  if (keyChanged("#cfg-mistral")) await fetch("/api/ocr_key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mistral_api_key: $("#cfg-mistral").value.trim() }),
  });
  const res = await api("/api/ocr_check", {});
  if (res.ok) setStatus(st, "✓ Mistral OCR זמין (" + ((res.info && res.info.model) || "") + ")", "ok");
  else setStatus(st, "✗ " + ((res.info && res.info.error) || "לא זמין"), "bad");
  loadOcrStatus();
}
async function testConn() {
  const st = $("#test-status");
  setStatus(st, "בודק…");
  if (keyChanged("#cfg-rkey")) await saveRemoteKey();
  // light: בשרת RunPod בודקים רק /health (מאמת כתובת ומפתח בלי להדליק את המכונה).
  const res = await api("/api/preflight", {
    light: true,
    gemma_base_url: $("#cfg-url").value.trim(),
    gemma_model: $("#cfg-model").value.trim(),
    token: $("#cfg-token").value,
    detect_mode: modeVal(),
    remote_base_url: $("#cfg-rurl").value.trim(),
    remote_model: $("#cfg-rmodel").value.trim(),
  });
  const info = res.info || {};
  if (res.ok && info.none) {
    setStatus(st, "לא הוגדרה כתובת שרת. הזיהוי ירוץ בכללים ומכרטיס הלקוח.");
  } else if (res.ok && info.light) {
    setStatus(st, info.awake
      ? "✓ מחובר · המכונה פועלת"
      : "✓ מחובר · מכונה כבויה (תידלק כשתתחיל עיבוד)", "ok");
  } else if (res.ok) {
    const models = (info.models || []).join(", ");
    setStatus(st, "✓ מחובר" + (models ? ". מודלים: " + models : ""), "ok");
  } else {
    const err = info.error || "לא זמין";
    setStatus(st, "✗ " + (err.includes("401") ? "טוקן שגוי" : err), "bad");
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
      el.textContent = `יש גרסה חדשה: ${u.latest} (מותקנת: ${u.current}, ${kind})`;
    } else {
      el.className = "ocr-status";
      el.textContent = `הגרסה ${u.current} עדכנית (${kind})`;
    }
  }
  const btn = $("#btn-upd-apply");
  if (btn) btn.disabled = !u.available;
  if (u.token_masked !== undefined && $("#cfg-github") && !$("#cfg-github").value) {
    setKeyField("#cfg-github", u.token_masked || "");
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
  b.innerHTML = `${icon("download")}<b>גרסה חדשה זמינה: ${escapeHtml(u.latest)}</b>
    <span class="ub-cur">(מותקנת: ${escapeHtml(u.current)})</span>
    <button id="ub-go" class="btn btn-primary btn-sm">עדכן</button>
    <button id="ub-x" class="icon-btn" aria-label="סגור">${icon("x")}</button>`;
  $("#ub-go").onclick = applyUpdate;
  $("#ub-x").onclick = () => b.remove();
}
async function applyUpdate() {
  if (BUSY) { toast("יש עיבוד פעיל — סיים אותו לפני עדכון", "err"); return; }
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
    // בהתקנת exe הסקריפט החיצוני כבר מפעיל מחדש; בהתקנת git מציעים כפתור
    if (r.kind !== "exe") showRestartBanner(r.msg);
  } else {
    toast("העדכון נכשל", "err");
    if (st) { st.className = "ocr-status bad"; st.textContent = r.msg || "העדכון נכשל"; }
  }
}

function canRestart() {
  return !!(window.pywebview && window.pywebview.api && window.pywebview.api.restart_app);
}
function showRestartBanner(msg) {
  const upd = $("#btn-upd-apply");
  if (upd && canRestart()) {
    upd.disabled = false;
    upd.textContent = "הפעל מחדש עכשיו";
    upd.onclick = restartApp;
  }
  let b = $("#update-banner");
  if (!b) {
    b = document.createElement("div");
    b.id = "update-banner";
    b.className = "update-banner";
    document.body.appendChild(b);
  }
  b.innerHTML = canRestart()
    ? `${icon("circle-check")}<b>העדכון הותקן.</b> <span class="ub-cur">צריך להפעיל מחדש כדי שייכנס לתוקף.</span>
       <button id="ub-go" class="btn btn-primary btn-sm">הפעל מחדש עכשיו</button>
       <button id="ub-x" class="icon-btn" aria-label="סגור">${icon("x")}</button>`
    : `${icon("circle-check")}<b>${escapeHtml(msg || "העדכון הותקן.")}</b>
       <button id="ub-x" class="icon-btn" aria-label="סגור">${icon("x")}</button>`;
  if ($("#ub-go")) $("#ub-go").onclick = restartApp;
  $("#ub-x").onclick = () => b.remove();
}
async function restartApp() {
  if (BUSY) { toast("יש עיבוד פעיל — סיים אותו לפני הפעלה מחדש", "err"); return; }
  toast("מפעיל מחדש…");
  try { await window.pywebview.api.restart_app(); }
  catch (e) { toast("ההפעלה מחדש נכשלה — סגור ופתח את התוכנה ידנית", "err"); }
}

// ---------- סגירת התוכנה ----------
let QUIT_ARMED = false;
async function quitApp() {
  // בזמן עיבוד או סקירה פתוחה — דורש לחיצה שנייה, כדי לא לאבד עבודה בטעות
  const inReview = $("#view-review").classList.contains("active");
  if ((BUSY || inReview) && !QUIT_ARMED) {
    QUIT_ARMED = true;
    toast(BUSY ? "יש עיבוד פעיל. לחץ שוב על כפתור הסגירה כדי לסגור בכל זאת."
               : "הסקירה עוד לא נצרבה. לחץ שוב על כפתור הסגירה כדי לסגור בכל זאת.", "err");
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

let CLIENTS_SIG = "";
async function loadClients(selectId) {
  const res = await apiGet("/api/clients");
  CLIENTS_SIG = JSON.stringify(res.clients || []);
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
  renderIntakeStatus();
  if (!CLIENT_ID) { sum.textContent = ""; CDOCS = []; updateDocsButton(); return; }
  loadClientDocs().then(updateDocsButton).catch(() => updateDocsButton());
  const rec = await apiGet(`/api/clients/${CLIENT_ID}`);
  const t = rec.terms || { certain: [], ambiguous: [] };
  sum.textContent = `${t.certain.length + t.ambiguous.length} פרטים מהכרטיס יושחרו בכל המסמכים של הלקוח`;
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
  $("#client-docs").textContent = docs.length
    ? `${docs.length} עיבודים משויכים ללקוח. לצפייה, השחרה מחדש או מחיקה: כפתור "מסמכים קיימים".` : "";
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
    if (EDITING_CLIENT === CLIENT_ID && CDOCS.length)
      toast(`ללקוח ${CDOCS.length} מסמכים בדיסק. כדי לפנות מקום, מחק אותם קודם ב"מסמכים קיימים": מחיקת הכרטיס לא מוחקת אותם.`, "err");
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
// Claude (דרך התוסף) יכול ליצור ולעדכן כרטיסים כשהאפליקציה פתוחה: מרעננים את הרשימה
// כשחוזרים לחלון, ובבדיקה שקטה כל כמה שניות. בלי שינוי אין רינדור מחדש.
async function refreshClients() {
  if (!$("#client-modal").classList.contains("hidden")) return;
  try {
    const res = await apiGet("/api/clients");
    if (JSON.stringify(res.clients || []) === CLIENTS_SIG) return;
    const keep = $("#client-select").value;
    const known = new Set([...$("#client-select").options].map((o) => o.value));
    await loadClients(keep);
    const added = (res.clients || []).filter((c) => !known.has(c.id));
    if (added.length === 1) toast(`נוסף לקוח: ${added[0].full_name}`, "ok");
  } catch (e) { /* השרת עסוק או נסגר — ננסה שוב */ }
}
function wireClients() {
  window.addEventListener("focus", refreshClients);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshClients(); });
  setInterval(() => { if (!document.hidden) refreshClients(); }, 5000);
  $("#client-select").onchange = onClientChange;
  $("#btn-client-new").onclick = () => openClientModal(null);
  $("#btn-client-edit").onclick = async () => openClientModal(await apiGet(`/api/clients/${CLIENT_ID}`));
  $("#btn-close-client").onclick = $("#btn-client-cancel").onclick = () => $("#client-modal").classList.add("hidden");
  $("#btn-client-save").onclick = saveClient;
  $("#btn-client-delete").onclick = deleteClient;
  wireClientDocs();
  loadClients("");
}

// ---------- מסמכים קיימים של הלקוח ----------
let CDOCS = [];                 // המסמכים שכבר עובדו ללקוח הנבחר
let CDOCS_SEL = new Set();      // מזהים שנבחרו ("<job>:<key>")
const DOC_ST_HE = { redacted: "מושחר", ocr: "OCR שמור, לא נצרב", failed: "העיבוד לא הושלם", missing: "חסרים קבצים" };

function fmtSize(b) {
  if (!b) return "";
  if (b < 1024 * 1024) return Math.max(1, Math.round(b / 1024)) + " KB";
  if (b < 1024 * 1024 * 1024) return (b / 1024 / 1024).toFixed(1) + " MB";
  return (b / 1024 / 1024 / 1024).toFixed(2) + " GB";
}
function fmtDate(t) {
  const d = new Date(t * 1000);
  return d.toLocaleDateString("he-IL") + " " + d.toLocaleTimeString("he-IL", { hour: "2-digit", minute: "2-digit" });
}
async function loadClientDocs() {
  if (!CLIENT_ID) { CDOCS = []; return; }
  const res = await apiGet(`/api/clients/${CLIENT_ID}/documents`);
  CDOCS = res.documents || [];
  const ids = new Set(CDOCS.map((d) => d.id));
  CDOCS_SEL = new Set([...CDOCS_SEL].filter((i) => ids.has(i)));
}
function updateDocsButton() {
  const b = $("#btn-client-docs");
  b.classList.toggle("hidden", !CLIENT_ID);
  b.innerHTML = icon("folder-open") + (CDOCS.length ? `מסמכים קיימים (${CDOCS.length})` : "מסמכים קיימים");
}
async function openDocsModal() {
  if (!CLIENT_ID) return;
  CDOCS_SEL = new Set();
  $("#docs-confirm").classList.add("hidden");
  const opt = $("#client-select").selectedOptions[0];
  $("#docs-title").textContent = "מסמכי הלקוח" + (opt ? `: ${opt.textContent.split(" · ")[0]}` : "");
  $("#docs-list").innerHTML = '<div class="docs-empty">טוען…</div>';
  $("#docs-modal").classList.remove("hidden");
  await loadClientDocs();
  updateDocsButton();
  renderClientDocs();
}
function renderClientDocs() {
  const list = $("#docs-list");
  const total = CDOCS.reduce((s, d) => s + (d.size || 0), 0);
  $("#docs-total").textContent = CDOCS.length ? `${CDOCS.length} מסמכים · ${fmtSize(total)} בדיסק` : "";
  if (!CDOCS.length) {
    list.innerHTML = '<div class="docs-empty">עוד לא עובדו מסמכים ללקוח הזה.</div>';
    updateDocsSel(); return;
  }
  list.innerHTML = CDOCS.map((d, i) => {
    const meta = [fmtDate(d.added), d.pages ? `${d.pages} עמ'` : "", fmtSize(d.size),
      d.rerun ? "השחרה חוזרת" : "", d.busy ? "בעיבוד עכשיו" : ""].filter(Boolean);
    return `<label class="doc-row">
      <input type="checkbox" data-doc="${i}" ${CDOCS_SEL.has(d.id) ? "checked" : ""}>
      <span class="doc-main">
        <span class="doc-name" title="${escapeHtml(d.source || d.filename)}">${icon("file-type-pdf")}<bdi dir="auto">${escapeHtml(d.filename)}</bdi></span>
        <span class="doc-meta"><span class="doc-st ${d.state}">${DOC_ST_HE[d.state] || d.state}</span>${meta.map((m) => `<span>${escapeHtml(m)}</span>`).join("")}</span>
      </span>
      <span class="doc-act">
        ${d.redacted ? `<button class="btn btn-sm btn-primary" data-open-red="${i}">פתח מושחר</button>` : ""}
        ${d.can_review && !d.busy ? `<button class="btn btn-sm btn-outline" data-review-doc="${i}" title="פותח את מסך הסקירה עם הסימונים השמורים, בלי OCR ובלי זיהוי חוזרים">חזרה לסקירה</button>` : ""}
        ${d.source_exists ? `<button class="btn btn-sm btn-outline" data-open-src="${i}">פתח מקור</button>` : ""}
        ${d.redacted || d.source_exists ? `<button class="btn btn-sm btn-ghost" data-reveal-doc="${i}" title="הצג בתיקייה" aria-label="הצג בתיקייה">${icon("folder-search")}</button>` : ""}
      </span>
    </label>`;
  }).join("");
  $$("#docs-list [data-doc]").forEach((cb) => cb.onchange = () => {
    const id = CDOCS[+cb.dataset.doc].id;
    if (cb.checked) CDOCS_SEL.add(id); else CDOCS_SEL.delete(id);
    $("#docs-confirm").classList.add("hidden");
    updateDocsSel();
  });
  const stop = (fn) => (e) => { e.preventDefault(); e.stopPropagation(); fn(); };
  $$("#docs-list [data-open-red]").forEach((b) => b.onclick = stop(() =>
    api("/api/open", { path: CDOCS[+b.dataset.openRed].redacted })));
  $$("#docs-list [data-review-doc]").forEach((b) => b.onclick = stop(() => {
    const d = CDOCS[+b.dataset.reviewDoc];
    reopenReview(d.job_id, d.key, CLIENT_ID);
  }));
  $$("#docs-list [data-open-src]").forEach((b) => b.onclick = stop(() =>
    api("/api/open", { path: CDOCS[+b.dataset.openSrc].source })));
  $$("#docs-list [data-reveal-doc]").forEach((b) => b.onclick = stop(() => {
    const d = CDOCS[+b.dataset.revealDoc];
    api("/api/open", { path: d.redacted || d.source, reveal: true });
  }));
  updateDocsSel();
}
function selectedDocs() { return CDOCS.filter((d) => CDOCS_SEL.has(d.id)); }
function updateDocsSel() {
  const sel = selectedDocs();
  const all = $("#docs-all");
  all.checked = CDOCS.length > 0 && sel.length === CDOCS.length;
  all.indeterminate = sel.length > 0 && sel.length < CDOCS.length;
  const canRerun = sel.length > 0 && sel.every((d) => d.has_ocr && !d.busy);
  $("#btn-docs-rerun").disabled = !canRerun;
  $("#btn-docs-rerun").title = sel.length && !canRerun
    ? "חלק מהמסמכים שנבחרו אין להם OCR שמור. עבד אותם מחדש מהקובץ המקורי." : "";
  $("#btn-docs-delete").disabled = !sel.length || sel.some((d) => d.busy);
  $("#docs-sel").textContent = sel.length
    ? `נבחרו ${sel.length} · ${fmtSize(sel.reduce((s, d) => s + (d.size || 0), 0))}` : "";
}
function toggleAllDocs() {
  CDOCS_SEL = $("#docs-all").checked ? new Set(CDOCS.map((d) => d.id)) : new Set();
  $("#docs-confirm").classList.add("hidden");
  renderClientDocs();
}
function askDeleteDocs() {
  const sel = selectedDocs();
  if (!sel.length) return;
  const hasRed = sel.some((d) => d.redacted);
  $("#docs-confirm-text").innerHTML =
    `<b>למחוק ${sel.length === 1 ? "מסמך אחד" : sel.length + " מסמכים"} (${fmtSize(sel.reduce((s, d) => s + (d.size || 0), 0))})?</b>
     <ul>${sel.slice(0, 20).map((d) => `<li dir="auto">${escapeHtml(d.filename)}</li>`).join("")}${sel.length > 20 ? `<li>…ועוד ${sel.length - 20}</li>` : ""}</ul>
     יימחקו מתיקיית האפליקציה: העותק, ה-OCR השמור${hasRed ? " <b>והקובץ המושחר</b>" : ""}. הפעולה אינה הפיכה.
     הקובץ המקורי בתיקיית הלקוח לא יימחק.${hasRed ? " אם צריך את הקובץ המושחר, העתק אותו קודם (כפתור 'הצג בתיקייה')." : ""}`;
  $("#docs-confirm").classList.remove("hidden");
  $("#btn-docs-del-yes").focus();
}
async function doDeleteDocs() {
  const ids = [...CDOCS_SEL];
  $("#btn-docs-del-yes").disabled = true;
  try {
    const res = await api(`/api/clients/${CLIENT_ID}/documents/delete`, { ids });
    if (res.error) { toast(res.error, "err"); return; }
    toast(`נמחקו ${res.deleted} מסמכים · פונו ${fmtSize(res.freed) || "0 KB"}`, "ok");
    CDOCS = res.documents || [];
    CDOCS_SEL = new Set();
    $("#docs-confirm").classList.add("hidden");
    renderClientDocs();
    updateDocsButton();
    loadClients(CLIENT_ID);
  } finally {
    $("#btn-docs-del-yes").disabled = false;
  }
}
async function rerunDocs() {
  const ids = [...CDOCS_SEL];
  if (!ids.length) return;
  if (DOCS.length && !BURNED && !RUN_ARMED) {
    RUN_ARMED = true;
    toast("יש סקירה פתוחה שעוד לא נצרבה. לחץ שוב כדי להתחיל השחרה חדשה במקומה.", "err");
    setTimeout(() => { RUN_ARMED = false; }, 5000);
    return;
  }
  RUN_ARMED = false;
  $("#docs-modal").classList.add("hidden");
  FLOW_MAX = 0; BURNED = false; REBURN = false; PROCESS_LOG = ""; DOCS = [];
  NAMES_ACCUM = $("#names").value.trim();
  RETURN_VIEW = "view-intake";
  resetProgress("משתמש ב-OCR השמור…");
  setFlow("process");
  const res = await api("/api/job/rerun", {
    client_id: CLIENT_ID, ids, names: NAMES_ACCUM, allowlist: $("#allowlist").value.trim(),
  });
  if (res.error) { toast(res.error, "err"); show("view-intake"); return; }
  JOB = res.job_id;
  EXCLUDED = new Set(); REVIEWED = new Set(); CUR = 0;
  listen(JOB, progressHandlers((docs) => { DOCS = docs; excludeSuggested(DOCS); enterReview(); }));
}
function wireClientDocs() {
  $("#btn-client-docs").onclick = openDocsModal;
  $("#docs-all").onchange = toggleAllDocs;
  $("#btn-docs-rerun").onclick = rerunDocs;
  $("#btn-docs-delete").onclick = askDeleteDocs;
  $("#btn-docs-del-no").onclick = () => $("#docs-confirm").classList.add("hidden");
  $("#btn-docs-del-yes").onclick = doDeleteDocs;
}

// ---------- גרסה בכותרת ----------
async function loadVersion() {
  try {
    const v = await (await fetch("/api/version")).json();
    const el = $("#app-version");
    el.textContent = "v" + v.version + (v.commit ? " · " + v.commit : "");
    el.title = [v.branch ? "ענף: " + v.branch : "", v.commit ? "commit: " + v.commit : ""].filter(Boolean).join("\n");
  } catch (e) { /* בלי גרסה — לא קריטי */ }
}

// ---------- חיבור אירועים ----------
function init() {
  $("#btn-pick-files").onclick = () => pick("files");
  $("#btn-pick-folder").onclick = () => pick("folder");
  $("#btn-clear-picked").onclick = () => { PICKED = []; renderPicked(); };
  $("#btn-run").onclick = runJob;
  wireDrop();

  $("#btn-err-back").onclick = () => {
    if (RETURN_VIEW === "view-review" && DOCS.length) enterReview(); else show("view-intake");
  };
  $("#btn-err-settings").onclick = () => openSettings("tab-detect");

  $("#btn-refine").onclick = refine;
  $("#add-term").addEventListener("keydown", (e) => { if (e.key === "Enter") refine(); });
  $$(".findings [data-act]").forEach((b) => b.onclick = () => setAll(b.dataset.act === "all"));
  $("#btn-doc-ok").onclick = markReviewed;
  $("#btn-log").onclick = showLog;
  $("#btn-copy-log").onclick = copyLog;
  $("#zoom-in").onclick = () => zoomBy(0.2);
  $("#zoom-out").onclick = () => zoomBy(-0.2);
  $("#zoom-fit").onclick = () => { ZOOM = 1; applyZoom(); };
  $("#btn-burn").onclick = openConfirm;
  $("#btn-cancel").onclick = cancelReview;
  $("#confirm-check").onchange = () => { $("#btn-burn-go").disabled = !$("#confirm-check").checked; };
  $("#btn-burn-go").onclick = burn;
  $$("[data-close]").forEach((b) => b.onclick = () => $("#" + b.dataset.close).classList.add("hidden"));

  $$("#flow li").forEach((li) => {
    li.onclick = () => goStep(li.dataset.step);
    li.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); goStep(li.dataset.step); } };
  });
  $("#btn-resume").onclick = () => goStep("review");
  $("#btn-back-review").onclick = () => reopenReview(JOB);
  $("#btn-new").onclick = () => {
    PICKED = []; DOCS = []; EXCLUDED = new Set(); REVIEWED = new Set();
    FLOW_MAX = 0; BURNED = false; REBURN = false; PROCESS_LOG = "";
    renderPicked(); show("view-intake");
  };

  $("#gemma-badge").onclick = () => checkGemma();
  $("#btn-settings").onclick = () => openSettings();
  $$(".tab").forEach((t) => t.onclick = () => selectTab(t.dataset.tab));
  $$("input[name=cfg-mode]").forEach((r) => r.onchange = toggleRemote);
  $("#cfg-cloud").onchange = toggleCloud;
  $("#btn-close-settings").onclick = () => $("#settings-modal").classList.add("hidden");
  $("#btn-cancel-settings").onclick = () => $("#settings-modal").classList.add("hidden");
  $("#btn-save-settings").onclick = saveConfig;
  $("#btn-test").onclick = testConn;
  $("#btn-test-ocr").onclick = testOcrCloud;
  $("#btn-open-env").onclick = openEnvFile;
  // חזרה מפנקס הרשימות: מרעננים את שדות המפתחות מהקובץ
  window.addEventListener("focus", () => {
    if (ENV_OPENED && !$("#settings-modal").classList.contains("hidden")) refreshKeyFields();
  });
  $("#btn-quit").onclick = quitApp;
  $("#btn-upd-check").onclick = () => checkUpdate(true);
  $("#btn-upd-apply").onclick = applyUpdate;

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const open = $$(".modal").filter((m) => !m.classList.contains("hidden"));
    if (open.length) open[open.length - 1].classList.add("hidden");
  });

  setFlow("intake");
  renderPicked();
  loadVersion();
  wireClients();
  loadCfgQuiet().then(() => {
    checkGemma();
    // בדיקת עדכון ברקע בעת הפעלה (אם מופעל בהגדרות)
    if (CONFIG.update_check_on_start !== false) setTimeout(() => checkUpdate(false), 1500);
  });
}
window.addEventListener("DOMContentLoaded", init);
