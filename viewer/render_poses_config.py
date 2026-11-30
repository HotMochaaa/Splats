import os
import sys
import json
import numpy as np

# Camera poses configuration:
# 1. v1_0011 (Entrance)
# 2. v2_0334 (Lift Lobby)
# 3. v2_tail_0102 (Gallery Corridor)
# 4. 1 unit off the path (from v2_tail_0102)

poses_config = [
    {
        "id": "v1_0011",
        "name": "Entrance (v1_0011)",
        "pos": [0.0, 1.31125, -3.0],
        "dir": [-0.4811, -0.0265, 0.8763],
        "up": [-0.0316, 0.9994, 0.0129]
    },
    {
        "id": "lift_lobby_v2_0334",
        "name": "Lift Lobby (v2_0334)",
        "pos": [2.177, 1.266, -6.729],
        "dir": [-0.022, -0.096, -0.995],
        "up": [-0.015, 0.995, -0.096]
    },
    {
        "id": "v2_tail_0102",
        "name": "Gallery Corridor (v2_tail_0102)",
        "pos": [6.1492, 1.2345, -11.1074],
        "dir": [-0.4018, -0.0983, 0.9104],
        "up": [-0.0593, 0.9949, 0.0813]
    },
    {
        "id": "off_path_1u",
        "name": "Off-Path 1 Unit Left (from v2_tail_0102)",
        "pos": [7.0630, 1.2558, -10.7019],
        "dir": [-0.4018, -0.0983, 0.9104],
        "up": [-0.0593, 0.9949, 0.0813]
    }
]

models_config = [
    {
        "id": "full",
        "label": "FULL",
        "file": "scene_gate3_aligned_v2.ksplat",
        "count": 1200000,
        "url": "http://localhost:5173/?scene=13th-floor&model=gate3"
    },
    {
        "id": "gate3a",
        "label": "VAR_A (alpha >= 0.06)",
        "file": "scene_gate3_alpha006.ksplat",
        "count": 647957,
        "url": "http://localhost:5173/?scene=13th-floor&model=gate3a"
    },
    {
        "id": "gate3b",
        "label": "VAR_B (alpha >= 0.10)",
        "file": "scene_gate3_alpha010.ksplat",
        "count": 397134,
        "url": "http://localhost:5173/?scene=13th-floor&model=gate3b"
    },
    {
        "id": "gate3c",
        "label": "VAR_C (alpha >= 0.10 + scale <= 98%)",
        "file": "scene_gate3_alpha010_scale98.ksplat",
        "count": 389191,
        "url": "http://localhost:5173/?scene=13th-floor&model=gate3c"
    }
]

out_json = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\viewer\render_poses_config.json"
with open(out_json, "w") as f:
    json.dump({"poses": poses_config, "models": models_config}, f, indent=2)

print(f"Saved render configuration to {out_json}")
