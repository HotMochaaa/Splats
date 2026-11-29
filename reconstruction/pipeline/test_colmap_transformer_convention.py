import os
import subprocess
import numpy as np

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"

# Let's inspect the first camera pose in undistorted_raw vs model_aligned
IN_SPARSE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\undistorted_raw\sparse\0"
OUT_SPARSE = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\alignment\model_aligned"
MAT_PATH = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun\alignment\transform_matrix.txt"

T = np.loadtxt(MAT_PATH)
print("Transform matrix T:")
print(T)

# Read 1 point from IN_SPARSE
with open(os.path.join(IN_SPARSE, "points3D.txt")) as f:
    for l in f:
        if l and not l.startswith("#"):
            p_in = np.array([float(x) for x in l.split()[1:4]])
            pid = l.split()[0]
            break

# Read same point from OUT_SPARSE
with open(os.path.join(OUT_SPARSE, "points3D.txt")) as f:
    for l in f:
        if l and not l.startswith("#") and l.split()[0] == pid:
            p_out = np.array([float(x) for x in l.split()[1:4]])
            break

print(f"Point {pid} IN:  {p_in}")
print(f"Point {pid} OUT: {p_out}")

# What does T @ p_in give?
p_homo = np.append(p_in, 1.0)
p_T = (T @ p_homo)[:3]
print(f"T @ p_in:        {p_T}")

# What does inv(T) @ p_in give?
T_inv = np.linalg.inv(T)
p_T_inv = (T_inv @ p_homo)[:3]
print(f"inv(T) @ p_in:   {p_T_inv}")
