# -*- coding: utf-8 -*-
"""End-to-end test of the in-app update for the installed exe (CI only).

    DocRedact.exe --engine-exec tools/update_smoke.py <url-of-newer-setup.exe> <report.txt>

Runs inside the installed, frozen DocRedact.exe and calls the same code path the
"Update" button uses for an exe install (backend.updater.update_via_installer): it
downloads the setup, writes the helper .bat and starts it. The .bat waits for this
process to exit, runs the setup silently and starts the app again. The workflow then
checks that the installed version changed. exit_app=False: this process ends by itself.
"""
import sys
import traceback

url, report = sys.argv[1], sys.argv[2]
lines = []
try:
    from backend import updater
    lines.append(f"kind={updater.install_kind()} current={updater.CURRENT_VERSION}")
    ok, msg = updater.update_via_installer(url, log=lines.append, exit_app=False)
    lines.append(f"ok={ok} msg={msg}")
    code = 0 if ok else 1
except Exception:  # noqa: BLE001
    lines.append(traceback.format_exc())
    code = 1
with open(report, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
sys.exit(code)
