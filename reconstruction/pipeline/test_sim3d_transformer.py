import os
import subprocess
import math
import numpy as np

COLMAP_BIN = r"C:\tools\colmap_extracted\bin\colmap.exe"
BASE_DIR = r"c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace\reconstruction\workspaces\13th_floor_rerun"
IN_SPARSE = os.path.join(BASE_DIR, "undistorted_raw", "sparse", "0")
OUT_SPARSE = os.path.join(BASE_DIR, "alignment", "model_aligned_sim3d")
TRANS_FILE = os.path.join(BASE_DIR, "alignment", "sim3d_transform.txt")
MAT_PATH = os.path.join(BASE_DIR, "alignment", "transform_matrix.txt")
IMG_DIR = os.path.join(BASE_DIR, "undistorted_raw", "images")
ARTIFACT_DIR = r"C:\Users\abhij\.gemini\antigravity\brain\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f"

os.makedirs(OUT_SPARSE, exist_ok=True)

# Load 4x4 matrix
T = np.loadtxt(MAT_PATH)
R = T[:3, :3]
t = T[:3, 3]

# Convert R to quaternion (qw, qx, qy, qz)
def rotmat2qvec(R):
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        S = math.sqrt(tr + 1.0) * 2
        qw = 0.25 * S
        qx = (R[2, 1] - R[1, 2]) / S
        qy = (R[0, 2] - R[2, 0]) / S
        qz = (R[1, 0] - R[0, 1]) / S
    elif (R[0, 0] > R[1, 1]) and (R[0, 0] > R[2, 2]):
        S = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        qw = (R[2, 1] - R[1, 2]) / S
        qx = 0.25 * S
        qy = (R[0, 1] + R[1, 0]) / S
        qz = (R[0, 2] + R[2, 0]) / S
    elif R[1, 1] > R[2, 2]:
        S = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        qw = (R[0, 2] - R[2, 0]) / S
        qx = (R[0, 1] + R[1, 0]) / S
        qy = 0.25 * S
        qz = (R[1, 2] + R[2, 1]) / S
    else:
        S = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        qw = (R[1, 0] - R[0, 1]) / S
        qx = (R[0, 2] + R[2, 0]) / S
        qy = (R[1, 2] + R[2, 1]) / S
        qz = 0.25 * S
    q = np.array([qw, qx, qy, qz])
    return q / np.linalg.norm(q)

q = rotmat2qvec(R)
scale = 1.0

# Write Sim3d file: scale qw qx qy qz tx ty tz
with open(TRANS_FILE, "w") as f:
    f.write(f"{scale:.8f} {q[0]:.10f} {q[1]:.10f} {q[2]:.10f} {q[3]:.10f} {t[0]:.10f} {t[1]:.10f} {t[2]:.10f}\n")

print("Wrote Sim3d transform file:")
with open(TRANS_FILE) as f:
    print(" ", f.read().strip())

# Run colmap model_transformer
cmd = [
    COLMAP_BIN, "model_transformer",
    "--input_path", IN_SPARSE,
    "--output_path", OUT_SPARSE,
    "--transform_path", TRANS_FILE
]
print("\nRunning:", " ".join(cmd))
res = subprocess.run(cmd, capture_output=True, text=True)
print("Return code:", res.returncode)

# Convert binary model to text
cmd_conv = [
    COLMAP_BIN, "model_converter",
    "--input_path", OUT_SPARSE,
    "--output_path", OUT_SPARSE,
    "--output_type", "TXT"
]
subprocess.run(cmd_conv, capture_output=True, text=True)

# Verification: Compare Point 2
with open(os.path.join(IN_SPARSE, "points3D.txt")) as f:
    for l in f:
        if l and not l.startswith("#"):
            p_in = np.array([float(x) for x in l.split()[1:4]])
            pid = l.split()[0]
            break

with open(os.path.join(OUT_SPARSE, "points3D.txt")) as f:
    for l in f:
        if l and not l.startswith("#") and l.split()[0] == pid:
            p_out = np.array([float(x) for x in l.split()[1:4]])
            break

p_expected = scale * (R @ p_in) + t
print(f"\nPoint {pid} verification:")
print(f"  Input:    {p_in}")
print(f"  Output:   {p_out}")
print(f"  Expected: {p_expected}")
diff = np.linalg.norm(p_out - p_expected)
print(f"  Difference: {diff:.2e} units (Target: 0.00)")

# Verify reprojection on 6 landmark images
import cv2

def qvec2rotmat(qvec):
    return np.array([
        [1 - 2 * qvec[2]**2 - 2 * qvec[3]**2,
         2 * qvec[1] * qvec[2] - 2 * qvec[0] * qvec[3],
         2 * qvec[3] * qvec[1] + 2 * qvec[0] * qvec[2]],
        [2 * qvec[1] * qvec[2] + 2 * qvec[0] * qvec[3],
         1 - 2 * qvec[1]**2 - 2 * qvec[3]**2,
         2 * qvec[2] * qvec[3] - 2 * qvec[0] * qvec[1]],
        [2 * qvec[3] * qvec[1] - 2 * qvec[0] * qvec[2],
         2 * qvec[2] * qvec[3] + 2 * qvec[0] * qvec[1],
         1 - 2 * qvec[1]**2 - 2 * qvec[2]**2]
    ])

cameras = {}
with open(os.path.join(OUT_SPARSE, "cameras.txt")) as f:
    for l in f:
        l = l.strip()
        if not l or l.startswith("#"): continue
        p = l.split()
        cameras[int(p[0])] = {
            "model": p[1],
            "w": int(p[2]), "h": int(p[3]),
            "fx": float(p[4]), "fy": float(p[5]),
            "cx": float(p[6]), "cy": float(p[7])
        }

points3D = {}
with open(os.path.join(OUT_SPARSE, "points3D.txt")) as f:
    for l in f:
        l = l.strip()
        if not l or l.startswith("#"): continue
        p = l.split()
        pid = int(p[0])
        xyz = np.array([float(p[1]), float(p[2]), float(p[3])], dtype=np.float64)
        points3D[pid] = xyz

images = {}
with open(os.path.join(OUT_SPARSE, "images.txt")) as f:
    lines = [x.strip() for x in f if x.strip() and not x.startswith("#")]
for i in range(0, len(lines), 2):
    p = lines[i].split()
    iid = int(p[0])
    q = np.array([float(x) for x in p[1:5]])
    tvec = np.array([float(x) for x in p[5:8]])
    cid = int(p[8])
    name = p[9]
    pts2d = lines[i+1].split()
    obs = []
    for k in range(0, len(pts2d), 3):
        x = float(pts2d[k])
        y = float(pts2d[k+1])
        pid = int(pts2d[k+2])
        if pid != -1:
            obs.append((x, y, pid))
    images[name] = {"id": iid, "q": q, "t": tvec, "cid": cid, "obs": obs}

target_frames = ["v1_0011.jpg", "v1_0051.jpg", "v1_0101.jpg", "v2_0051.jpg", "v2_0151.jpg", "v2_0351.jpg"]

print("\n--- REPROJECTION ERROR ON 6 ALIGNED LANDMARK FRAMES ---")
total_errs = []
for fname in target_frames:
    if fname not in images:
        continue
    img_data = images[fname]
    cam = cameras[img_data["cid"]]
    R_cam = qvec2rotmat(img_data["q"])
    t_cam = img_data["t"]

    errs = []
    real_img = cv2.imread(os.path.join(IMG_DIR, fname))
    overlay = real_img.copy()

    for x_obs, y_obs, pid in img_data["obs"]:
        if pid not in points3D:
            continue
        pt_w = points3D[pid]
        pt_c = R_cam @ pt_w + t_cam
        if pt_c[2] <= 1e-4:
            continue
        u = cam["fx"] * (pt_c[0] / pt_c[2]) + cam["cx"]
        v = cam["fy"] * (pt_c[1] / pt_c[2]) + cam["cy"]
        err = math.sqrt((u - x_obs)**2 + (v - y_obs)**2)
        errs.append(err)
        total_errs.append(err)

        cv2.circle(overlay, (int(round(u)), int(round(v))), 3, (0, 0, 255), -1)

    mean_e = np.mean(errs)
    med_e = np.median(errs)
    print(f"  {fname:15s}: Obs = {len(errs):4d} | Mean Error = {mean_e:.3f} px | Median = {med_e:.3f} px")

    fid_short = fname.replace(".jpg", "")
    out_overlay = os.path.join(ARTIFACT_DIR, f"verified_aligned_reproj_{fid_short}.png")
    cv2.putText(overlay, f"Verified Aligned SfM: {fname} (Mean: {mean_e:.2f} px)", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    cv2.imwrite(out_overlay, overlay)

print(f"\nOverall Reprojection Error across 6 views: Mean = {np.mean(total_errs):.3f} px")
