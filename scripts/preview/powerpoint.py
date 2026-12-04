"""Run the isolated PowerPoint worker with bounded waits and timeout evidence."""

import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).with_name("render_powerpoint.ps1")


def run_worker(source, destination, timeout=90, command=None):
    destination = Path(destination).resolve()
    root = Path(__file__).resolve().parents[2]
    if not any(destination != path and destination.is_relative_to(path) for path in (root / "projects", root / "tests/e2e/output")):
        raise ValueError("Render output must be inside projects or tests/e2e/output")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise FileExistsError("Preserve the previous render; choose a new directory")
    command = command or ["powershell", "-NoProfile", "-File", str(SCRIPT),
                          "-Source", str(source), "-OutputDir", str(destination)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        destination.mkdir(parents=True, exist_ok=True)
        cleanup = "manual_review_required"
        cleanup_error = None
        state_path = destination / "worker-state.json"
        try:
            state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
            if state.get("owned"):
                cleanup_command = (
                    f"try {{ $p=Get-Process -Id {int(state['powerpoint_pid'])} -ErrorAction Stop; "
                    f"if ($p.ProcessName -ne 'POWERPNT' -or $p.StartTime.ToUniversalTime().Ticks -ne {int(state['start_ticks'])} "
                    "-or $p.MainWindowHandle -ne 0) { exit 2 }; $p.Kill(); "
                    "if (-not $p.WaitForExit(10000)) { exit 3 } } catch [Microsoft.PowerShell.Commands.ProcessCommandException] {}"
                )
                cleaned = subprocess.run(["powershell", "-NoProfile", "-Command", cleanup_command],
                                         capture_output=True, timeout=15)
                cleanup = "owned_hidden_process_closed" if cleaned.returncode == 0 else "manual_review_required"
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            cleanup_error = type(error).__name__ + ": " + str(error)
        report = {"stage": "powerpoint_timeout", "status": "failed", "timeout_seconds": timeout,
                  "source": str(source), "cleanup": cleanup, "cleanup_error": cleanup_error}
        (destination / "readback.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return 124, report
    report_path = destination / "readback.json"
    if not report_path.exists():
        return result.returncode or 1, {"stage": "worker_start", "status": "failed",
                                       "error": result.stderr.decode(errors="replace")}
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    if result.returncode:
        report["worker_stderr"] = result.stderr.decode(errors="replace")
        return result.returncode, report
    if "powerpoint_pid" in report:
        wait_command = (
            f"$p=Get-Process -Id {int(report['powerpoint_pid'])} -ErrorAction SilentlyContinue; "
            "if ($null -eq $p) { exit 0 }; "
            "try { if ($p.WaitForExit(30000)) { exit 0 } else { exit 1 } } "
            f"catch {{ if ($null -eq (Get-Process -Id {int(report['powerpoint_pid'])} -ErrorAction SilentlyContinue)) "
            "{ exit 0 }; Write-Error $_; exit 2 }"
        )
        try:
            wait = subprocess.run(["powershell", "-NoProfile", "-Command", wait_command],
                                  capture_output=True, timeout=35)
            wait_error = wait.stderr.decode(errors="replace") if wait.returncode else None
            if wait.returncode and not wait_error:
                wait_error = "Owned process did not exit within 30 seconds"
        except (OSError, subprocess.TimeoutExpired) as error:
            wait_error = type(error).__name__ + ": " + str(error)
        if wait_error:
            report.update(status="failed", stage="powerpoint_exit", error=wait_error)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return 1, report
    return 0, report


if __name__ == "__main__":
    exit_code, report = run_worker(sys.argv[1], sys.argv[2])
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(exit_code)
