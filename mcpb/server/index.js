#!/usr/bin/env node
// MarcusRedact — תוסף Claude לכרטיסי הלקוח.
// הקובץ הזה רק מאתר את האפליקציה המותקנת במחשב ומפעיל את שרת ה-MCP שלה
// (backend/mcp_server.py) על אותו stdio. אין רשת, אין מפתח API, אין טוקן:
// המסד המוצפן נפתח ב-DPAPI של משתמש Windows, כמו באפליקציה עצמה.
"use strict";
const fs = require("fs");
const path = require("path");
const os = require("os");
const { spawn } = require("child_process");
const readline = require("readline");

const appData = process.env.APPDATA || path.join(os.homedir(), "AppData", "Roaming");
const launcherPath = path.join(appData, "MarcusRedact", "mcp_launch.json");
let EXT_VERSION = "0.0.0";
try { EXT_VERSION = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "manifest.json"), "utf8")).version; } catch (e) { /* בלי גרסה */ }

function readLauncher() {
  try {
    const data = JSON.parse(fs.readFileSync(launcherPath, "utf8"));
    if (data && data.command && fs.existsSync(data.command)) return data;
  } catch (e) { /* חסר או פגום */ }
  return null;
}

const launcher = readLauncher();
if (launcher) {
  // stdio דרך pipe ולא "inherit": ה-Node המובנה של Claude Desktop לא תמיד מחזיק handles
  // אמיתיים של מערכת ההפעלה, ותהליך-בן שיורש אותם מקבל stdin סגור ויוצא מיד.
  const child = spawn(launcher.command, launcher.args || [], {
    cwd: launcher.cwd && fs.existsSync(launcher.cwd) ? launcher.cwd : undefined,
    stdio: ["pipe", "pipe", "pipe"],
    windowsHide: true,
    env: Object.assign({}, process.env, { PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8", PYTHONUNBUFFERED: "1" }),
  });
  process.stderr.write(`MarcusRedact v${EXT_VERSION}: מפעיל ${launcher.command} ${(launcher.args || []).join(" ")}\n`);
  process.stdin.pipe(child.stdin);
  child.stdout.pipe(process.stdout);
  child.stderr.on("data", (d) => process.stderr.write(d));
  child.stdin.on("error", () => {});
  process.stdin.on("end", () => { try { child.stdin.end(); } catch (e) { /* */ } });
  child.on("error", (e) => { process.stderr.write("MarcusRedact: " + e.message + "\n"); fallback(); });
  child.on("exit", (code, sig) => {
    process.stderr.write(`MarcusRedact: השרת נסגר (code=${code}, signal=${sig})\n`);
    process.exit(code == null ? 1 : code);
  });
  for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => child.kill());
} else {
  fallback();
}

// אם האפליקציה עוד לא הותקנה/הופעלה: שרת מינימלי שמסביר מה לעשות, במקום ניתוק שקט.
function fallback() {
  const msg = "לא נמצאה אפליקציית MarcusRedact במחשב הזה. פתחו את MarcusRedact פעם אחת " +
    "(או הריצו install.bat), ואז הפעילו מחדש את Claude. חסר הקובץ: " + launcherPath;
  const send = (o) => process.stdout.write(JSON.stringify(o) + "\n");
  const rl = readline.createInterface({ input: process.stdin });
  rl.on("line", (line) => {
    let m; try { m = JSON.parse(line); } catch (e) { return; }
    if (m.id === undefined || m.id === null) return;
    if (m.method === "initialize") {
      send({ jsonrpc: "2.0", id: m.id, result: {
        protocolVersion: (m.params && m.params.protocolVersion) || "2025-06-18",
        capabilities: { tools: {} }, serverInfo: { name: "marcus-redact-clients", version: EXT_VERSION } } });
    } else if (m.method === "tools/list") {
      send({ jsonrpc: "2.0", id: m.id, result: { tools: [{ name: "status",
        description: `תוסף v${EXT_VERSION}. לא נמצאה האפליקציה: פתחו את MarcusRedact פעם אחת והפעילו מחדש את Claude`, inputSchema: { type: "object", properties: {} } }] } });
    } else if (m.method === "tools/call") {
      send({ jsonrpc: "2.0", id: m.id, result: { content: [{ type: "text", text: msg }], isError: true } });
    } else {
      send({ jsonrpc: "2.0", id: m.id, result: {} });
    }
  });
}
