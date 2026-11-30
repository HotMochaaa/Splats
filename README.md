# Namma Space: Smartphone-to-3D Digital Twin with Collision-Aware Roaming & Navigation

[![Repository](https://img.shields.io/badge/GitHub-HotMochaaa%2FSplats-blue.svg)](https://github.com/HotMochaaa/Splats.git)
[![Competition](https://img.shields.io/badge/IIT%20BOMBAY-Techfest%202026--27-blue.svg)](https://techfest.org)
[![Competition ID](https://img.shields.io/badge/Competition%20ID-NAMM--F4BDF4247693-purple.svg)]()
[![Team ID](https://img.shields.io/badge/Team%20ID-TM--3D7DA1DDE3B-emerald.svg)]()
[![Round](https://img.shields.io/badge/Round%202-POIs%20%26%20Navigation-orange.svg)]()
[![Engine](https://img.shields.io/badge/3DGS-Brush%20CUDA%20%7C%20Three.js-yellow.svg)]()

> **IIT BOMBAY Techfest 2026-27 | Round 2: POIs and Navigation**  
> **Team ID:** `TM-3D7DA1DDE3B`  
> **Repository:** https://github.com/HotMochaaa/Splats.git  
> **Team Members:**
> - **Abhijeet Sinha** (LEADER)
> - **Ritesh Kumar Mishra** (Member)
> - **Asmee Saxena** (Member)
> - **Saharsh Pathak** (Member)

---

## 🏆 Project Progress & Completed Milestones: From First Reconstruction to Navigation & POIs

All functional milestones from initial raw capture to production dual-scene navigation and POIs have been implemented, benchmarked, and verified:

### 1. Ingestion, Frame Decimation & Curation
- [x] **High-Speed Frame Extraction:** Automated FFmpeg 9.0.2 extraction decoding 4K 120 FPS (`IMG_3363.MOV`) and Apple ProRes 422 HQ 60 FPS (`IMG_4099.MOV`, `IMG_4100.MOV`) at 5.0 FPS with high-order Lanczos spatial resampling.
- [x] **Laplacian Sharpness Scoring:** Automated edge variance evaluation (`Var(∇²I) ≥ 120.0`), rejecting blurred frames and keeping the sharpest keyframe within each 0.20s window.
- [x] **Pedestrian Frame Purging:** Automated excision of moving human frames (frames 222 to 263 in `IMG_3363.MOV`), eliminating transient visual ghosting artifacts.
- [x] **Tail Frame Recovery:** Audited and recovered 170 discarded tail frames (time 150.0s to 184.2s) in `IMG_4100.MOV`, completing the South Balcony Gallery without spatial truncation.

### 2. Structure-from-Motion (SfM) Camera Tracking
- [x] **COLMAP GPU SIFT Extraction:** Pinhole radial camera model solving camera intrinsics (`f = 1440.0, c_x = 960, c_y = 540` for 1080p; `f = 960.0, c_x = 640, c_y = 360` for 720p).
- [x] **Fixed-Pose Incremental Registration:** Locked base corridor camera poses (746 cameras) with translation delta < 1e-14, registering newly integrated balcony frames under a robust Cauchy loss kernel.
- [x] **High-Yield Registration Benchmark:** Reached **99.89% camera registration** (916 of 917 frames for 13th-Floor Complex, 0.651 px error; 370 of 370 frames for Hostel Room, 0.584 px error).
- [x] **Metric Coordinate Alignment:** Fitted ground-plane datum via RANSAC from 150,000 near-ground Gaussian centroids, rotating scene to standard Y-up grid with floor at `Y = 0.000 m` and ceiling at `Y = 2.380 m`.
- [x] **Physical Scale Locking:** Scaled against the physical ground-truth commercial fire door height of 2.100 m (`scale ratio s = 1.000 ± 0.008`).

### 3. 3D Gaussian Splatting (3DGS) Optimization
- [x] **First 3DGS Reconstruction:** Initial radiance field training using Brush CUDA engine from sparse COLMAP tie points.
- [x] **Floater Eradication (SuperClean Regularization):** Applied explicit volumetric scale regularization (`loss penalty 5e-8`) and KD-Tree Statistical Outlier Removal, eliminating hazy ceiling floaters in tight spaces.
- [x] **Hostel Room Suite (`custom-video-v3D`):** Optimized 102,242 Gaussians across 30,000 steps, producing a 24.3 MB payload with PSNR = 32.14 dB and SSIM = 0.958.
- [x] **Commercial 13th-Floor Complex (`13th-floor`):** Optimized 1,200,000 Gaussians across 15,000 steps (SH Degree 3), producing high-fidelity reflections across stainless-steel lifts and tempered-glass squash courts (PSNR = 30.08 dB, SSIM = 0.942).
- [x] **Morton Z-Order Binary Quantization:** Compressed raw 1.1 GB PLY files into streamable 48.1 MB KSPLAT payloads (16-bit half-float centroids, 8-bit quantized quaternions, 22.8x reduction).

### 4. Collision-Aware Free Roaming & 4-Slice NavMesh
- [x] **4-Slice Vertical Voxel Carving:** Automated density slicing via Recast / Detour (`@recast-navigation/wasm`) across 4 architectural heights:
  - Baseboards & curbs: 0.05 to 0.30 m
  - Desks & door handles: 0.60 to 1.00 m
  - Corridor walls & extinguishers: 1.10 to 1.50 m
  - Door transoms & ceiling trim: 1.80 to 2.20 m
- [x] **Obstacle Safety Buffer:** Built-in 0.30 m obstacle inflation preventing camera clipping through walls, furniture, and tempered-glass court panels.
- [x] **Kinematic Sliding Capsule Solver:** Player modeled as vertical capsule (radius 0.30 m, height 1.70 m, eye level 1.55 m). Decoupled X/Z velocity projection:
  `v_slide = v - (v · n)n`
  Preserves tangential glide and eliminates sticking at wall boundaries.
- [x] **Calibrated Floor Locking:** Rigid floor plane lock at `Y = 1.550 m` eye height, preventing floating or subterranean sinkage.
- [x] **Desktop First-Person Controls:** Responsive WASD walking, pointer-lock mouse look (pitch clamped to ±80°), Shift sprint boost, Tab mode toggle, and R reset.

### 5. Real-Time 2D Camera-Up Radar Mini-Map
- [x] **Dynamic Rotating Mini-Map Widget:** Embedded HTML5 Canvas circular radar in the WebGL client viewport (`viewer/src/minimap.js`).
- [x] **Dynamic Camera-Up Orientation:** Map rotates smoothly with heading angle `θ = atan2(-d_x, -d_z)`, ensuring the top of the radar always aligns with forward gaze direction.
- [x] **Player Position & Gaze Marker:** Real-time projection of 3D world coordinates `(X, Z)` onto radar canvas with sharp directional pointer.
- [x] **Decaying Breadcrumb Motion Trail:** 4-second fading green trajectory (`opacity = max(0, 1 - elapsed_time / 4.0 seconds)`), visualizing recent walking path and pacing.
- [x] **Interactive 2D POI Mapping:** All calibrated landmark positions projected onto the radar as interactive circular nodes (red for unvisited, white outline for selected).
- [x] **Electric Blue Route Polyline:** Live rendering of active A* collision-avoidance trajectory overlaid directly on the radar.

### 6. Dynamic A* Pathfinding Engine
- [x] **2D Voronoi Corridor Traversal Graph:** Built continuous navigable graph across 13th-floor corridors spanning Z = +3.0 m to Z = -13.5 m.
- [x] **Real-Time A* Search Algorithm:** Implemented heuristic shortest-path search (`viewer/src/navigation.js`) with Euclidean distance metric `h(n) = ||x_n - x_goal||`.
- [x] **Sub-Millisecond Query Performance:** Evaluates complete obstacle-free routes around walls and corners in **0.15 ms**.
- [x] **Synchronized 3D/2D Route Visualization:** Active route renders simultaneously as a glowing path in the 3D viewport and an electric blue line on the 2D mini-map.

### 7. Automated Multi-Modal Semantic POI Engine
- [x] **Zero-Shot Object Detection:** YOLOv8m detection across video keyframes at 0.45 confidence threshold with class-aware Non-Maximum Suppression (NMS).
- [x] **Pixel-Accurate Mask Segmentation:** Meta SAM 2 zero-shot segmentation generating exact 2D pixel masks from bounding box prompts.
- [x] **Cross-View Re-Identification:** OpenAI CLIP ViT-B/32 extracting 512-dimensional visual embeddings; cosine similarity > 0.82 clusters multi-view detections into persistent physical assets.
- [x] **3D Back-Projection & Spatial Medoid:** Unprojects 2D masks onto 3D Gaussian centroids; eliminates depth outliers via IQR filter; calculates noise-free centroid via geometric spatial medoid:
  `μ_medoid = argmin_x Σ ||x - y||`
- [x] **32 Calibrated POIs for 13th-Floor Complex:** Lifts 1–3, LV/Electrical Shaft doors, Tempered-Glass Squash Court, Emergency Refuge Area, South Balcony Door, Waste Receptacle, AC Diffusers, and Exit Signs.
- [x] **24 Calibrated POIs for Hostel Room:** Master Bed, Study Desk, Laptop, Ergonomic Chair, Bookshelves, Wardrobe, Ensuite Vanity Basin, Mirror, AC Unit, Suitcases.
- [x] **Real-Time Client Raycasting:** Three.js matrix unprojection raycasting on Gaussian clusters (0.05 ms query latency).
- [x] **Click-to-Fly HUD Navigation:** Smooth camera flight with cubic spline easing (`easeOutCubic(t) = 1 - (1 - t)³`) to optimal vantage stances (1.2 to 1.9 m offset, -15° pitch).

### 8. WebGL Client Performance & Multi-Scene Hot Swapper
- [x] **Off-Thread Radix Depth Sorting:** Dedicated Web Worker utilizing `SharedArrayBuffer` executing GPU-matched depth sorting in 4.2 to 7.8 ms, eliminating main-thread UI frame stutter.
- [x] **Dual-Scene Hot Swapper:** Instant switching between `[🏢 13th Floor]` and `[🛏️ Hostel Room (v3D)]` with automatic camera realignment, bounding box recalculation, and POI re-binding.
- [x] **High Frame Rate Sustained:** 120–144+ FPS on Hostel Room and 72–79 FPS on 13th-Floor on an RTX 4050 Laptop GPU (solid 60 FPS on integrated GPUs).

### 9. Formal Documentation & Competition Reports
- [x] **Technical Abstract (Round 2):** Strict 5-page specification matching exact IIT Bombay Techfest Round 1 PDF styling, typography, and sections with zero dollar signs.
- [x] **Technical Architecture Report:** In-depth engineering report covering the 9-step scratch-to-building flowchart, 7 operational sectors, collision math, and raycast algorithms.
- [x] **Reports Portal Hub:** Interactive web portal (`viewer/public/reports/index.html`) with one-click print-to-PDF buttons and raw Markdown downloads.

---

## 🏛️ Reconstructed Digital Twins & Master Video Assets

The repository contains two fully reconstructed, calibrated digital twin scenes captured with an **Apple iPhone 17 Pro Max**. The original, unedited master video assets are included:

| Scene Identifier | Description & Typology | Capture Settings & Master Video | Keyframes & Points | Splat Count & Payload | Calibrated POIs | Performance (RTX 4050) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`13th-floor`** | **Commercial 13th-Floor Complex** (16.50 m facility with corridors, 3-lift core, electrical/LV shafts, tempered-glass squash court, refuge zone, panoramic balcony) | **Apple ProRes 422 HQ 60 FPS CFR** (10-bit HLG, approximately 720 Mbps)<br>• `IMG_4099.MOV` (Shafts/Squash)<br>• `IMG_4100.MOV` (Lifts/Refuge) | 916 curated frames<br>42,881 sparse points<br>(0.651 px SfM error) | **1,200,000 splats**<br>**48.1 MB** (Morton KSPLAT) | **32 POIs**<br>(Lifts, Shafts, Glass Court, Refuge, Exit signs) | **72 – 79 FPS**<br>(Solid 60 FPS on iGPU) |
| **`custom-video-v3D`** | **Hostel Room Suite** (6.50 m multi-room student suite: study area, master bed, wardrobe, vanity, ensuite bath) | **4K UHD 120.0 FPS High-Speed CFR** (8.33 ms interval)<br>• `IMG_3363.MOV` (8,880 raw frames) | 370 curated frames<br>89,839 sparse points<br>(0.584 px SfM error) | **102,242 splats**<br>**24.3 MB** (`scene_superclean.ply`) | **24 POIs**<br>(Desk, Bed, Laptop, Chair, AC, Bookshelves) | **120 – 144+ FPS**<br>(Solid 60 FPS on iGPU) |

---

## 🛠️ Master Toolchain: What We Used For What

### 1. Navigation, Collision & Mini-Map Engine
| Component / Layer | Tool / Library Used | Technical Mechanism & Implementation |
| :--- | :--- | :--- |
| **4-Slice Vertical Voxel Carving** | **Recast / Detour** (`@recast-navigation/wasm`) + **SciPy 3D Grid** | Slices point cloud density across four height bands (0.05-0.30 m, 0.60-1.00 m, 1.10-1.50 m, 1.80-2.20 m) with 0.30 m wall buffer. |
| **Kinematic Sliding Capsule** | Custom `FirstPersonControls.js` (Three.js) | Vertical capsule (radius 0.30 m, height 1.70 m, eye level 1.55 m). Decoupled X/Z velocity solver removes normal blocked velocity: `v_slide = v - (v · n)n`. |
| **2D Rotating Radar Mini-Map** | **HTML5 Canvas 2D Context** (`viewer/src/minimap.js`) | Dynamic camera-up rotation `θ = atan2(-d_x, -d_z)`, rendering player cone, 4s decaying green trail, and blue route polyline. |
| **Dynamic A* Pathfinding** | Custom A* Search Engine (`viewer/src/navigation.js`) | Shortest obstacle-free route over 2D Voronoi corridor grid using Euclidean heuristic `h(n) = ||x_n - x_goal||` (0.15 ms query latency). |

### 2. Multi-Modal Semantic POI Engine
| Pipeline Stage | Tool / Library Used | Technical Mechanism & Implementation |
| :--- | :--- | :--- |
| **Zero-Shot Object Detection** | **YOLOv8m (Ultralytics)** | Multi-view class-aware bounding box detection over video keyframes at 0.45 confidence with Non-Maximum Suppression (NMS). |
| **Pixel-Accurate Masking** | **Segment Anything Model 2 (SAM 2, Meta AI)** | Generates boundary-accurate zero-shot binary pixel masks from YOLO bounding box prompts. |
| **Cross-View Feature Clustering** | **OpenAI CLIP ViT-B/32** | Evaluates 512-dim visual embeddings; cosine similarity > 0.82 clusters multi-view detections into persistent physical assets. |
| **3D Back-Projection & Medoid** | **NumPy & SciPy Spatial** (`cdist`) | Unprojects 2D masks onto 3D splats, prunes depth outliers via IQR filter, and computes spatial medoid `μ_medoid = argmin_x Σ ||x - y||`. |
| **HUD & Cubic Ease-Out Flight** | **Three.js Matrix Unprojection** (`poiManager.js`) | Click-to-fly HUD; camera glides to vantage stance (1.2 to 1.9 m offset, -15° pitch) using cubic spline easing (`easeOutCubic(t) = 1 - (1 - t)³`). |

### 3. Reconstruction & Optimization Engine
| Stage | Tool / Library Used | Function & Execution |
| :--- | :--- | :--- |
| **Video Ingestion & Curation** | **FFmpeg 9.0.2** + **OpenCV 4.10** | Lanczos 5.0 FPS extraction; Laplacian variance sharpness filter (`variance ≥ 120.0`); pedestrian frame purge. |
| **Structure-from-Motion** | **COLMAP 4.2.0 (CUDA SIFT)** | SIMPLE_RADIAL lens calibration; fixed-pose incremental tracking with Cauchy loss kernel locking base corridor gauge. |
| **Radiance Optimization** | **Brush 0.3.0 (CUDA / PyTorch)** | 15,000–30,000 steps with SuperClean scale regularization: `loss = 0.8 L1 + 0.2 D-SSIM + 5e-8 scale_penalty`. |
| **Binary Quantization** | **Node.js KSPLAT Engine** | Morton Z-order sorting; 16-bit centroids and 8-bit quantized quaternions (22.8x compression factor). |
| **Web Client Runtime** | **Three.js 0.169** + **Vite 5.4** | Instanced quad rasterization; off-thread Web Worker radix depth sorting (4.2 to 7.8 ms) via `SharedArrayBuffer`. |

---

## 🚀 Quick Start

### 1. Launch Web Viewer (Zero-Install Client)
```bash
# Clone the repository
git clone https://github.com/HotMochaaa/Splats.git
cd Splats/viewer

# Install dependencies
npm install

# Start local Vite development server
npm run dev
```

### 2. Live Client URLs
Once the server is running, access the interactive digital twins directly:
- **Commercial 13th-Floor Complex:** [http://localhost:5173/?scene=13th-floor](http://localhost:5173/?scene=13th-floor)
- **Hostel Room Suite:** [http://localhost:5173/?scene=custom-video-v3D](http://localhost:5173/?scene=custom-video-v3D)
- **Reports Portal Hub:** [http://localhost:5173/reports/index.html](http://localhost:5173/reports/index.html)

### 3. Viewer Keyboard & Mouse Controls
| Input | Action |
| :--- | :--- |
| **Click on Canvas** | Lock mouse cursor and enter First-Person Walk Mode |
| **W / A / S / D** | Forward / Left / Backward / Right horizontal walking |
| **Mouse Motion** | Free look camera orientation (pitch clamped to ±80°) |
| **Shift (Hold)** | Sprint boost (2.2x walking velocity) |
| **Tab** | Toggle between First-Person Walk Mode and Orbit Mode |
| **R** | Reset camera position to default scene entrance |
| **Click 3D Pin / HUD Item** | Smooth cubic ease-out camera flight to target POI & plot A* path |
| **Esc** | Release pointer lock |

---

## 📋 Technical Reports & Documentation

Print-to-PDF ready reports with exact **Round 1 PDF styling** (Arial 10pt, 1.45 line height, running headers/footers):

| Document | Direct Browser Link | Description |
| :--- | :--- | :--- |
| **Technical Abstract (Round 2)** | [`reports/PROJECT_CAPTURE_AND_RECONSTRUCTION_ABSTRACT.html`](http://localhost:5173/reports/PROJECT_CAPTURE_AND_RECONSTRUCTION_ABSTRACT.html) | Formal technical abstract following the exact 5-page specification with complete capture, geometry, mini-map, and POI data. |
| **Technical Architecture Report** | [`reports/NAMMASPACE_3DGS_SYSTEM_TECHNICAL_REPORT.html`](http://localhost:5173/reports/NAMMASPACE_3DGS_SYSTEM_TECHNICAL_REPORT.html) | Deep-dive engineering report covering the 9-step scratch-to-building flowchart, 7 operational sectors, collision math, and raycast algorithms. |
| **Reports Portal Hub** | [`reports/index.html`](http://localhost:5173/reports/index.html) | Central navigation portal with one-click print-to-PDF buttons and raw Markdown downloads. |

---

## 📂 Repository Layout

```
Nammaspace/
├── data/                                 # Video captures and reconstruction intermediates (gitignored)
│   ├── IMG_3363.MOV                      # Raw 4K 120 FPS Master Video (Hostel Room)
│   ├── IMG_4099.MOV                      # Raw ProRes 60 FPS Master Video (13th Floor Shafts/Squash)
│   └── IMG_4100.MOV                      # Raw ProRes 60 FPS Master Video (13th Floor Lifts/Refuge)
├── reconstruction/                       # Reconstruction pipeline
│   ├── preprocessing/                    # Video extraction, Lanczos resampling, blur filtering
│   ├── pipeline/                         # COLMAP fixed-pose SfM and Brush 3DGS training scripts
│   └── scripts/poi/                      # Automated YOLOv8m + SAM 2 + CLIP POI pipeline
├── viewer/                               # Zero-install Three.js WebGL client
│   ├── src/
│   │   ├── main.js                       # Viewer orchestrator, scene swapper, Web Worker depth sort
│   │   ├── FirstPersonControls.js        # Kinematic capsule collision solver (cylinder vs AABB)
│   │   ├── minimap.js                    # HTML5 Canvas 2D rotating camera-up radar with motion trail
│   │   ├── navigation.js                 # Dynamic A* corridor graph pathfinder
│   │   └── poiManager.js                 # Interactive 3D pin raycasting and cubic ease-out flight
│   ├── public/
│   │   ├── scenes/13th-floor/            # 13th-floor KSPLAT, NavMesh, and 32 calibrated POIs
│   │   ├── scenes/custom-video-v3D/      # Hostel room PLY/KSPLAT, NavMesh, and 24 room POIs
│   │   └── reports/                      # Standalone HTML reports with Round 1 styling
│   └── generate_reports.mjs              # Standalone script compiling markdown to print-ready HTML
└── README.md                             # Project documentation (this file)
```

---

## 📜 Open-Source Tools & Licences

| Component | Purpose | Version | Licence |
| :--- | :--- | :--- | :--- |
| **COLMAP** | Structure-from-Motion camera pose estimation | 4.2.0 | New BSD Licence |
| **Brush** | 3D Gaussian Splatting CUDA optimization engine | 0.3.0 | Apache 2.0 |
| **Three.js** | WebGL client 3D rendering and raycasting | 0.169.0 | MIT Licence |
| **@mkkellogg/gaussian-splats-3d** | Instanced Gaussian quad rasterization & KSPLAT | 0.4.7 | MIT Licence |
| **Recast / Detour** | NavMesh voxelization and A* pathfinding | 1.6.0 | Zlib Licence |
| **YOLOv8m (Ultralytics)** | Multi-view zero-shot object detection | 8.2.0 | AGPL-3.0 Licence |
| **SAM 2 (Meta AI)** | Pixel-level mask segmentation | 2.0 | Apache 2.0 |
| **CLIP ViT-B/32 (OpenAI)** | Cross-view visual embedding and re-identification | ViT-B/32 | MIT Licence |
| **FFmpeg** | Video stream decoding and Lanczos resampling | 9.0.2 | LGPL v2.1+ / GPL |
| **OpenCV** | Laplacian kernel image sharpness filtering | 4.10.0 | Apache 2.0 |
| **Vite** | Modern frontend client bundler and dev server | 5.4.21 | MIT Licence |

*Pipeline scripts, capture SOP, collision navmesh solver, 2D radar mini-map, WebGL viewer, and integration glue code are the team's original work.*
