import os
import sys
import numpy as np

GATE2_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\splats\gate2"
eval_steps = [2500, 5000, 7500, 10000, 12500, 15000]

print("Checking available eval dirs in Gate 2:")
for s in eval_steps:
    d = os.path.join(GATE2_DIR, f"eval_{s}")
    print(f"  eval_{s}: {'EXISTS' if os.path.exists(d) else 'PENDING'}")
