import os
import sys
import time
import subprocess
import threading
import glob
import json

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
GATE2_DIR = os.path.join(BASE_DIR, "splats", "gate2")
DATASET_DIR = os.path.join(BASE_DIR, "undistorted_raw")
BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
STATUS_JSON = os.path.join(GATE2_DIR, "gate2_status.json")

os.makedirs(GATE2_DIR, exist_ok=True)

cmd = [
    BRUSH_BIN,
    DATASET_DIR,
    "--total-steps", "15000",
    "--max-resolution", "1280",
    "--max-splats", "1200000",
    "--eval-split-every", "10",
    "--eval-every", "2500",
    "--eval-save-to-disk",
    "--export-every", "1000",
    "--export-path", GATE2_DIR,
    "--export-name", "export_{iter}.ply"
]

print("="*80)
print("LAUNCHING GATE 2 FULL TRAINING RUN (15,000 STEPS AT 1280P)")
print(f"Command: {' '.join(cmd)}")
print("="*80)

status = {
    "started_at": time.time(),
    "current_step": 0,
    "splats": 0,
    "seconds_per_step": None,
    "eta_seconds": None,
    "vram_mb": 0.0,
    "temp_c": 0.0,
    "thermal_warning": False,
    "finished": False,
    "return_code": None
}

with open(STATUS_JSON, "w") as f:
    json.dump(status, f, indent=2)

start_time = time.time()
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=GATE2_DIR, bufsize=1)

stop_event = threading.Event()

def monitor():
    thermal_strikes = 0
    step_500_logged = False
    
    while not stop_event.is_set():
        if proc.poll() is not None:
            break
        # Query nvidia-smi
        try:
            smi = subprocess.check_output([
                "nvidia-smi",
                "--query-gpu=temperature.gpu,memory.used",
                "--format=csv,noheader,nounits"
            ], text=True, timeout=5).strip()
            temp_str, vram_str = [x.strip() for x in smi.split(",")]
            temp_c = float(temp_str)
            vram_mb = float(vram_str)
            status["temp_c"] = temp_c
            status["vram_mb"] = vram_mb
            
            if temp_c > 83.0:
                thermal_strikes += 1
                if thermal_strikes >= 5:
                    status["thermal_warning"] = True
                    print(f"[THERMAL ALERT] GPU temp {temp_c}C sustained above 83C!")
            else:
                thermal_strikes = max(0, thermal_strikes - 1)
        except Exception:
            pass

        # Check export checkpoints
        plys = glob.glob(os.path.join(GATE2_DIR, "export_*.ply"))
        if plys:
            latest_ply = max(plys, key=lambda x: int(os.path.basename(x).replace("export_", "").replace(".ply", "")))
            step = int(os.path.basename(latest_ply).replace("export_", "").replace(".ply", ""))
            status["current_step"] = step
            
            # Splat count from header
            try:
                with open(latest_ply, "rb") as pf:
                    for _ in range(30):
                        l = pf.readline().decode("latin1", errors="ignore").strip()
                        if l.startswith("element vertex"):
                            status["splats"] = int(l.split()[2])
                            break
            except Exception:
                pass
            
            now = time.time()
            elapsed = now - start_time
            if step > 0:
                s_per_step = elapsed / step
                rem_steps = 15000 - step
                eta_s = rem_steps * s_per_step
                status["seconds_per_step"] = s_per_step
                status["eta_seconds"] = eta_s

        with open(STATUS_JSON, "w") as f:
            json.dump(status, f, indent=2)

        time.sleep(2)

t_mon = threading.Thread(target=monitor, daemon=True)
t_mon.start()

# Read stdout
for line in iter(proc.stdout.readline, ''):
    line_clean = line.strip()
    if line_clean:
        print(f"[Brush] {line_clean}", flush=True)

proc.wait()
stop_event.set()
status["finished"] = True
status["return_code"] = proc.returncode
status["total_elapsed_seconds"] = time.time() - start_time
with open(STATUS_JSON, "w") as f:
    json.dump(status, f, indent=2)

print(f"\n[DONE] Gate 2 completed with return code {proc.returncode} in {status['total_elapsed_seconds']:.1f}s")
