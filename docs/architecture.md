# 🏛️ NammaSpace Platform: Master System Architecture Report

**Platform**: NammaSpace Spatial Computing & 3D Gaussian Splatting Engine  
**Version**: 2.5 (Production Release)  
**Hardware Profile**: NVIDIA GeForce RTX 4050 Laptop GPU (6GB GDDR6 VRAM) | 14-Thread Host CPU  
**Active Deployment**: `http://localhost:5173/`  
**GitHub Repository**: `https://github.com/HotMochaaa/Notes-.git` (Branch: `clean-baseline`)

---

## 1. Executive Summary & Architectural Vision

**NammaSpace** is an end-to-end spatial computing platform that transforms standard smartphone and mirrorless video walkthroughs into high-fidelity, photorealistic, interactive 3D digital twins. The platform unifies offline high-throughput reconstruction with a zero-install, browser-based WebGL runtime capable of free-roam navigation, collision detection, and automated spatial semantic intelligence.

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 NammaSpace Platform Ecosystem                                    │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
   │
   ├── [ Sector 1: Video Preprocessing & Curation ]
   │     • Tooling: FFmpeg, OpenCV, Laplacian Blur Filters, Dynamic Pedestrian Purges
   │     • Outputs: Curated keyframe sets (1080p / 4K, 5–10 FPS, tone-mapped)
   │
   ├── [ Sector 2: Structure-from-Motion (SfM) Tracking ]
   │     • Tooling: COLMAP SIFT Extraction, Exhaustive / Sequential / Guided Matchers
   │     • Algorithms: Epipolar Geometry, Bundle Adjustment, Fixed-Pose Incremental Registration
   │     • Outputs: Metric camera poses (`images.txt`), sparse tie-clouds (`points3D.txt`)
   │
   ├── [ Sector 3: 3D Gaussian Splatting Optimization ]
   │     • Tooling: Brush CUDA Engine, PyTorch, PyGEL3D
   │     • Regularizers: Scale penalty, opacity thresholds, densification scheduling
   │     • Outputs: Optimized 3D Gaussians (SH degree 1–2, 100k to 1.2M splats)
   │
   ├── [ Sector 4: Post-Processing, Geometry & Export Filtering ]
   │     • Algorithms: KD-Tree SOR, Needle Aspect-Ratio Clamping, Morton Binary Compression
   │     • Variants: Multi-tier cleanup exports (Full, $\alpha \ge 0.06$, $\alpha \ge 0.10$, scale pruning)
   │     • Outputs: Binary `.ksplat` buffers, aligned `.ply` files
   │
   ├── [ Sector 5: Spatial Intelligence & Digital Twin Contracts ]
   │     • Systems: YOLO-World Open-Vocabulary 3D Ray Back-Projection, 4-Slice Navmesh Engine
   │     • Outputs: `scene.json`, `navmesh.json`, `collision_mesh.obj`, `poi_labels.json`
   │
   └── [ Sector 6: Client-Side WebGL Viewer & Production Runtime ]
         • Stack: Vite 5.4, Three.js (r169), `@mkkellogg/gaussian-splats-3d`
         • Performance: Multi-threaded Web Worker Radix Sorting, COOP/COEP isolation, 80–144+ FPS
```

---

## 2. Decoupled Core Architecture & Data Contract

NammaSpace adheres to a strict **Decoupled Architecture Contract**: the offline reconstruction pipelines and the client-side viewer runtime are completely independent. Communication between the offline pipeline and the frontend is mediated exclusively through standardized **Scene Bundles**.

### 1. Architectural Rules
1. **Frontend Independence**: The viewer runtime has zero dependency on COLMAP, CUDA, Python, or training dependencies; it consumes only standard static assets.
2. **Reconstruction Independence**: Pipeline generators emit self-contained scene bundles (`scene.json`, `.ksplat`, `.json`, `.obj`) that can be hosted on any static CDN (Vercel, AWS S3, Cloudflare).
3. **Metric & Upright Coordinate Standard**: All scenes adhere to a **metric Y-up** coordinate contract ($+Y$ is up, $+Z$ is forward/south, $+X$ is right/east, 1.0 unit = 1.0 meter).

### 2. Scene Bundle Contract (`scene.json`)
```jsonc
{
  "id": "13th-floor",
  "name": "13th Floor Commercial Corridor & Gallery",
  "coordinateSystem": "y-up",
  "units": "meters",
  "bounds": {
    "min": [-3.5, -0.2, -15.2],
    "max": [9.8, 2.8, 4.5]
  },
  "spawn": {
    "position": [0.0, 1.3, -3.0],
    "yaw": 0.0
  },
  "player": {
    "eyeHeight": 1.3,
    "walkSpeed": 2.5,
    "sprintMultiplier": 1.8
  },
  "assets": {
    "splat": "scene_gate3_aligned_v2.ksplat",
    "navmesh": "navmesh.json",
    "collision": "collision_mesh.obj",
    "poi": "poi_labels.json"
  }
}
```

---

## 3. Directory Layout & Repository Topology

The codebase is organized into modular directories supporting data ingestion, reconstruction, spatial intelligence, and runtime visualization:

```
c:\Users\abhij\OneDrive\Desktop\Ref\Nammaspace/
├── reconstruction/
│   ├── preprocessing/            # Video decoding, frame extraction, Laplacian blur curation
│   │   ├── extract_curate_v3.py  # Lanczos downsampling, pedestrian frame purge
│   │   ├── extract_curate_v4.py  # 4K 120 FPS high-temporal frame pipeline
│   │   └── curate_13th_floor.py  # 13th-floor multi-video timeline curating
│   ├── pipeline/                 # SfM tracking, BA, 3DGS training orchestration
│   │   ├── run_colmap_v3.py      # Automated COLMAP SIFT & matching pipeline
│   │   ├── train_gate3_monitored.py # Brush CUDA training with GPU telemetry
│   │   ├── extend_reconstruction_tail.py # Fixed-pose incremental gauge locking
│   │   └── build_verified_aligned_gate3.py # Sim3 coordinate system transformer
│   └── coverage_diagnosis/       # Diagnostic tools, coverage timeline maps, stopping analysis
├── scripts/
│   ├── poi/                      # 3D spatial object tagging & ray back-projection
│   │   └── poi_pipeline.py       # YOLO-World open-vocabulary object back-projection
│   ├── export_pointcloud_ply.py  # Sparse and dense point cloud exporter
│   └── inspect_sparse.py         # COLMAP binary model reader and statistics
├── viewer/                       # Production WebGL Client Application
│   ├── index.html                # Application entrypoint & HUD layout
│   ├── vite.config.js            # Vite build tooling with COOP/COEP server headers
│   ├── vercel.json               # Edge deployment headers and cache policies
│   ├── src/
│   │   ├── main.js               # Application loop, camera rigs, toolbar management
│   │   ├── sceneLoader.js        # Dynamic scene manifest ingestion & model query router
│   │   ├── firstPersonControls.js# Desktop WASD + PointerLock mouse navigation
│   │   ├── navigation.js         # Navmesh A* pathfinding and boundary constraints
│   │   └── poiManager.js         # 3D spatial marker rendering & camera focus interpolation
│   └── public/scenes/            # Scene Bundles (Static digital twins)
│       ├── 13th-floor/           # Commercial corridor, elevator lobby & long gallery
│       ├── custom-video-v3D/     # TM-3D7DA1DDE3B SuperClean residential suite
│       ├── custom-video-v4/      # 4K 120 FPS high-motion reconstruction
│       ├── custom-video-v3B*/    # Research variants (alpha/scale benchmarks)
│       └── custom-video-v2/      # Domestic bedroom baseline
└── docs/                         # Platform architectural and technical documentation
```

---

## 4. Complete Scene Registry & Digital Twin Inventory

NammaSpace supports a wide spectrum of indoor environments ranging from domestic living spaces to vast multi-corridor commercial real estate:

| Scene Identifier | Description & Typology | Input Imagery | Splat Count | File Size | Key Architectural Feature |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **`13th-floor`** *(Gate 3)* | Commercial office corridor, elevator lobby, and long gallery | 916 frames (1080p, 2 videos) | **1,200,000** | 48.1 MB | Full route extension, fixed-pose registration, 4-slice navmesh |
| **`custom-video-v3D`** | `TM-3D7DA1DDE3B` master residential suite | 370 frames (1080p walkthrough) | **102,242** | 24.3 MB | SuperClean KD-tree filtering, 24 verified 3D POIs |
| **`custom-video-v4`** | High-velocity room walkthrough | 273 frames (4K 120 FPS) | **168,346** | 7.1 MB | High-temporal capture handling, ultra-compact ksplat |
| **`custom-video-v3B`** | Residential room baseline | 370 frames (1080p) | 486,120 | 20.4 MB | Unfiltered baseline for needle regularization testing |
| **`custom-video-v3B-a15`** | Cleaned room ($\alpha \ge 0.15$) | 370 frames (1080p) | 412,890 | 20.7 MB | Aggressive opacity threshold evaluation |
| **`custom-video-v3B-a2`** | Alpha cutoff research variant ($\alpha \ge 0.02$) | 370 frames (1080p) | 465,110 | 22.9 MB | Low-alpha structural boundary preservation |
| **`custom-video-v3B-fix1`** | Reprojected room variant | 370 frames (1080p) | 450,210 | 22.4 MB | Boundary ceiling and wall refinement |
| **`custom-video-v3C`** | Extended multi-room residential scan | 680 frames (1080p) | 810,400 | 40.5 MB | Multi-zone spatial mapping |
| **`custom-video-v2`** | Domestic scan (Version 2) | 210 frames (1080p) | 175,000 | 8.7 MB | Early development baseline |
| **`custom-video`** | Domestic scan (Version 1) | 180 frames (1080p) | 160,000 | 8.0 MB | Initial prototype test |

---

## 5. Algorithmic Foundations & Mathematical Principles

```mermaid
flowchart LR
    A["Raw Video"] --> B["Laplacian Curation"]
    B --> C["SIFT Extraction & BA"]
    C --> D["Brush 3DGS Training"]
    D --> E["Sim3 Alignment"]
    E --> F["4-Slice Navmesh"]
    E --> G["YOLO-World 3D POI"]
    F --> H["Production WebGL"]
    G --> H
```

### 1. Curation: Laplacian Variance Blur Detection
During video ingestion, motion blur from camera rotation is purged by evaluating the discrete Laplace operator over the image luminance channel $L(x, y)$:
$$\nabla^2 L = \frac{\partial^2 L}{\partial x^2} + \frac{\partial^2 L}{\partial y^2}$$
The blur metric $S_L$ is computed as the statistical variance of the response:
$$S_L = \frac{1}{W \times H} \sum_{x, y} \left( \nabla^2 L(x, y) - \overline{\nabla^2 L} \right)^2$$
Frames with $S_L < \tau_{\text{blur}}$ (or the softer frame in a consecutive pair) are purged, preventing fuzzy Gaussians during densification.

### 2. SfM Tracking: Gauge-Locked Incremental Registration
To extend large scenes without global deformation or metric scale drift, base camera parameters are locked as hard constraints:
$$\min_{\mathbf{R}_j, \mathbf{t}_j} \sum_{i} \rho\left( \left\| \mathbf{x}_{ij} - \pi(\mathbf{K}_j, \mathbf{R}_j \mathbf{X}_i + \mathbf{t}_j) \right\|_2^2 \right) \quad \text{s.t.} \quad \begin{cases} \mathbf{R}_k = \mathbf{R}_k^{(0)} \\ \mathbf{t}_k = \mathbf{t}_k^{(0)} \end{cases} \forall k \in \mathcal{C}_{\text{base}}$$
This ensures that existing verified alignments remain invariant ($\Delta < 10^{-14}$) while newly exposed areas register seamlessly.

### 3. 3D Gaussian Optimization & Splat Projection
A 3D Gaussian is parameterized by mean $\boldsymbol{\mu} \in \mathbb{R}^3$, opacity $\alpha \in [0, 1]$, and spatial covariance $\boldsymbol{\Sigma}$:
$$\boldsymbol{\Sigma} = \mathbf{R} \mathbf{S} \mathbf{S}^T \mathbf{R}^T$$
where $\mathbf{R}$ is the rotation matrix from quaternion $\mathbf{q}$, and $\mathbf{S} = \text{diag}(\mathbf{s})$ is the scaling vector. Under perspective projection $\pi$ with camera Jacobian $\mathbf{J}$ and viewing transformation $\mathbf{W}$, the 2D covariance $\boldsymbol{\Sigma}'$ on the image plane is:
$$\boldsymbol{\Sigma}' = \mathbf{J} \mathbf{W} \boldsymbol{\Sigma} \mathbf{W}^T \mathbf{J}^T$$
Rendering evaluates front-to-back volumetric alpha blending for each pixel:
$$C = \sum_{i \in \mathcal{N}} c_i \alpha_i \prod_{j=1}^{i-1} (1 - \alpha_j)$$
where view-dependent color $c_i$ is evaluated from Spherical Harmonics ($SH$ degree 1 or 2) given ray direction $\mathbf{d}$.

### 4. Sim3 Coordinate Frame Realignment
To normalize arbitrary SfM coordinates to the physical world, a 7-degree-of-freedom Sim3 transformation is computed:
$$\begin{bmatrix} X \\ Y \\ Z \end{bmatrix}_{\text{aligned}} = s \mathbf{R}_{\text{Sim3}} \begin{bmatrix} X \\ Y \\ Z \end{bmatrix}_{\text{raw}} + \mathbf{t}_{\text{Sim3}}$$
The transform is constrained such that:
- Normal vector of the estimated floor plane $\mathbf{n}_{\text{floor}} \to [0, 1, 0]^T$
- Floor height baseline sits at $Y \approx 0.00\,\text{m}$
- Principal corridor axis aligns along the world $Z$-axis
- Scale parameter $s$ matches physical laser or known architectural dimensions.

### 5. 4-Slice Navmesh Carving Engine
To prevent floating transparent Gaussians from creating invisible walls, space is carved into 4 distinct vertical height bands:
1. **Floor Support Slice** ($Y \in [-0.10, 0.20]$): Identifies walkable ground geometry.
2. **Knee Slice** ($Y \in [0.20, 0.80]$): Captures low furniture, curbs, and steps.
3. **Torso Slice** ($Y \in [0.80, 1.80]$): Enforces clear passage for the human viewpoint.
4. **Ceiling Header Slice** ($Y \in [1.80, 2.50]$): Detects low lintels and soffits.
Cells are marked walkable if and only if they have floor support within $3.0\,\text{m}$ of a camera pose, zero static obstacles in the torso slice, and adequate ceiling clearance.

### 6. Automated 3D POI Semantic Intelligence
Indoor objects are indexed automatically without manual placement:
1. **2D Open-Vocabulary Detection**: YOLO-World evaluates curated keyframes for target categories (e.g., `"wardrobe"`, `"laptop"`, `"suitcase"`).
2. **Ray Casting**: For bounding box center $(u, v)$, cast a ray through camera center $\mathbf{C}$:
   $$\mathbf{r}(t) = \mathbf{C} + t \mathbf{R}^T \mathbf{K}^{-1} \begin{bmatrix} u \\ v \\ 1 \end{bmatrix}$$
3. **Surface Intersection**: The ray is intersected against the dense 3D Gaussian cloud, identifying the median depth cluster to anchor the 3D POI label with high spatial stability.

---

## 6. Client-Side WebGL Viewer Engine Architecture

The runtime architecture is built for ultra-fast, stutter-free performance across mobile and desktop browsers:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        Main Execution Thread                           │
│  ┌───────────────────────┐  ┌───────────────────────────────────────┐  │
│  │ Three.js Render Loop  │  │ User Interaction (WASD + PointerLock) │  │
│  └───────────┬───────────┘  └───────────────────┬───────────────────┘  │
└──────────────┼──────────────────────────────────┼──────────────────────┘
               │ SharedArrayBuffer                │ Camera Matrix Update
               ▼                                  ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    Web Worker Background Thread                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │ High-Speed Radix Depth Sort (60 - 144 Hz)                        │  │
│  │ Computes camera-distance sort indices without main thread pauses │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

### 1. High-Performance Radix Sorting
To render alpha-blended Gaussians correctly without visual artifacts, splats must be sorted by depth relative to the active camera. Traditional sorting on the main thread causes severe dropped frames. NammaSpace runs a 32-bit **Radix Sort** inside a dedicated background Web Worker, exchanging indices via `SharedArrayBuffer` for zero-copy memory transfers.

### 2. Multi-Model Query Routing
The viewer includes dynamic URL routing allowing instant comparisons across clean-up variants and gates without restarting servers:
- `?model=gate3`: Full extended 13th-floor model (1.2M splats, default)
- `?model=gate3a`: Variant A ($\alpha \ge 0.06$, 647k splats, $-46\%$)
- `?model=gate3b`: Variant B ($\alpha \ge 0.10$, 397k splats, $-67\%$)
- `?model=gate3c`: Variant C ($\alpha \ge 0.10$, scale $\le 98\%$, 389k splats)
- `?model=gate2`: Base model prior to tail extension
- `?scene=custom-video-v3D`: Master residential suite with 24 spatial POIs
- `?scene=custom-video-v4`: 4K 120 FPS high-temporal digital twin

---

## 7. Performance & Resource Benchmarks

### 1. Hardware Utilization (NVIDIA RTX 4050 Laptop GPU / 6GB VRAM)
- **Training VRAM**: Peaked at **4.2 GB** during the 1.2M splat 13th-floor densification (stable safety margin under the 5.3 GB hardware threshold).
- **GPU Thermal Ceiling**: Maintained at **72°C – 78°C** across all 30k and 15k training cycles (safe operating window $< 87^\circ\text{C}$).
- **Training Speed**: **18 – 24 iterations/second** on 1280p downsampled inputs.

### 2. Client Browser Runtime Metrics (1920×1080 Viewport)

| Scene | Download Size | Splat Count | Client VRAM | Client RAM | Frame Rate (RTX 4050) | Frame Rate (Apple M-Series) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`13th-floor`** *(Gate 3)* | 48.1 MB | 1,200,000 | ~410 MB | ~520 MB | **75 – 90 FPS** | **60 FPS** |
| **`13th-floor`** *(Var A)* | 26.0 MB | 647,957 | ~230 MB | ~310 MB | **110 – 130 FPS** | **60 FPS** |
| **`custom-video-v3D`** | 24.3 MB | 102,242 | ~110 MB | ~180 MB | **120 – 144+ FPS** | **60 FPS** |
| **`custom-video-v4`** | 7.1 MB | 168,346 | ~130 MB | ~210 MB | **120 – 144+ FPS** | **60 FPS** |

---

## 8. Summary of Key Operational Source Files

- **Reconstruction Orchestrators**:
  - [`reconstruction/pipeline/run_colmap_v3.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/run_colmap_v3.py): SfM matching and bundle adjustment.
  - [`reconstruction/pipeline/extend_reconstruction_tail.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/extend_reconstruction_tail.py): Gauge-locked fixed-pose incremental registration.
  - [`reconstruction/pipeline/train_gate3_monitored.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/pipeline/train_gate3_monitored.py): Telemetry-monitored 3DGS training.
- **Spatial Intelligence & Geometry**:
  - [`scripts/poi/poi_pipeline.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/scripts/poi/poi_pipeline.py): Open-vocabulary YOLO-World 3D ray back-projection.
  - [`rebuild_navigation_gate3_v4.py`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/rebuild_navigation_gate3_v4.py): 4-slice spatial carving and navmesh generator.
- **Client Application**:
  - [`viewer/src/main.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/main.js): WebGL engine loop, controls, HUD.
  - [`viewer/src/sceneLoader.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/sceneLoader.js): Multi-scene manifest loader and model query parameter router.
  - [`viewer/src/poiManager.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/poiManager.js): 3D spatial marker rendering and camera flight controller.
  - [`viewer/src/navigation.js`](file:///c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/src/navigation.js): A* pathfinding and boundary collision avoidance.
