import os
import sys
import time
import json
import subprocess

GATE3_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_extended\splats\gate3_extended"
STATUS_JSON = os.path.join(GATE3_DIR, "gate3_status.json")
PIPELINE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\pipeline"
PYTHON_BIN = r"C:\Users\abhij\AppData\Local\Python\bin\python.exe"

print("="*80)
print("GATE 3 COMPLETION WATCHER: EVALUATION & ALIGNMENT")
print("="*80)

last_step = 0
while True:
    if os.path.exists(STATUS_JSON):
        try:
            with open(STATUS_JSON) as f:
                st = json.load(f)
            cur_step = st.get("current_step", 0)
            if cur_step != last_step:
                last_step = cur_step
                print(f"[Watcher] Step {cur_step:5d}/15000 | Splats: {st.get('splats', 0):,} | "
                      f"Temp: {st.get('temp_c', 0)}C | VRAM: {st.get('vram_mb', 0):.0f} MB | "
                      f"ETA: {st.get('eta_seconds', 0)/60:.1f} min", flush=True)
            if st.get("finished", False):
                print(f"\n[Watcher] Training finished with return code {st.get('return_code')}!", flush=True)
                break
        except Exception:
            pass
    time.sleep(5)

# Step 4: Run Held-Out Evaluation
print("\n" + "="*80)
print("STEP 4: RUNNING HELD-OUT EVALUATION ON 15,000 STEP EXPORT")
print("="*80, flush=True)
eval_script = os.path.join(PIPELINE_DIR, "evaluate_gate3_heldout.py")
subprocess.run([PYTHON_BIN, eval_script, "15000"], check=True)

# Step 5: Run Alignment & KSplat Conversion
print("\n" + "="*80)
print("STEP 5: RUNNING SPLAT-TRANSFORM ALIGNMENT & KSPLAT CONVERSION")
print("="*80, flush=True)
align_script = os.path.join(PIPELINE_DIR, "build_verified_aligned_gate3.py")
subprocess.run([PYTHON_BIN, align_script], check=True)

print("\n" + "="*80)
print("GATE 3 PIPELINE FULLY COMPLETED SUCCESSFULLY!")
print("="*80, flush=True)
