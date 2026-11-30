# NammaSpace — Savepoint & Session Log

**Date**: 2026-11-30  
**Status**: Live & Deployed on Localhost (`http://localhost:5173`)  
**Workspace**: `c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace`

---

## 1. Summary of Completed Deliverables

### A. 13th-Floor Reconstruction & Gate 3 Full Route Extension
- **Diagnosis**: Identified Class A truncation (Video 2 frames 1600–1842, $t \ge 160$s cut by curate script).
- **Tail Extension**: Extracted sharpest tail frames, matched against last 150 registered poses, and registered with base poses fixed. Registered 916/917 frames with zero drift to existing base poses.
- **Gate 3 Retraining & Alignment**: Trained 15,000 steps at 1280p (`splats/gate3_extended`), aligned with exact Sim3 transform (`splat-transform`), converted to web-ready `scene_gate3_aligned_v2.ksplat` (1,200,000 splats).
- **Default Viewer**: Gate 3 extended model set as default (`scene_gate3_aligned_v2.ksplat`), with quick switch to Gate 2.

### B. Extended Navmesh & Collision Mesh (Lift Block & Gallery Fix)
- **Rebuilt Navmesh**: 4-slice carving from extended aligned model (916 camera poses + splat cloud).
- **Corridor Connectivity**: Cleared false obstacles in lift lobby and gallery, establishing verified collision-free path from entrance (`v1_0011`) through lift lobby to gallery tail (`v2_tail_0167`).
- **Assets**: Updated [`navmesh.json`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/navmesh.json) and [`collision_mesh.obj`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/collision_mesh.obj).

### C. Export Cleanup Variants & Quality Pass
- **Variants Generated**:
  - `VAR_A` ($\alpha \ge 0.06$): `scene_gate3_alpha006.ksplat` (647,957 splats, $-46.0\%$)
  - `VAR_B` ($\alpha \ge 0.10$): `scene_gate3_alpha010.ksplat` (397,134 splats, $-66.9\%$)
  - `VAR_C` ($\alpha \ge 0.10 + s \le 98\%$): `scene_gate3_alpha010_scale98.ksplat` (389,191 splats, $-67.6\%$)
- **Viewer Exposure**: Exposed query parameters `?model=gate3a`, `gate3b`, `gate3c` alongside default `gate3`.
- **4-Panel 1080p Verification**: Rendered identical viewpoints across 4 camera poses with amplified difference maps and photometric error analysis.
- **GPU Identification**: ANGLE Direct3D11 on NVIDIA GeForce RTX 4050 Laptop GPU.

### D. Local Deployment
- Active on host background process at `http://localhost:5173/?scene=13th-floor`.

---

## 2. Key Files Maintained

| Component | File Path |
| :--- | :--- |
| **Viewer Main** | [`viewer/src/main.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/main.js) |
| **Scene Loader** | [`viewer/src/sceneLoader.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/sceneLoader.js) |
| **13th Floor Scene Config** | [`viewer/public/scenes/13th-floor/scene.json`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/scene.json) |
| **Navmesh & Collision** | [`viewer/public/scenes/13th-floor/navmesh.json`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/navmesh.json) |
| **Gate 3 Splats (Web)** | [`viewer/public/scenes/13th-floor/scene_gate3_aligned_v2.ksplat`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/scene_gate3_aligned_v2.ksplat) |
| **Coverage Diagnosis** | [`reconstruction/coverage_diagnosis/`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/coverage_diagnosis/) |


---

## 3. How to Restart

To spin up the local viewer again:
```powershell
cd viewer
npm run dev -- --host
```
Server will be available at `http://localhost:5173/` or `http://localhost:5174/`.
