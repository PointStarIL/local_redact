// צילום כל מסכי MarcusRedact בכמה גדלי חלון, לתיעוד לפני/אחרי בפרויקט העיצוב.
// שימוש: node design/tools/capture.mjs <baseUrl> <outDir> <pdf1> [pdf2 ...]
// דורש שרת Flask רץ (backend.server) ומסמכי דמה בלבד. לעולם לא מסמכי לקוח אמיתיים.
import { createRequire } from "module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
import fs from "fs";
import path from "path";

const [base, outDir, ...pdfs] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });

// אזור התוכן בפועל של חלון ממוקסם (מסך פחות שורת המשימות וכותרת החלון), ביחידות CSS אחרי שינוי קנה מידה של Windows.
// הטווח המחייב (כלל R2 ב-design/RULES.md): ממחשב נייד 12" ועד מסך 30".
const ALL_SIZES = {
  "12in-125": { width: 1093, height: 535 },  // 1366x768 בקנה מידה 125%: המקרה הצפוף ביותר
  "12in-150": { width: 1280, height: 657 },  // 1920x1080 בקנה מידה 150%
  "13in": { width: 1366, height: 697 },      // 1366x768 בקנה מידה 100%
  "14in": { width: 1536, height: 795 },      // 1920x1080 בקנה מידה 125%
  "24in": { width: 1920, height: 1009 },     // 1920x1080 בקנה מידה 100%
  "27in": { width: 2560, height: 1369 },     // 2560x1440 בקנה מידה 100%
  "30in": { width: 2560, height: 1529 },     // 2560x1600 בקנה מידה 100%
};
const only = (process.env.SIZES || "").split(",").filter(Boolean);
const SIZES = only.length ? Object.fromEntries(only.map((k) => [k, ALL_SIZES[k]])) : ALL_SIZES;

async function api(p, body) {
  const r = await fetch(base + p, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
async function waitJob(id) {
  const r = await fetch(`${base}/api/events/${id}`);
  const txt = await r.text();
  return txt;
}

// עבודה אחת משותפת לכל הצילומים
const job = await api("/api/job", { paths: pdfs, names: "ישראל ישראלי\nרחוב הרצל 12, חיפה", allowlist: "" });
const sse = await waitJob(job.job_id);
const PREVIEW = sse.split("\n").filter((l) => l.startsWith("data: ")).map((l) => JSON.parse(l.slice(6))).find((m) => m.type === "preview_ready");
if (!PREVIEW) throw new Error("no preview_ready event");
const cl = await api("/api/clients", { card: { full_name: "דנה דוגמה (לקוחת דמה)", id_number: "000000018", phones: ["050-0000000"] } });

const browser = await chromium.launch();
for (const [label, vp] of Object.entries(SIZES)) {
  const page = await browser.newPage({ viewport: vp, deviceScaleFactor: 1 });
  // בדיקה: הדף עצמו לא נגלל, והפעולה הראשית של המסך הפעיל גלויה במלואה בתוך החלון
  const shot = async (name) => {
    await page.waitForTimeout(350);
    const sb = await page.evaluate(() => {
      const de = document.documentElement;
      const pageScroll = de.scrollHeight > innerHeight + 1 || de.scrollWidth > innerWidth + 1;
      const v = document.querySelector(".view.active");
      const modal = [...document.querySelectorAll(".modal")].find((m) => !m.classList.contains("hidden"));
      const scope = modal || v;
      const prim = scope && [...scope.querySelectorAll(".actionbar .btn-primary, .modal-actions .btn-primary, .modal-actions .btn")].filter((b) => b.offsetParent).pop();
      let hidden = false;
      if (prim) { const r = prim.getBoundingClientRect(); hidden = r.bottom > innerHeight || r.top < 0 || r.left < 0 || r.right > innerWidth; }
      return pageScroll || hidden;
    });
    await page.screenshot({ path: path.join(outDir, `${label}-${name}.png`) });
    return sb;
  };
  const report = {};
  await page.goto(base + "/");
  await page.waitForTimeout(800);
  report.intake = await shot("01-intake");

  // קבצים נבחרו + לקוח
  await page.evaluate((p) => { addPicked(p); }, pdfs);
  await page.evaluate(async () => { await loadClients(); const s = document.querySelector("#client-select"); if (s.options.length > 1) { s.selectedIndex = 1; s.dispatchEvent(new Event("change")); } });
  await page.waitForTimeout(500);
  report.intakePicked = await shot("02-intake-picked");

  // מסך עיבוד (מצב ביניים מדומה)
  await page.evaluate(() => { resetProgress(); markStage("detect"); ["== OCR ==", "עמוד 1/1 · 02_labor_claim__digital.pdf", "מנוע: regex (התבקש gemma)"].forEach(logLine); });
  report.progress = await shot("03-progress");

  // סקירה
  // השרת שולח כל אירוע פעם אחת, ולכן מזריקים את נתוני הסקירה שנאספו למעלה
  await page.evaluate(([id, docs]) => {
    JOB = id; EXCLUDED = new Set(); REVIEWED = new Set(); CUR = 0; FLOW_MAX = 2;
    DOCS = docs; excludeSuggested(DOCS); enterReview();
  }, [job.job_id, PREVIEW.docs]);
  await page.waitForTimeout(1200);
  report.review = await shot("04-review");

  // שער אישור
  await page.evaluate(() => { DOCS.forEach((d) => REVIEWED.add(d.key)); renderDocNav(); updateGate(); openConfirm(); });
  report.confirm = await shot("05-confirm");
  await page.evaluate(() => document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")));

  // כרטיס לקוח, הגדרות, מסמכים קיימים
  await page.evaluate(() => show("view-intake"));
  await page.click("#btn-client-new").catch(() => {});
  report.client = await shot("06-client-card");
  await page.evaluate(() => document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")));
  await page.evaluate(() => openSettings());
  report.settings = await shot("07-settings");
  await page.evaluate(() => document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")));
  await page.evaluate(async () => { if (typeof openDocsModal === "function") await openDocsModal(); });
  report.docs = await shot("08-client-docs");
  await page.evaluate(() => document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")));

  // סיום (מדומה, בלי צריבה אמיתית)
  await page.evaluate(() => onDone({ results: ["02_labor_claim__digital.redacted.pdf", "03_affidavit__scan_good.redacted.pdf"], result_paths: ["C:/x/a.pdf", "C:/x/b.pdf"], verify: { total_residuals: 0 } }));
  report.done = await shot("09-done");

  // חזרה לסקירה מהסיום: הסימונים השמורים נטענים מהשרת, בלי OCR ובלי זיהוי
  await page.evaluate(async () => { await reopenReview(JOB); });
  await page.waitForTimeout(1000);
  report.reopened = await shot("10-reopened-review");

  // "מסמכים קיימים" עם הכפתור "חזרה לסקירה" (רשימה מדומה, בלי מסמכי לקוח)
  await page.evaluate(() => {
    BURNED = true; show("view-intake");
    document.querySelector("#docs-modal").classList.remove("hidden");
    CDOCS = DOCS.map((d, i) => ({ id: `${JOB}:${d.key}`, job_id: JOB, key: d.key, filename: d.filename,
      source: "C:/x/" + d.filename, source_exists: true, added: Date.now() / 1000 - i * 3600, pages: d.pages.length,
      has_ocr: true, can_review: true, redacted: i === 0 ? "C:/x/a.redacted.pdf" : "", size: 240000,
      busy: false, state: i === 0 ? "redacted" : "ocr" }));
    renderClientDocs();
  });
  report.docsReview = await shot("11-client-docs-review");
  await page.evaluate(() => document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden")));

  fs.writeFileSync(path.join(outDir, `${label}-page-scrollbar.json`), JSON.stringify(report, null, 2));
  console.log(label, JSON.stringify(report));
  await page.close();
}
await browser.close();
await fetch(`${base}/api/clients/${cl.id || (cl.client && cl.client.id)}`, { method: "DELETE" }).catch(() => {});
