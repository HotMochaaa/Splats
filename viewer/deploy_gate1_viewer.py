import os
import shutil
import json

BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace"
VIEWER_SCENE_DIR = os.path.join(BASE_DIR, "viewer", "public", "scenes", "13th-floor")
GATE1_KSPLAT_SRC = os.path.join(BASE_DIR, "reconstruction", "workspaces", "13th_floor_rerun", "splats", "gate1_known_good", "export_7000.ksplat")
GATE1_KSPLAT_DST = os.path.join(VIEWER_SCENE_DIR, "gate1.ksplat")

shutil.copy2(GATE1_KSPLAT_SRC, GATE1_KSPLAT_DST)
print(f"Copied {GATE1_KSPLAT_SRC} to {GATE1_KSPLAT_DST} ({os.path.getsize(GATE1_KSPLAT_DST)/(1024*1024):.1f} MB)")

# Update scene.json
scene_json_path = os.path.join(VIEWER_SCENE_DIR, "scene.json")
with open(scene_json_path, "r") as f:
    scene_cfg = json.load(f)

scene_cfg["assets"]["splat"] = "gate1.ksplat"
scene_cfg["assets"]["mesh"] = None  # Quarantined
# Set corridor camera spawn: v1_0011 location
scene_cfg["spawn"] = {
    "position": [0.05, 0.13, -3.22],
    "target": [-0.07, 0.08, -1.00],
    "yaw": 0.0
}
scene_cfg["status"] = "GATE1_KNOWN_GOOD_ACTIVE"

with open(scene_json_path, "w") as f:
    json.dump(scene_cfg, f, indent=2)

print("Updated scene.json to point to gate1.ksplat with corridor camera spawn.")
