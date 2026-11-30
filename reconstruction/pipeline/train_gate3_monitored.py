import os
import sys
import time
import subprocess
import threading
import glob
import json

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended"
GATE3_DIR = os.path.join(BASE_DIR, "splats", "gate3_extended")
DATASET_DIR = os.path.join(BASE_DIR, "undistorted")
BRUSH_BIN = r"C:\tools\brush_extracted\brush_app.exe"
STATUS_JSON = os.path.join(GATE3_DIR, "gate3_status.json")
TELEMETRY_CSV = os.path.join(GATE3_DIR, "gate3_telemetry.csv")

os.makedirs(GATE3_DIR, exist_ok=True)

with open(TELEMETRY_CSV, "w") as f:
    f.write("timestamp,elapsed_s,step,temp_c,vram_mb\n")

cmd = [
    BRUSH_BIN,
    DATASET_DIR,
    "--total-steps", "15000",
    "--max-resolution", "1280",
    "--max-splats", "1200000",
    "--eval-split-every", "10",
    "--eval-every", "2500",
    "--eval-save-to-disk",
    "--export-every", "500",
    "--export-path", GATE3_DIR,
    "--export-name", "export_{iter}.ply"
]

print("="*80)
print("LAUNCHING GATE 3 FULL TRAINING RUN (15,000 STEPS AT 1280P)")
print(f"Dataset: {DATASET_DIR}")
print(f"Output:  {GATE3_DIR}")
print(f"Command: {' '.join(cmd)}")
print("="*80, flush=True)

status = {
    "started_at": time.time(),
    "current_step": 0,
    "splats": 0,
    "seconds_per_step": None,
    "eta_seconds": None,
    "step_500_reported": False,
    "step_500_time": None,
    "step_500_s_per_step": None,
    "step_500_eta_s": None,
    "vram_mb": 0.0,
    "temp_c": 0.0,
    "thermal_warning": False,
    "finished": False,
    "return_code": None
}

with open(STATUS_JSON, "w") as f:
    json.dump(status, f, indent=2)

start_time = time.time()
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=GATE3_DIR, bufsize=1)

stop_event = threading.Event()
logged_steps = set()

def monitor():
    thermal_strikes = 0
    
    while not stop_event.is_set():
        if proc.poll() is not None:
            break
            
        elapsed = time.time() - start_time
        temp_c = 0.0
        vram_mb = 0.0
        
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
                    print(f"[THERMAL ALERT] GPU temp {temp_c}C sustained above 83C!", flush=True)
            else:
                thermal_strikes = max(0, thermal_strikes - 1)
        except Exception:
            pass

        # Check export checkpoints
        plys = glob.glob(os.path.join(GATE3_DIR, "export_*.ply"))
        if plys:
            for p in plys:
                bname = os.path.basename(p)
                step_str = bname.replace("export_", "").replace(".ply", "")
                try:
                    step = int(step_str)
                except ValueError:
                    continue
                    
                if step > status["current_step"]:
                    status["current_step"] = step
                    
                    # Splat count from header
                    try:
                        with open(p, "rb") as pf:
                            for _ in range(30):
                                l = pf.readline().decode("latin1", errors="ignore").strip()
                                if l.startswith("element vertex"):
                                    status["splats"] = int(l.split()[2])
                                    break
                    except Exception:
                        pass
                    
                    s_per_step = elapsed / step if step > 0 else 0
                    rem_steps = max(0, 15000 - step)
                    eta_s = rem_steps * s_per_step
                    status["seconds_per_step"] = s_per_step
                    status["eta_seconds"] = eta_s

                    if step not in logged_steps:
                        logged_steps.add(step)
                        print(f"[{elapsed:6.1f}s] Checkpoint Step {step:5d}/15000 | Splats: {status['splats']:,} | {s_per_step:.3f} s/step | ETA: {eta_s/60:.1f} min | GPU: {temp_c:.0f}C, {vram_mb:.0f} MB", flush=True)
                        
                        if step == 500 and not status["step_500_reported"]:
                            status["step_500_reported"] = True
                            status["step_500_time"] = elapsed
                            status["step_500_s_per_step"] = s_per_step
                            status["step_500_eta_s"] = eta_s
                            print(f"\n{'='*70}\n>>> STEP 500 MILESTONE REACHED <<<\n"
                                  f"Elapsed: {elapsed:.1f} s | Rate: {s_per_step:.4f} s/step | Splats: {status['splats']:,}\n"
                                  f"ETA: {eta_s:.1f} s ({eta_s/60:.2f} min) | VRAM: {vram_mb:.0f} MB | Temp: {temp_c:.1f} C\n"
                                  f"{'='*70}\n", flush=True)

        with open(TELEMETRY_CSV, "a") as f:
            f.write(f"{time.time()},{elapsed:.1f},{status['current_step']},{temp_c},{vram_mb}\n")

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

print(f"\n[DONE] Gate 3 completed with return code {proc.returncode} in {status['total_elapsed_seconds']:.1f}s", flush=True)

# Prune checkpoints to keep only every 2500 steps (and 15000)
if proc.returncode == 0:
    print("Pruning intermediate checkpoints to retain every 2,500 steps...", flush=True)
    plys = glob.glob(os.path.join(GATE3_DIR, "export_*.ply"))
    kept = []
    removed = []
    for p in plys:
        step = int(os.path.basename(p).replace("export_", "").replace(".ply", ""))
        if step % 2500 == 0:
            kept.append(p)
        else:
            try:
                os.remove(p)
                removed.append(os.path.basename(p))
            except Exception as e:
                print(f"Could not remove {p}: {e}")
    print(f"Retained checkpoints: {[os.path.basename(x) for x in kept]}")
    print(f"Removed intermediate checkpoints: {removed}", flush=True)
