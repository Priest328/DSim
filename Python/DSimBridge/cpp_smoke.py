"""Run one unchanged C++ policy episode and preserve its raw UE outputs."""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EDITOR = Path(r"E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")
RUN_ID = 113
OUT = ROOT / "Saved" / "Experiments" / f"Run_{RUN_ID:03d}"
if OUT.exists():
    raise SystemExit(f"Existing run directory: {OUT}")
OUT.mkdir(parents=True)
command = [str(EDITOR), str(ROOT / "DSim.uproject"), "/Game/Maps/L_TestMap",
           "-game", "-nullrhi", "-unattended", "-nosplash", "-DSimPairLimit=1",
           "-DSimEpisodeLimit=1", f"-DSimRunId={RUN_ID}", "-DSimFreshTraining",
           f"-log=DSim_Cpp_{RUN_ID:03d}.log"]
(OUT / "manifest.json").write_text(json.dumps({
    "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
    "command": command, "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
}, indent=2), encoding="utf-8")
process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
try:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        summaries = list(OUT.rglob("episode_summary.csv"))
        if summaries and len(summaries[0].read_text(encoding="utf-8").splitlines()) >= 2:
            print(f"C++ smoke completed: {summaries[0]}")
            break
        if process.poll() is not None:
            raise RuntimeError(f"Unreal exited early: {process.returncode}")
        time.sleep(1)
    else:
        raise TimeoutError("C++ smoke did not produce episode summary")
finally:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
