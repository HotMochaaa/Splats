# NammaSpace — Interactive Spatial Digital Twin

Turn smartphone captures of indoor spaces into interactive **3D digital twins**
that can be explored from a desktop browser. The viewer now includes Round 2
navigation features such as points of interest, collision-aware routes, and
collision-checked Auto-Walk.

> **Progress:** The Round 1 reconstruction and free-roam milestones (M0–M7) are
> complete. Round 2 navigation features listed below are implemented for the
> 13th Floor Gate 3 and v3D SuperClean scenes. Search, AR, and holographic
> visualization are not currently part of the viewer.

## Pipeline

```
📱 smartphone capture → reconstruction → scene bundle (digital twin) → 🌐 web viewer → 🖥️ desktop free-roaming
```

The **scene bundle** (`scene.json` + assets) is the only contract between the
reconstruction pipeline and the viewer. The viewer never needs to know how the
geometry was produced.

## Repository layout

| Path | Purpose |
|------|---------|
| `viewer/` | Vite + Three.js viewer with free-roaming, minimaps, POIs, and navigation |
| `reconstruction/` | Capture → 3D pipeline: `preprocessing/`, `pipeline/`, `scripts/`, `config/` |
| `data/` | `raw/` captures and `processed/` intermediates (gitignored) |
| `output/scenes/<id>/` | Reconstructed scene bundles (`scene.json`, mesh/splat/cloud/cameras) |
| `docs/` | `capture-sop.md`, `reconstruction.md`, `architecture.md` |
| `scripts/` | End-to-end orchestration |

## Quick start (viewer)

```bash
cd viewer
npm install
npm run dev
```

Open the printed URL, click to enter, and walk around with **WASD + mouse**
(`Shift` sprint, `R` reset, `Esc` release mouse).

## Progress so far

- **13th Floor:** Gate 3 reconstruction, navmesh-based movement collision, and
  optional pillar collision-box visualization.
- **v3D SuperClean:** voxel-based collision data used by first-person movement
  and Auto-Walk.
- **Minimaps:** camera-oriented maps show the player, POIs, selected routes, and
  a movement trail that fades after a few seconds.
- **POI navigation:** selectable POIs, collision-aware routes, a blue ground
  trail, and a direction arrow that advances along the selected route.
- **Auto-Walk:** smooth acceleration and turning while following routes and
  respecting collision checks.
- **13th Floor POIs:** labels and positions supplied by the user; the fire
  extinguishers are separate entries.
- **Scene selector:** Gate 1 and Gate 2 options and loader support were removed;
  their source assets remain in the repository.

## Milestones

### Round 1 — reconstruction and viewer foundation

- **M0** Repo analysis and scaffold ✅
- **M1** Minimal desktop free-roam viewer ✅
- **M2** Real smartphone-derived reconstruction ✅
- **M3** First-person roaming, floor follow, bounds, and collision ✅
- **M4** Capture-to-scene pipeline with local COLMAP and 3D Gaussian Splatting ✅
- **M5** Compression and viewer performance improvements ✅
- **M6** Reproducibility on a clean machine ✅
- **M7** Demo recording ✅

### Round 2 — spatial navigation

- **R2-M1** Camera-oriented minimaps across scenes ✅
- **R2-M2** Navmesh validation and collision-aware 13th Floor movement ✅
- **R2-M3** Procedural voxel collision for v3D SuperClean ✅
- **R2-M4** Collision-box debug view and more forgiving collision clearance ✅
- **R2-M5** Collapsible POI list and user-positioned 13th Floor POIs ✅
- **R2-M6** POI markers and collision-aware route planning ✅
- **R2-M7** Stable map routes, blue ground trail, and direction arrow ✅
- **R2-M8** Fading minimap movement trail and smooth Auto-Walk ✅
- **R2-M9** Remove Gate 1/2 from the viewer while retaining their assets ✅

## Reconstruction direction

COLMAP provides the shared substrate (camera poses + sparse cloud + coordinate
system). **3D Gaussian Splatting** is the primary visual twin. Navigation uses
the scene's navmesh or voxel collision data, depending on the scene. See
`docs/reconstruction.md`.

## License / originality

Solution is original work. Open-source tools are used under their licenses and
credited in `docs/reconstruction.md`.
