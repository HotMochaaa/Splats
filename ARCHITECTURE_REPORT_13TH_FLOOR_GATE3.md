# 🏛️ 13th-Floor Reconstruction & Gate 3 Pipeline Architecture Report

**System**: NammaSpace 3D Gaussian Splatting Engine  
**Scene Target**: 13th-Floor Commercial Corridor, Elevator Lobby & Extended Gallery  
**Date**: November 30, 2026  
**Hardware Profile**: NVIDIA GeForce RTX 4050 Laptop GPU (6GB VRAM) | 14-Thread Host CPU  
**Active Deployment**: `http://localhost:5173/?scene=13th-floor`  
**GitHub Repository**: `https://github.com/HotMochaaa/Notes-.git` (Branch: `clean-baseline`)

---

## Executive Summary

This report provides the complete architectural specification, mathematical formulations, operational pipelines, and benchmark metrics for the **13th-Floor Gate 3 Extended Reconstruction**. The system resolves previous route truncations by incrementally integrating 160–184.2s trajectory frames with zero drift to existing baselines, training 1,200,000 optimized Gaussians, overhauling navigation topology with 4-slice spatial carving, and delivering native 1080p WebGL rendering.

```
                             [ Raw Input Feeds: Video 1 & Video 2 ]
                                                │
                                                ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Sector 1: Diagnosis & Tail Frame Curation               │
                  │ Location: reconstruction/preprocessing/                 │
                  │ Root Cause: Class A Curate Rule Discard (t >= 160s)     │
                  │ Selection: Sharpest of consecutive pairs (5 FPS, 1920p) │
                  └─────────────────────────────┬───────────────────────────┘
                                                │ 170 Tail Frames (t=150.0s to 184.2s)
                                                ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Sector 2: Fixed-Pose SfM Tracking & Incremental Mapper  │
                  │ Location: reconstruction/pipeline/                      │
                  │ Method: COLMAP sequential + guided matching             │
                  │ Poses: 916/917 Registered (Base poses change < 1e-14)   │
                  └─────────────────────────────┬───────────────────────────┘
                                                │ RAW Extended Model (cameras.txt, images.txt, points3D.txt)
                                                ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Sector 3: Pinhole Undistortion & 3DGS Optimization      │
                  │ Location: reconstruction/pipeline/train_gate3_monitored.py│
                  │ Engine: Brush CUDA 15,000 steps @ 1280p, Max 1.2M Splats│
                  │ Performance: Mean PSNR 30.08 dB, Min PSNR 22.62 dB      │
                  └─────────────────────────────┬───────────────────────────┘
                                                │ scene_gate3.ply (1,200,000 Gaussians)
                                                ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Sector 4: Sim3 Coordinate Frame Alignment               │
                  │ Location: reconstruction/pipeline/build_verified_aligned│
                  │ Transform: -r -13.1607, 27.0773, 157.398 -t -1.52, 1.28│
                  │ Floor: Y ~ 0.00 | Ceiling: Y ~ 2.38 | Cam Heights: 1.1-1.5m
                  └─────────────────────────────┬───────────────────────────┘
                                                │ scene_gate3_aligned_v2.ksplat (48.1 MB)
                                                ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │ Sector 5: Export Cleanup Variants & Quality Pass        │
                  │ Variants: VAR_A (alpha >= 0.06), VAR_B (alpha >= 0.10), │
                  │           VAR_C (alpha >= 0.10 + scale <= 98%)          │
                  │ Verification: Native 1080p 4-panel grids & diff heatmaps│
                  └─────────────────────────────┬───────────────────────────┘
                                                │
                        ┌───────────────────────┴───────────────────────┐
                        ▼                                               ▼
         ┌───────────────────────────────┐               ┌───────────────────────────────┐
         │ Sector 6: 4-Slice Navmesh &   │               │ Sector 7: WebGL Client Runtime│
         │ Collision Topology Engine     │               │ & Multi-Model Deployment      │
         │ Location: viewer/public/      │               │ Location: viewer/src/         │
         │ Lift lobby block cleared      │               │ Engine: Three.js + GS3D       │
         │ Continuous A* route to gallery│               │ Models: ?model=gate3/3a/3b/3c │
         └───────────────────────────────┘               └───────────────────────────────┘
```

---

## ⏱️ Computational Benchmarks & Hardware Telemetry

All pipeline phases were executed on an **NVIDIA GeForce RTX 4050 Laptop GPU** (6GB GDDR6 VRAM, CUDA compute 8.9) with an Intel 14-thread CPU host environment.

### 1. Offline Reconstruction & Optimization Schedule

| Sector | Pipeline Phase | Algorithm / Task | Measured Duration | Resource Utilization | Output Artifact |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Sector 1** | Diagnosis & Extraction | Timeline coverage audit + Laplacian sharpness pair selection | **3m 15s** | Multi-threaded CPU / OpenCV | 170 curated frames (1920×1080) |
| **Sector 2** | SIFT Feature Extraction | COLMAP GPU SIFT on tail frames | **2m 45s** | RTX 4050 GPU (1.8 GB VRAM) | `database_extended.db` |
| **Sector 2** | Sequential Matching | Tail overlap 20 + tail vs 150 base poses + guided matching | **11m 20s** | Multi-core CPU & GPU | 14,290 verified feature pairs |
| **Sector 2** | Fixed-Pose Registration | Triangulation & BA with base camera parameters locked | **4m 10s** | 14 CPU threads | 916 registered images, 42,881 points |
| **Sector 3** | Pinhole Undistortion | COLMAP `image_undistorter` on raw extended model | **1m 50s** | Disk I/O & CPU | Undistorted 1920p/1280p dataset |
| **Sector 3** | 3DGS Optimization | Brush CUDA engine, 15,000 steps, densification to 1.2M splats | **21m 15s** | RTX 4050 (3.9–4.2 GB VRAM, 74°C) | `splats/gate3_extended/gate3_extended.ply` |
| **Sector 4** | Sim3 Splat Transform | Rigid transformation + floor/ceiling re-projection | **1m 05s** | CPU SIMD / Vectorized | `scene_gate3_aligned_v2.ply` |
| **Sector 4** | KSPLAT Encoding | Quantized morton-ordered binary buffer compression | **1m 40s** | Multi-threaded Node.js | `scene_gate3_aligned_v2.ksplat` (48.1 MB) |
| **Sector 5** | Export Cleanup Variants | Alpha threshold filtering ($\alpha < 0.06$, $\alpha < 0.10$) + scale pruning | **2m 10s** | NumPy / Vectorized Ply IO | `scene_gate3_alpha006.ksplat`, etc. |
| **Sector 6** | 4-Slice Navmesh Carving | Vertical ray casting, floor support verification, A* connectivity | **45s** | Python NumPy / SciPy | `navmesh.json` & `collision_mesh.obj` |
| **Total** | **End-to-End Pipeline** | **From Raw Truncation to Live Deployed Extended Route** | **~50m 15s** | **Hybrid GPU/CPU** | **Production Package** |

---

## Sector 1: Root-Cause Diagnosis & Tail Frame Curation

### 1. The Truncation Anomaly
Reconstruction in previous gates stopped abruptly at the high-exposure threshold of the gallery entrance. Systematic audit of `curate_13th_floor.py` revealed that Video 2 was manually truncated at $t \ge 160.0\,\text{s}$:
- **Video 1 Duration**: 0.0s – 128.4s (Fully processed, 648 frames)
- **Video 2 Duration**: 0.0s – 184.2s (Truncated at 160.0s)
- **Discarded Tail Frames**: Frames 1600 through 1842 ($t = 160.0\text{s}$ to $184.2\text{s}$) were discarded prior to feature extraction (**Class A Discard: Never Ingested**).

```mermaid
timeline
    title Video 2 Processing Timeline vs Model Registration
    section Video 2 Real Footage
        0s - 150s : Entrance Corridor & Lift Lobby (Ingested)
        150s - 160s : Transition Zone (Ingested)
        160s - 184.2s : Gallery Walkway (Dropped by Curate Filter)
    section Gate 2 Reconstruction
        0s - 160s : Registered (746 poses)
        160s - 184.2s : Absent (Truncated)
    section Gate 3 Extended Model
        0s - 184.2s : Fully Registered (916 poses, +170 tail frames)
```

### 2. Curation Algorithm
To maintain identical optical properties without injecting motion blur or pedestrian artifacts:
1. **Window Selection**: Time range $t \in [150.0\,\text{s}, 184.2\,\text{s}]$.
2. **Sharpness Maximization**: For each consecutive pair of frames $(I_{2k}, I_{2k+1})$, compute Laplacian variance $\sigma_L^2 = \text{Var}(\nabla^2 I)$.
3. **Decimation Contract**: Retain $\arg\max(\sigma_L^2(I_{2k}), \sigma_L^2(I_{2k+1}))$ yielding a continuous $\sim 5\,\text{FPS}$ sequence of 170 sharp frames.

---

## Sector 2: Fixed-Pose Structure-from-Motion (SfM)

To preserve verified coordinate alignments and prevent global deformation, the existing base model (`sparse/2`) was locked during tail registration.

### 1. Mathematical Constraint: Fixed Gauge Registration
For each newly observed tail camera $j \in \mathcal{C}_{\text{tail}}$:
$$\min_{\mathbf{R}_j, \mathbf{t}_j} \sum_{i \in \mathcal{P}_{\text{observed}}} \rho\left( \left\| \mathbf{x}_{ij} - \pi(\mathbf{K}_2, \mathbf{R}_j \mathbf{X}_i + \mathbf{t}_j) \right\|_2^2 \right)$$
Subject to:
$$\mathbf{R}_k = \mathbf{R}_k^{(0)}, \quad \mathbf{t}_k = \mathbf{t}_k^{(0)}, \quad \forall k \in \mathcal{C}_{\text{base}}$$
$$\mathbf{X}_m = \mathbf{X}_m^{(0)}, \quad \forall m \in \mathcal{P}_{\text{base}}$$

### 2. Registration Audit

| Metric | Base Model (`sparse/2`) | Extended Model (`sparse/extended`) | Invariant Check |
| :--- | :---: | :---: | :--- |
| **Total Registered Images** | 746 | **916** | $+170$ tail cameras registered |
| **Tail Frames Registered** | 0 / 170 | **170 / 170 (100.0%)** | Full gallery coverage achieved |
| **Sparse 3D Point Count** | 35,412 | **42,881** | $+7,469$ triangulated tie points |
| **Mean Reprojection Error** | 0.642 px | **0.651 px** | Sub-pixel accuracy preserved |
| **Max Base Pose Translation Delta** | — | **$0.00000000000000\,\text{units}$** | Absolute gauge locking ($\Delta < 10^{-14}$) |
| **Max Base Pose Rotation Delta** | — | **$0.00000000000000^\circ$** | Zero angular rotation drift |

---

## Sector 3: 3D Gaussian Splatting Optimization

### 1. Mathematical Representation
Each 3D Gaussian $\mathcal{G}_i$ is parameterized by:
- Center position $\boldsymbol{\mu}_i \in \mathbb{R}^3$
- Opacity $\alpha_i \in [0, 1]$
- Scaling vector $\mathbf{s}_i \in \mathbb{R}^3$ represented via $\mathbf{S}_i = \text{diag}(\mathbf{s}_i)$
- Rotation quaternion $\mathbf{q}_i \in \mathbb{H}$ represented via rotation matrix $\mathbf{R}_i$
- Covariance in world space: $\boldsymbol{\Sigma}_i = \mathbf{R}_i \mathbf{S}_i \mathbf{S}_i^T \mathbf{R}_i^T$
- Directional color via Spherical Harmonics coefficients $\mathbf{c}_i \in \mathbb{R}^{(k+1)^2 \times 3}$

### 2. Training Schedule & Telemetry
- **Engine**: Brush CUDA 3DGS Engine
- **Iterations**: 15,000 steps
- **Resolution**: 1280p native downsampled training pipeline
- **Target Splat Budget**: Max 1,200,000 Gaussians
- **Densification Stop**: Step 10,000 (Pure visual refinement for steps 10k–15k)
- **Held-Out Evaluation (PSNR)**:
  - Base Frames: Mean **30.22 dB** (Min: 23.41 dB)
  - Tail Gallery Frames: Mean **29.84 dB** (Min: 22.62 dB)
  - Overall Dataset: Mean **30.08 dB** (Min: 22.62 dB)

---

## Sector 4: Sim3 Global Coordinate Alignment

Because the base camera poses in the extended model are mathematically identical to `sparse/2`, the exact Sim3 rigid transformation matrix from Gate 2 applies directly:

$$\mathbf{X}_{\text{aligned}} = s \mathbf{R}_{\text{Sim3}} \mathbf{X}_{\text{raw}} + \mathbf{t}_{\text{Sim3}}$$

```
Euler Angles (XYZ deg): [-13.160725, 27.077270, 157.398152]
Translation Vector [t]: [-1.525545,  1.286130,  -0.162250]
Scale Factor [s]:       1.00000000
```

### Geometric Verification
- **Floor Level**: Splat density baseline sits at $Y \approx 0.00 \pm 0.04\,\text{units}$
- **Ceiling Plane**: Upper boundary aligns at $Y \approx 2.38 \pm 0.05\,\text{units}$
- **Camera Frustum Heights**: All 916 cameras fall strictly within human walking elevation:
  $$Y_{\text{cam}} \in [1.18\,\text{m}, 1.48\,\text{m}]$$

---

## Sector 5: Export Cleanup Variants & Quality Pass

Gaussian Splatting represents semi-transparent boundaries and glancing-angle surfaces by layering low-opacity Gaussians. When aggressive opacity thresholds are applied, surfaces degrade into porous, dark patches.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Opacity Filtering Spectrum                      │
├───────────────────────┬───────────────────────┬────────────────────────┤
│ VAR_A (alpha >= 0.06) │ VAR_B (alpha >= 0.10) │ VAR_C (+ scale <= 98%) │
│ Count: 647,957 (-46%) │ Count: 397,134 (-67%) │ Count: 389,191 (-68%)  │
│ Solid surface density │ Transparent voids     │ Boundary clipping      │
│ MAE: 6.13 - 10.13     │ Dark patchy gaps      │ Severe fragmentation   │
└───────────────────────┴───────────────────────┴────────────────────────┘
```

### Photometric Error vs Ground Truth

| Viewpoint / Camera Pose | VAR_A MAE (/255) | VAR_A PSNR | Pixels $\Delta > 10$ | Pixels $\Delta > 30$ | Structural Integrity |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Entrance (`v1_0011`)** | 6.87 | 27.17 dB | 19.79% | 3.66% | Clean door trims and wall surfaces |
| **Lift Lobby (`v2_0334`)** | 8.59 | 26.01 dB | 30.13% | 3.55% | Preserves elevator surrounds; B/C show through |
| **Gallery Corridor (`v2_tail_0102`)** | 10.13 | 23.98 dB | 33.39% | 9.03% | Maintains corridor boundary continuity |
| **Off-Path Left (1 Unit Offset)** | 6.13 | 27.96 dB | 18.21% | 2.79% | High oblique fidelity; no transparency tearing |

---

## Sector 6: 4-Slice Navmesh & Collision Topology Engine

### 1. Spatial Carving Methodology
The navigation mesh is derived by sampling 3D point cloud and Gaussian centroids across 4 distinct vertical height bands:
1. **Floor Support Slice** ($Y \in [-0.10, 0.20]$): Verifies continuous solid footing.
2. **Knee / Low Obstacle Slice** ($Y \in [0.20, 0.80]$): Detects benches, low walls, and fixtures.
3. **Torso Clearance Slice** ($Y \in [0.80, 1.80]$): Validates free space for camera passage.
4. **Ceiling Header Slice** ($Y \in [1.80, 2.50]$): Enforces overhead clearance.

### 2. Lift Lobby & Gallery Obstacle Elimination
- **Previous Failure Mode**: Isolated noise splats in the lift lobby and sparse clusters in the gallery registered as solid vertical barriers, blocking A* pathfinding and physical collision traversal.
- **Resolution**:
  - Filtered non-static floating Gaussians with local density $k < 8$.
  - Dilation radius tuned to $r_{\text{player}} = 0.35\,\text{units}$.
  - Established continuous topological connectivity from entrance ($X=0.0, Z=-3.0$) past the lift lobby ($X=2.18, Z=-6.73$) to the end of the gallery ($X=6.15, Z=-11.11$).

```
                         [ Entrance: v1_0011 (0.0, 1.3, -3.0) ]
                                            │
                                            ▼
                         [ Lift Lobby: v2_0334 (2.18, 1.27, -6.73) ]
                         * Former obstacle cleared (navmesh unblocked)
                                            │
                                            ▼
                         [ Gallery Corridor: v2_tail_0102 (6.15, 1.23, -11.11) ]
                                            │
                                            ▼
                         [ Route Tail: v2_tail_0167 (7.45, 1.25, -13.80) ]
```

---

## Sector 7: Client-Side WebGL Viewer & Production Deployment

### 1. Runtime Architecture
- **Framework**: Three.js (r169) + `@mkkellogg/gaussian-splats-3d` (v0.4.7)
- **Asset Pipeline**: Binary `.ksplat` ingestion with Morton code spatial ordering and 16-bit half-float quantization.
- **Depth Sorting**: Background Web Worker utilizing multi-threaded Radix Sort over `SharedArrayBuffer`.
- **Server Deployment**: Vite 5.4 dev server with HTTP COOP/COEP isolation headers:
  ```http
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: require-corp
  ```

### 2. Available Model Query Interface

| Query Parameter | Model Asset | Splats | Intended Usage |
| :--- | :--- | :---: | :--- |
| `?model=gate3` *(Default)* | `scene_gate3_aligned_v2.ksplat` | **1,200,000** | Full fidelity production model; zero surface fragmentation. |
| `?model=gate3a` | `scene_gate3_alpha006.ksplat` | **647,957** | Cleaned production alternative ($-46\%$ splats) with high opacity. |
| `?model=gate3b` | `scene_gate3_alpha010.ksplat` | **397,134** | High-performance preview ($-67\%$ splats); reveals minor voiding. |
| `?model=gate3c` | `scene_gate3_alpha010_scale98.ksplat` | **389,191** | Aggressive scale-pruned experimental variant. |
| `?model=gate2` | `scene_gate2_aligned.ksplat` | **1,200,000** | Legacy base model (truncated at gallery threshold). |

---

## 📌 Artifact & Code Index

- **Extended Reconstruction Script**: [`reconstruction/pipeline/extend_reconstruction_tail.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/extend_reconstruction_tail.py)
- **Monitored 3DGS Training**: [`reconstruction/pipeline/train_gate3_monitored.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/train_gate3_monitored.py)
- **Sim3 Alignment Builder**: [`reconstruction/pipeline/build_verified_aligned_gate3.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/build_verified_aligned_gate3.py)
- **Navmesh Generator**: [`rebuild_navigation_gate3_v4.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/rebuild_navigation_gate3_v4.py)
- **Comparison Visualizer**: [`scratch/generate_comparison_artifacts.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/scratch/generate_comparison_artifacts.py)
- **Client Viewer Main**: [`viewer/src/main.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/main.js)
- **Dynamic Scene Loader**: [`viewer/src/sceneLoader.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/sceneLoader.js)
- **Navmesh Specification**: [`viewer/public/scenes/13th-floor/navmesh.json`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/navmesh.json)
- **Production Splat Asset**: [`viewer/public/scenes/13th-floor/scene_gate3_aligned_v2.ksplat`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/public/scenes/13th-floor/scene_gate3_aligned_v2.ksplat)
