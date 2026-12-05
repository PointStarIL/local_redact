// מסד לקוחות משותף למשרד (הגדרות ← מסד לקוחות). קובץ נפרד מ-app.js בכוונה.
(function () {
  const q = (s) => document.querySelector(s);
  const post = async (path, body) => {
    const r = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    return r.json();
  };
  const msg = (id, text, kind) => {
    const el = q(id);
    el.textContent = text;
    el.className = "test-status " + (kind || "");
  };
  let probeT = null;

  function render(s) {
    const el = q("#shared-status");
    const shared = s.mode === "shared";
    q("#shared-connect").classList.toggle("hidden", shared && !s.error);
    q("#shared-connected").classList.toggle("hidden", !shared);
    if (!shared) {
      el.className = "ocr-status";
      el.textContent = "כרגע: מסד מקומי. הכרטיסים שמורים במחשב הזה בלבד.";
      return;
    }
    if (s.path) q("#sh-path").value = s.path;
    if (s.error) {
      el.className = "ocr-status bad";
      el.textContent = "" + s.error;
    } else if (s.online) {
      el.className = "ocr-status ok";
      el.textContent = `מחובר למסד המשותף (${s.clients} לקוחות)` +
        (s.pending ? `. ${s.pending} שינויים ממתינים לסנכרון.` : ". הכול מסונכרן.");
    } else {
      el.className = "ocr-status bad";
      el.textContent = "התיקייה המשותפת לא זמינה כרגע. עובדים מהעותק המקומי" +
        (s.pending ? `, ${s.pending} שינויים ימתינו לסנכרון.` : ".");
    }
  }

  async function load() {
    try { render(await (await fetch("/api/shared")).json()); }
    catch (e) { q("#shared-status").textContent = "לא ניתן לבדוק"; }
  }

  // אימות סיסמה מוצג רק כשנוצר מסד חדש. במסד קיים מזינים סיסמה פעם אחת.
  let probed = null;   // הנתיב שנבדק אחרון: {path, exists}
  async function probe() {
    const path = q("#sh-path").value.trim();
    const el = q("#sh-probe");
    q("#sh-pass2-wrap").classList.add("hidden");
    probed = null;
    if (!path) { el.textContent = ""; return; }
    const r = await post("/api/shared/probe", { path });
    if (!r.ok) { el.className = "ocr-status bad"; el.textContent = "" + r.error; return; }
    // נבחרה תיקיית המסד עצמה (MarcusRedact-clients): השרת מחזיר את התיקייה שמעליה
    if (r.path && r.path !== path) q("#sh-path").value = r.path;
    probed = { path: q("#sh-path").value.trim(), exists: r.exists };
    el.className = "ocr-status";
    el.textContent = r.exists
      ? "בתיקייה כבר יש מסד משרדי. הזן את סיסמת המשרד כדי להצטרף."
      : "בתיקייה עוד אין מסד. ייווצר מסד חדש עם הסיסמה שתבחר (8 תווים לפחות).";
    q("#sh-pass2-wrap").classList.toggle("hidden", r.exists);
  }

  async function connect() {
    const pass = q("#sh-pass").value;
    if (!probed || probed.path !== q("#sh-path").value.trim()) {
      clearTimeout(probeT);
      await probe();
      if (!probed) return;
      if (!probed.exists) { msg("#sh-msg", "זה מסד חדש. הזן את הסיסמה שוב באימות סיסמה.", "bad"); return; }
    }
    if (!probed.exists && pass !== q("#sh-pass2").value) {
      msg("#sh-msg", "הסיסמאות לא תואמות", "bad"); return;
    }
    msg("#sh-msg", "מתחבר…");
    const r = await post("/api/shared/connect", {
      path: q("#sh-path").value.trim(), passphrase: pass, migrate: q("#sh-migrate").checked,
    });
    if (!r.ok) { msg("#sh-msg", r.error || "החיבור נכשל", "bad"); return; }
    q("#sh-pass").value = ""; q("#sh-pass2").value = "";
    const m = r.migrated;
    msg("#sh-msg", (r.created ? "נוצר מסד משרדי חדש." : "המחשב הצטרף למסד המשרדי.") +
      (m ? ` הועברו ${m.created} כרטיסים חדשים, ${m.merged} מוזגו עם כרטיסים קיימים.` : ""), "ok");
    if (typeof toast === "function") toast(q("#sh-msg").textContent, "ok");
    render(r.status);
    if (typeof refreshClients === "function") refreshClients();
  }

  async function sync() {
    msg("#sh-msg2", "מסנכרן…");
    const s = await post("/api/shared/sync");
    render(s);
    msg("#sh-msg2", s.online ? "סונכרן" : "התיקייה לא זמינה", s.online ? "ok" : "bad");
    if (typeof refreshClients === "function") refreshClients();
  }

  async function disconnect() {
    await post("/api/shared/disconnect");
    msg("#sh-msg2", "");
    await load();
    if (typeof refreshClients === "function") refreshClients();
  }

  async function rekey() {
    msg("#sh-msg3", "מצפין מחדש…");
    const r = await post("/api/shared/rekey", { old: q("#sh-old").value, new: q("#sh-new").value });
    if (!r.ok) { msg("#sh-msg3", r.error || "נכשל", "bad"); return; }
    q("#sh-old").value = ""; q("#sh-new").value = "";
    msg("#sh-msg3", "הסיסמה הוחלפה. בשאר המחשבים יש להזין את הסיסמה החדשה.", "ok");
    load();
  }

  async function pickFolder() {
    if (!window.pywebview || !window.pywebview.api) return;
    const res = await window.pywebview.api.pick_folder();
    if (res && res.length) { q("#sh-path").value = res[0]; probe(); }
  }

  window.addEventListener("DOMContentLoaded", () => {
    if (!q("#tab-shared")) return;
    q("#btn-settings").addEventListener("click", load);
    document.querySelectorAll('.tab[data-tab="tab-shared"]').forEach((t) => t.addEventListener("click", load));
    q("#sh-path").addEventListener("input", () => { clearTimeout(probeT); probeT = setTimeout(probe, 500); });
    q("#btn-sh-pick").onclick = pickFolder;
    q("#btn-sh-connect").onclick = connect;
    q("#btn-sh-sync").onclick = sync;
    q("#btn-sh-disconnect").onclick = disconnect;
    q("#btn-sh-rekey").onclick = rekey;
  });
})();
