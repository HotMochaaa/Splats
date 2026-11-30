import * as THREE from 'three';

const PILLAR_BOX_MIN_SIZE = 0.25;
const PILLAR_BOX_MAX_SIZE = 0.8;
const PILLAR_BOX_MAX_ASPECT_RATIO = 1.5;
const PILLAR_BOX_MIN_FILL_RATIO = 0.45;

const ROUTE_DIRECTIONS = [
  [-1, -1, Math.SQRT2], [0, -1, 1], [1, -1, Math.SQRT2],
  [-1, 0, 1], [1, 0, 1],
  [-1, 1, Math.SQRT2], [0, 1, 1], [1, 1, Math.SQRT2],
];

class MinPriorityQueue {
  constructor() {
    this.items = [];
  }

  push(index, priority) {
    const item = { index, priority };
    this.items.push(item);
    let child = this.items.length - 1;
    while (child > 0) {
      const parent = Math.floor((child - 1) / 2);
      if (this.items[parent].priority <= priority) break;
      this.items[child] = this.items[parent];
      child = parent;
    }
    this.items[child] = item;
  }

  pop() {
    if (!this.items.length) return null;
    const first = this.items[0];
    const last = this.items.pop();
    if (this.items.length) {
      let parent = 0;
      while (true) {
        const left = parent * 2 + 1;
        const right = left + 1;
        if (left >= this.items.length) break;
        const child = right < this.items.length
          && this.items[right].priority < this.items[left].priority ? right : left;
        if (this.items[child].priority >= last.priority) break;
        this.items[parent] = this.items[child];
        parent = child;
      }
      this.items[parent] = last;
    }
    return first;
  }
}

function findNearestWalkableCell(grid, worldX, worldZ, maxDistance) {
  const originX = Math.floor((worldX - grid.minX) / grid.cellSize);
  const originZ = Math.floor((worldZ - grid.minZ) / grid.cellSize);
  const radius = Math.ceil(maxDistance / grid.cellSize);
  let nearest = null;
  let nearestDistanceSq = maxDistance * maxDistance;

  for (let dz = -radius; dz <= radius; dz++) {
    for (let dx = -radius; dx <= radius; dx++) {
      const x = originX + dx;
      const z = originZ + dz;
      if (x < 0 || x >= grid.width || z < 0 || z >= grid.height || !grid.isWalkable(x, z)) continue;
      const centerX = grid.minX + (x + 0.5) * grid.cellSize;
      const centerZ = grid.minZ + (z + 0.5) * grid.cellSize;
      const distanceSq = (centerX - worldX) ** 2 + (centerZ - worldZ) ** 2;
      if (distanceSq <= nearestDistanceSq) {
        nearestDistanceSq = distanceSq;
        nearest = { x, z };
      }
    }
  }
  return nearest;
}

function findGridRoute(grid, startX, startZ, targetX, targetZ, targetRadius) {
  const start = findNearestWalkableCell(grid, startX, startZ, Math.max(grid.cellSize * 2, 0.75));
  const goal = findNearestWalkableCell(grid, targetX, targetZ, targetRadius);
  if (!start || !goal) return null;

  const total = grid.width * grid.height;
  const startIndex = start.z * grid.width + start.x;
  const goalIndex = goal.z * grid.width + goal.x;
  const distances = new Float64Array(total);
  distances.fill(Infinity);
  const parents = new Int32Array(total);
  parents.fill(-1);
  const closed = new Uint8Array(total);
  const open = new MinPriorityQueue();
  distances[startIndex] = 0;
  parents[startIndex] = startIndex;

  const heuristic = (x, z) => {
    const dx = Math.abs(goal.x - x);
    const dz = Math.abs(goal.z - z);
    return Math.max(dx, dz) + (Math.SQRT2 - 1) * Math.min(dx, dz);
  };
  const canWalk = (x, z) => x >= 0 && x < grid.width && z >= 0 && z < grid.height
    && grid.isWalkable(x, z);
  open.push(startIndex, heuristic(start.x, start.z));

  while (open.items.length) {
    const current = open.pop();
    if (closed[current.index]) continue;
    if (current.index === goalIndex) break;
    closed[current.index] = 1;
    const x = current.index % grid.width;
    const z = Math.floor(current.index / grid.width);

    for (const [dx, dz, stepCost] of ROUTE_DIRECTIONS) {
      const nextX = x + dx;
      const nextZ = z + dz;
      if (!canWalk(nextX, nextZ)) continue;
      if (dx !== 0 && dz !== 0 && (!canWalk(x + dx, z) || !canWalk(x, z + dz))) continue;
      const nextIndex = nextZ * grid.width + nextX;
      if (closed[nextIndex]) continue;
      const nextDistance = distances[current.index] + stepCost;
      if (nextDistance >= distances[nextIndex]) continue;
      distances[nextIndex] = nextDistance;
      parents[nextIndex] = current.index;
      open.push(nextIndex, nextDistance + heuristic(nextX, nextZ));
    }
  }

  if (parents[goalIndex] < 0) return null;
  const cells = [];
  for (let index = goalIndex; index !== startIndex; index = parents[index]) {
    if (index < 0 || parents[index] < 0) return null;
    cells.push({ x: index % grid.width, z: Math.floor(index / grid.width) });
  }
  cells.push(start);
  cells.reverse();

  const simplified = [cells[0]];
  for (let index = 1; index < cells.length - 1; index++) {
    const previous = cells[index - 1];
    const current = cells[index];
    const next = cells[index + 1];
    const incomingX = Math.sign(current.x - previous.x);
    const incomingZ = Math.sign(current.z - previous.z);
    const outgoingX = Math.sign(next.x - current.x);
    const outgoingZ = Math.sign(next.z - current.z);
    if (incomingX !== outgoingX || incomingZ !== outgoingZ) simplified.push(current);
  }
  if (cells.length > 1) simplified.push(cells[cells.length - 1]);

  return {
    points: simplified.map(({ x, z }) => [
      grid.minX + (x + 0.5) * grid.cellSize,
      grid.minZ + (z + 0.5) * grid.cellSize,
    ]),
    path: cells.map(({ x, z }) => [
      grid.minX + (x + 0.5) * grid.cellSize,
      grid.minZ + (z + 0.5) * grid.cellSize,
    ]),
    distance: distances[goalIndex] * grid.cellSize,
  };
}

function createRouteRibbonGeometry(waypoints, width) {
  const positions = [];
  const indices = [];
  const halfWidth = width / 2;

  for (let index = 1; index < waypoints.length; index++) {
    const start = waypoints[index - 1];
    const end = waypoints[index];
    const deltaX = end.x - start.x;
    const deltaZ = end.z - start.z;
    const length = Math.hypot(deltaX, deltaZ);
    if (length < 0.0001) continue;

    const sideX = deltaZ / length * halfWidth;
    const sideZ = -deltaX / length * halfWidth;
    const baseIndex = positions.length / 3;
    positions.push(
      start.x + sideX, start.y, start.z + sideZ,
      start.x - sideX, start.y, start.z - sideZ,
      end.x + sideX, end.y, end.z + sideZ,
      end.x - sideX, end.y, end.z - sideZ,
    );
    indices.push(baseIndex, baseIndex + 1, baseIndex + 2, baseIndex + 2, baseIndex + 1, baseIndex + 3);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  return geometry;
}

export class NavigationController {
  constructor(scene, camera, orbitControls, fpControls = null) {
    this.scene = scene;
    this.camera = camera;
    this.orbitControls = orbitControls;
    this.fpControls = fpControls;

    this.navData = null;
    this.activePath = null;
    this.pathLine = null;
    this.waypoints = [];
    this.isAutoWalking = false;
    this.autoWalkIndex = 0;
    this.autoWalkSpeed = 1.2;
    this.autoWalkAcceleration = 2.4;
    this.autoWalkDeceleration = 3.2;
    this.autoWalkTurnRate = 5;
    this.autoWalkCurrentSpeed = 0;
    this.autoWalkYaw = 0;
    this.autoWalkHeight = 0;
    this.autoWalkLookTarget = new THREE.Vector3();
    this.pulseTime = 0;
    this.minimap = null;
    this.activePOI = null;
    this.routePoints = [];
    this.guidanceIndex = 1;
    this.guidanceAdvanceRadius = 0.2;
    this.routeRenderY = 0.04;

    this.navGroup = new THREE.Group();
    this.navGroup.name = 'navigation-layer';
    this.scene.add(this.navGroup);

    this.guidanceGroup = new THREE.Group();
    this.guidanceGroup.name = 'navigation-guidance-arrow';
    this.guidanceGroup.visible = false;
    this.scene.add(this.guidanceGroup);
    this.guidanceArrow = new THREE.ArrowHelper(
      new THREE.Vector3(1, 0, 0),
      new THREE.Vector3(),
      0.8,
      0x2563eb,
      0.28,
      0.18,
    );
    this.guidanceGroup.add(this.guidanceArrow);

    this.debugGroup = new THREE.Group();
    this.debugGroup.name = 'debug-navmesh-layer';
    this.debugGroup.visible = false;
    this.scene.add(this.debugGroup);

    this.collisionGroup = new THREE.Group();
    this.collisionGroup.name = 'collision-boxes-layer';
    this.collisionGroup.visible = false;
    this.scene.add(this.collisionGroup);
    this.collisionBoxesBuilt = false;
    this.collisionMinY = 0;
    this.collisionMaxY = 3;

    this.initUI();
  }

  setCollisionBounds(bounds) {
    const minY = bounds?.min?.[1];
    const maxY = bounds?.max?.[1];
    if (Number.isFinite(minY) && Number.isFinite(maxY) && maxY > minY) {
      this.collisionMinY = minY;
      this.collisionMaxY = maxY;
    }
  }

  toggleDebugOverlay(enabled) {
    this.debugGroup.visible = enabled;
    console.log('[NavigationController] Debug Nav overlay:', enabled ? 'ENABLED' : 'DISABLED');
  }

  toggleCollisionBoxes(enabled) {
    if (enabled && !this.collisionBoxesBuilt && !this.buildCollisionBoxes()) return false;
    this.collisionGroup.visible = enabled;
    console.log('[NavigationController] Collision boxes:', enabled ? 'ENABLED' : 'DISABLED');
    return true;
  }

  buildCollisionBoxes() {
    const meta = this.navData?.metadata;
    const obstacles = this.navData?.obstacle_cells;
    const navGrid = this.fpControls?.navGrid;
    if (!meta || !Array.isArray(obstacles) || !navGrid) {
      console.warn('[NavigationController] Cannot build collision boxes: navmesh obstacle data is missing.');
      return false;
    }

    const { width, height, min_x: minX, min_z: minZ, cell_size: cellSize } = meta;
    const validGrid = Number.isInteger(width) && Number.isInteger(height)
      && navGrid.width === width && navGrid.height === height
      && navGrid.obstacleMask?.length === width * height
      && Number.isFinite(minX) && Number.isFinite(minZ)
      && Number.isFinite(cellSize) && cellSize > 0;
    if (!validGrid) {
      console.warn('[NavigationController] Cannot build collision boxes: navmesh grid is invalid.');
      return false;
    }

    const obstacleMask = new Uint8Array(width * height);
    for (const [worldX, worldZ] of obstacles) {
      const x = Math.floor((worldX - minX) / cellSize);
      const z = Math.floor((worldZ - minZ) / cellSize);
      if (x >= 0 && x < width && z >= 0 && z < height) {
        obstacleMask[z * width + x] = 1;
      }
    }

    const pillarBoxes = [];
    const visited = new Uint8Array(obstacleMask.length);
    for (let start = 0; start < obstacleMask.length; start++) {
      if (!obstacleMask[start] || visited[start]) continue;

      const queue = [start];
      visited[start] = 1;
      let minCellX = width;
      let minCellZ = height;
      let maxCellX = -1;
      let maxCellZ = -1;

      for (let cursor = 0; cursor < queue.length; cursor++) {
        const index = queue[cursor];
        const x = index % width;
        const z = Math.floor(index / width);
        minCellX = Math.min(minCellX, x);
        maxCellX = Math.max(maxCellX, x);
        minCellZ = Math.min(minCellZ, z);
        maxCellZ = Math.max(maxCellZ, z);

        for (let dz = -1; dz <= 1; dz++) {
          for (let dx = -1; dx <= 1; dx++) {
            const nextX = x + dx;
            const nextZ = z + dz;
            if (nextX < 0 || nextX >= width || nextZ < 0 || nextZ >= height) continue;
            const nextIndex = nextZ * width + nextX;
            if (obstacleMask[nextIndex] && !visited[nextIndex]) {
              visited[nextIndex] = 1;
              queue.push(nextIndex);
            }
          }
        }
      }

      const boxWidth = (maxCellX - minCellX + 1) * cellSize;
      const boxDepth = (maxCellZ - minCellZ + 1) * cellSize;
      const aspectRatio = Math.max(boxWidth, boxDepth) / Math.min(boxWidth, boxDepth);
      const fillRatio = queue.length / ((maxCellX - minCellX + 1) * (maxCellZ - minCellZ + 1));
      if (boxWidth < PILLAR_BOX_MIN_SIZE || boxDepth < PILLAR_BOX_MIN_SIZE
        || boxWidth > PILLAR_BOX_MAX_SIZE || boxDepth > PILLAR_BOX_MAX_SIZE
        || aspectRatio > PILLAR_BOX_MAX_ASPECT_RATIO || fillRatio < PILLAR_BOX_MIN_FILL_RATIO) {
        continue;
      }
      pillarBoxes.push({
        x0: minCellX,
        x1: maxCellX + 1,
        z0: minCellZ,
        z1: maxCellZ + 1,
      });
    }

    if (pillarBoxes.length === 0) {
      console.info('[NavigationController] No pillar-sized collision clusters found in navmesh obstacle data.');
      return false;
    }

    const boxHeight = this.collisionMaxY - this.collisionMinY;
    const centerY = (this.collisionMinY + this.collisionMaxY) / 2;
    const fillMaterial = new THREE.MeshBasicMaterial({
      color: 0x00c8ff,
      transparent: true,
      opacity: 0.4,
      depthWrite: false,
      depthTest: false,
      toneMapped: false,
    });
    const edgeMaterial = new THREE.MeshBasicMaterial({
      color: 0xffeb3b,
      transparent: true,
      depthWrite: false,
      depthTest: false,
      toneMapped: false,
    });
    const boxGeometry = new THREE.BoxGeometry(1, 1, 1);
    const boxes = new THREE.InstancedMesh(boxGeometry, fillMaterial, pillarBoxes.length);
    const instance = new THREE.Object3D();
    const edgeGeometry = new THREE.CylinderGeometry(0.02, 0.02, 1, 6);
    const edges = new THREE.InstancedMesh(edgeGeometry, edgeMaterial, pillarBoxes.length * 12);
    const edgeInstance = new THREE.Object3D();
    const edgeUp = new THREE.Vector3(0, 1, 0);
    const edgeStart = new THREE.Vector3();
    const edgeEnd = new THREE.Vector3();
    const edgeDirection = new THREE.Vector3();
    const collisionRadius = navGrid.collisionRadius;
    const edgePairs = [
      [0, 1], [1, 2], [2, 3], [3, 0],
      [4, 5], [5, 6], [6, 7], [7, 4],
      [0, 4], [1, 5], [2, 6], [3, 7],
    ];

    pillarBoxes.forEach((rectangle, index) => {
      const boxMinX = minX + rectangle.x0 * cellSize - collisionRadius;
      const boxMaxX = minX + rectangle.x1 * cellSize + collisionRadius;
      const boxMinZ = minZ + rectangle.z0 * cellSize - collisionRadius;
      const boxMaxZ = minZ + rectangle.z1 * cellSize + collisionRadius;
      const boxWidth = boxMaxX - boxMinX;
      const boxDepth = boxMaxZ - boxMinZ;
      instance.position.set((boxMinX + boxMaxX) / 2, centerY, (boxMinZ + boxMaxZ) / 2);
      instance.scale.set(boxWidth, boxHeight, boxDepth);
      instance.updateMatrix();
      boxes.setMatrixAt(index, instance.matrix);

      const corners = [
        [boxMinX, this.collisionMinY, boxMinZ],
        [boxMaxX, this.collisionMinY, boxMinZ],
        [boxMaxX, this.collisionMinY, boxMaxZ],
        [boxMinX, this.collisionMinY, boxMaxZ],
        [boxMinX, this.collisionMaxY, boxMinZ],
        [boxMaxX, this.collisionMaxY, boxMinZ],
        [boxMaxX, this.collisionMaxY, boxMaxZ],
        [boxMinX, this.collisionMaxY, boxMaxZ],
      ];
      edgePairs.forEach(([start, end], edgeIndex) => {
        edgeStart.fromArray(corners[start]);
        edgeEnd.fromArray(corners[end]);
        edgeDirection.subVectors(edgeEnd, edgeStart);
        const edgeLength = edgeDirection.length();
        edgeInstance.position.addVectors(edgeStart, edgeEnd).multiplyScalar(0.5);
        edgeInstance.quaternion.setFromUnitVectors(edgeUp, edgeDirection.normalize());
        edgeInstance.scale.set(1, edgeLength, 1);
        edgeInstance.updateMatrix();
        edges.setMatrixAt(index * edgePairs.length + edgeIndex, edgeInstance.matrix);
      });
    });

    boxes.instanceMatrix.needsUpdate = true;
    boxes.renderOrder = 999;
    edges.instanceMatrix.needsUpdate = true;
    edges.renderOrder = 1001;
    this.collisionGroup.add(boxes);
    this.collisionGroup.add(edges);

    this.collisionBoxesBuilt = true;
    console.log(`[NavigationController] Built ${pillarBoxes.length} pillar collision boxes from navmesh obstacles.`);
    return true;
  }

  buildDebugMeshes() {
    if (!this.navData || !this.navData.metadata) return;

    while (this.debugGroup.children.length > 0) {
      const c = this.debugGroup.children[0];
      if (c.geometry) c.geometry.dispose();
      if (c.material) c.material.dispose();
      this.debugGroup.remove(c);
    }

    const meta = this.navData.metadata;
    const cs = meta.cell_size;

    // 1. Level Ground Floor Plane Grid
    const floorWidth = meta.max_x - meta.min_x + 2.0;
    const floorDepth = meta.max_z - meta.min_z + 2.0;
    const centerX = (meta.min_x + meta.max_x) / 2.0;
    const centerZ = (meta.min_z + meta.max_z) / 2.0;

    const gridHelper = new THREE.GridHelper(Math.max(floorWidth, floorDepth), Math.round(Math.max(floorWidth, floorDepth) / 0.5), 0x06b6d4, 0x1e293b);
    gridHelper.position.set(centerX, 0.005, centerZ);
    this.debugGroup.add(gridHelper);

    // 2. Obstacles and Walkable cell visualization (InstancedMesh for fast 60fps rendering)
    const walkableCells = [];
    const grid = this.navData.grid_rle;

    if (grid) {
      const h = grid.length;
      const w = grid[0].length;

      for (let gz = 0; gz < h; gz++) {
        for (let gx = 0; gx < w; gx++) {
          const val = grid[gz][gx];
          const wx = meta.min_x + (gx + 0.5) * cs;
          const wz = meta.min_z + (gz + 0.5) * cs;
          if (val === 1) {
            walkableCells.push([wx, wz]);
          }
        }
      }
    }

    // 2. InstancedMesh for Walkable Green Tiles (translucent green quads at Y=0.02)
    if (walkableCells.length > 0) {
      const tileGeo = new THREE.PlaneGeometry(cs * 0.95, cs * 0.95);
      tileGeo.rotateX(-Math.PI / 2);
      const tileMat = new THREE.MeshBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.45, depthWrite: false, side: THREE.DoubleSide });
      const instMesh = new THREE.InstancedMesh(tileGeo, tileMat, walkableCells.length);
      const dummy = new THREE.Object3D();

      walkableCells.forEach((c, idx) => {
        dummy.position.set(c[0], 0.02, c[1]);
        dummy.updateMatrix();
        instMesh.setMatrixAt(idx, dummy.matrix);
      });
      instMesh.instanceMatrix.needsUpdate = true;
      this.debugGroup.add(instMesh);
    }

    // 3. InstancedMesh for Obstacle Cells (by source or unified)
    if (this.navData.sparse_only_cells || this.navData.splat_only_cells) {
      const addCategoryMesh = (cells, colorHex) => {
        if (!cells || cells.length === 0) return;
        const boxGeo = new THREE.BoxGeometry(cs * 0.92, 0.45, cs * 0.92);
        const boxMat = new THREE.MeshBasicMaterial({ color: colorHex, transparent: true, opacity: 0.60, depthWrite: false });
        const mesh = new THREE.InstancedMesh(boxGeo, boxMat, cells.length);
        const dummy = new THREE.Object3D();
        cells.forEach((c, idx) => {
          dummy.position.set(c[0], 0.25, c[1]);
          dummy.updateMatrix();
          mesh.setMatrixAt(idx, dummy.matrix);
        });
        mesh.instanceMatrix.needsUpdate = true;
        this.debugGroup.add(mesh);
      };
      addCategoryMesh(this.navData.sparse_only_cells, 0xf59e0b); // Amber: sparse-only
      addCategoryMesh(this.navData.splat_only_cells, 0xef4444);  // Red: splat-only
      addCategoryMesh(this.navData.both_cells, 0xa855f7);        // Purple: both
    } else {
      const obstacleCells = this.navData.obstacle_cells || [];
      if (obstacleCells.length > 0) {
        const boxGeo = new THREE.BoxGeometry(cs * 0.92, 0.5, cs * 0.92);
        const boxMat = new THREE.MeshBasicMaterial({ color: 0xef4444, transparent: true, opacity: 0.40, depthWrite: false });
        const obsMesh = new THREE.InstancedMesh(boxGeo, boxMat, obstacleCells.length);
        const dummy = new THREE.Object3D();

        obstacleCells.forEach((c, idx) => {
          dummy.position.set(c[0], 0.25, c[1]);
          dummy.updateMatrix();
          obsMesh.setMatrixAt(idx, dummy.matrix);
        });
        obsMesh.instanceMatrix.needsUpdate = true;
        this.debugGroup.add(obsMesh);
      }
    }

    // 3. Render all precomputed paths in the debug group as bright cyan ribbons
    if (this.navData.paths) {
      for (const [key, p] of Object.entries(this.navData.paths)) {
        if (!p.waypoints || p.waypoints.length < 2) continue;
        const pts = p.waypoints.map(w => new THREE.Vector3(w[0], 0.03, w[2]));
        const lineGeo = new THREE.BufferGeometry().setFromPoints(pts);
        const lineMat = new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.6, linewidth: 2 });
        this.debugGroup.add(new THREE.Line(lineGeo, lineMat));
      }
    }

    console.log(`[NavigationController] Built debug overlay: ${walkableCells.length} walkable navmesh tiles.`);
  }

  setControls(orbitControls, fpControls) {
    this.orbitControls = orbitControls;
    this.fpControls = fpControls;
    if (Number.isFinite(fpControls?.walkSpeed) && fpControls.walkSpeed > 0) {
      this.autoWalkSpeed = Math.min(fpControls.walkSpeed, 1.2);
    }
  }

  setMinimap(minimap) {
    this.minimap = minimap;
  }

  async loadNavMesh(sceneId) {
    try {
      const isDiag = typeof location !== 'undefined' && new URLSearchParams(location.search).has('diagnose');
      const url = isDiag ? `/scenes/${sceneId}/diagnostic_navmesh.json` : `/scenes/${sceneId}/navmesh.json`;
      const res = await fetch(url, { cache: 'no-store' });
      const contentType = res.headers.get('content-type') || '';
      if (!res.ok || !contentType.toLowerCase().includes('json')) {
        console.info(`[NavigationController] No NavMesh JSON available at ${url} (HTTP ${res.status}, ${contentType || 'unknown content type'}).`);
        return;
      }

      this.navData = await res.json();
      console.log(`[NavigationController] Loaded NavMesh for ${sceneId}:`, this.navData.metadata);
      this.buildDebugMeshes();
      if (typeof location !== 'undefined' && new URLSearchParams(location.search).has('debug_nav')) {
        this.toggleDebugOverlay(true);
      }
    } catch (e) {
      console.warn('[NavigationController] Failed loading navmesh:', e);
    }
  }

  initUI() {
    this.hudPill = document.createElement('div');
    this.hudPill.id = 'nav-hud-pill';
    this.hudPill.style.cssText = `
      position: fixed;
      bottom: 24px;
      left: 50%;
      transform: translateX(-50%);
      background: rgba(15, 23, 42, 0.92);
      border: 1px solid #38bdf8;
      border-radius: 9999px;
      padding: 8px 18px;
      color: #f8fafc;
      font-family: system-ui, sans-serif;
      font-size: 13px;
      font-weight: 500;
      display: none;
      align-items: center;
      gap: 12px;
      z-index: 30;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.5), 0 0 12px rgba(56, 189, 248, 0.35);
      backdrop-filter: blur(8px);
    `;

    this.hudPill.innerHTML = `
      <span style="display:inline-flex; align-items:center; gap:6px;">
        <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:#22c55e; box-shadow:0 0 8px #22c55e;"></span>
        <span id="nav-target-name">Navigating...</span>
      </span>
      <span style="color:#94a3b8;">|</span>
      <span id="nav-stats" style="color:#38bdf8; font-weight:600;">0.0 units · 0s</span>
      <button id="btn-auto-walk" style="
        background: #0284c7; border: none; color: #fff; padding: 4px 10px; border-radius: 6px;
        cursor: pointer; font-size: 12px; font-weight: 600; display: inline-flex; align-items: center; gap: 4px;
      ">🚶 Auto-Walk</button>
      <button id="btn-clear-nav" style="
        background: #334155; border: none; color: #cbd5e1; padding: 4px 8px; border-radius: 6px;
        cursor: pointer; font-size: 12px;
      ">✕</button>
    `;

    document.body.appendChild(this.hudPill);

    this.btnAutoWalk = this.hudPill.querySelector('#btn-auto-walk');
    this.btnClearNav = this.hudPill.querySelector('#btn-clear-nav');
    this.targetNameEl = this.hudPill.querySelector('#nav-target-name');
    this.statsEl = this.hudPill.querySelector('#nav-stats');

    this.btnAutoWalk.addEventListener('click', () => {
      this.toggleAutoWalk();
    });

    this.btnClearNav.addEventListener('click', () => {
      this.clearPath();
    });
  }

  navigateToPOI(poiItem) {
    this.activePOI = poiItem;
    const name = poiItem.label || poiItem.name || 'selected POI';
    const cameraPosition = this.camera.position;
    const navGrid = this.fpControls?.navGrid;
    const voxelGrid = this.fpControls?.voxelGrid;
    let grid = null;
    let renderY = 0.08;
    let allowAutoWalk = false;

    if (navGrid) {
      grid = {
        width: navGrid.width,
        height: navGrid.height,
        minX: navGrid.minX,
        minZ: navGrid.minZ,
        cellSize: navGrid.cellSize,
        isWalkable: (x, z) => navGrid.grid[z * navGrid.width + x] === 1,
      };
      allowAutoWalk = true;
    } else if (voxelGrid) {
      const { blocked, width, height, depth, minX, minY, minZ, cellSize } = voxelGrid;
      const blockedAtHeight = new Uint8Array(width * depth);
      const routeHalfHeight = Math.max(cellSize, 0.1);
      const minLayer = THREE.MathUtils.clamp(
        Math.floor((cameraPosition.y - routeHalfHeight - minY) / cellSize),
        0,
        height - 1,
      );
      const maxLayer = THREE.MathUtils.clamp(
        Math.floor((cameraPosition.y + routeHalfHeight - minY) / cellSize),
        0,
        height - 1,
      );
      for (let y = minLayer; y <= maxLayer; y++) {
        const layerStart = y * depth * width;
        for (let z = 0; z < depth; z++) {
          const rowStart = layerStart + z * width;
          const rowIndex = z * width;
          for (let x = 0; x < width; x++) {
            if (blocked[rowStart + x]) blockedAtHeight[rowIndex + x] = 1;
          }
        }
      }
      grid = {
        width,
        height: depth,
        minX,
        minZ,
        cellSize,
        isWalkable: (x, z) => blockedAtHeight[z * width + x] === 0,
      };
      renderY = Math.max(minY + Math.max(0.2, voxelGrid.collisionRadius + 0.08), this.collisionMinY + 0.1);
      allowAutoWalk = true;
    }

    if (!grid) {
      console.warn('[NavigationController] No collision grid is available for route planning.');
      this.showRouteFailure(name, 'No collision grid available');
      return false;
    }

    const targetPosition = poiItem.position;
    const targetSize = poiItem.size || [];
    const targetRadius = Math.min(3, Math.max(
      0.75,
      Number(targetSize[0]) / 2 || 0,
      Number(targetSize[2]) / 2 || 0,
    ) + 0.4);
    const route = findGridRoute(
      grid,
      cameraPosition.x,
      cameraPosition.z,
      targetPosition[0],
      targetPosition[2],
      targetRadius,
    );

    if (!route) {
      console.warn('[NavigationController] No collision-free route found for POI:', poiItem);
      this.showRouteFailure(name, 'No collision-free route');
      return false;
    }

    const routePoints = [[cameraPosition.x, cameraPosition.z], ...route.path];
    const displayPoints = [[cameraPosition.x, cameraPosition.z], ...route.points];
    const waypoints = displayPoints.map(([x, z]) => new THREE.Vector3(x, renderY, z));
    this.routePoints = routePoints;
    this.guidanceIndex = 1;
    this.guidanceAdvanceRadius = Math.max(grid.cellSize * 3, 0.2);
    this.routeRenderY = renderY;
    this.autoWalkHeight = cameraPosition.y;
    this.minimap?.setRoute(displayPoints, poiItem.id);
    this.renderFloorPath(waypoints, name, route.distance, allowAutoWalk);
    this.guidanceGroup.visible = true;
    this.updateGuidanceArrow();
    return true;
  }

  showRouteFailure(targetName, message) {
    this.clearPathVisuals();
    this.waypoints = [];
    this.routePoints = [];
    this.isAutoWalking = false;
    this.autoWalkCurrentSpeed = 0;
    this.guidanceGroup.visible = false;
    this.minimap?.setRoute([], this.activePOI?.id || null);
    this.targetNameEl.textContent = targetName;
    this.statsEl.textContent = message;
    this.btnAutoWalk.hidden = true;
    this.btnAutoWalk.style.display = 'none';
    this.hudPill.style.display = 'flex';
  }

  renderFloorPath(waypoints, targetName, distance, allowAutoWalk) {
    this.clearPathVisuals();
    this.waypoints = waypoints;

    const geometry = createRouteRibbonGeometry(waypoints, 0.12);

    this.pathLine = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color: 0x2563eb,
      transparent: true,
      opacity: 0.95,
      side: THREE.DoubleSide,
      depthWrite: false,
    }));
    this.navGroup.add(this.pathLine);

    // Add waypoint markers
    const markerGeo = new THREE.RingGeometry(0.08, 0.12, 20);
    markerGeo.rotateX(-Math.PI / 2);
    const markerMat = new THREE.MeshBasicMaterial({ color: 0x60a5fa, side: THREE.DoubleSide });

    waypoints.slice(1, -1).forEach(pt => {
      const ring = new THREE.Mesh(markerGeo, markerMat);
      ring.position.copy(pt);
      ring.position.y = this.routeRenderY + 0.01;
      this.navGroup.add(ring);
    });

    this.targetNameEl.textContent = targetName;
    this.statsEl.textContent = allowAutoWalk
      ? `${distance.toFixed(1)} units · ~${(distance / this.autoWalkSpeed).toFixed(0)}s walk`
      : `${distance.toFixed(1)} units · collision-aware route`;
    this.hudPill.style.display = 'flex';
    this.btnAutoWalk.hidden = !allowAutoWalk;
    this.btnAutoWalk.style.display = allowAutoWalk ? 'inline-flex' : 'none';
    this.isAutoWalking = false;
    this.autoWalkCurrentSpeed = 0;
    this.btnAutoWalk.textContent = '🚶 Auto-Walk';
  }

  updateGuidanceArrow() {
    if (this.routePoints.length < 2) {
      this.guidanceGroup.visible = false;
      return;
    }

    const cameraPosition = this.camera.position;
    while (this.guidanceIndex < this.routePoints.length - 1) {
      const [x, z] = this.routePoints[this.guidanceIndex];
      if (Math.hypot(x - cameraPosition.x, z - cameraPosition.z) > this.guidanceAdvanceRadius) break;
      this.guidanceIndex++;
    }

    if (this.guidanceIndex >= this.routePoints.length - 1) {
      this.guidanceGroup.visible = false;
      return;
    }

    const currentPoint = this.routePoints[this.guidanceIndex];
    const nextPoint = this.routePoints[this.guidanceIndex + 1];
    const direction = new THREE.Vector3(
      nextPoint[0] - currentPoint[0],
      0,
      nextPoint[1] - currentPoint[1],
    ).normalize();
    this.guidanceArrow.position.set(
      currentPoint[0],
      this.routeRenderY + 0.04,
      currentPoint[1],
    );
    this.guidanceArrow.setDirection(direction);
    this.guidanceArrow.setLength(0.8, 0.28, 0.18);
    this.guidanceGroup.visible = true;
  }

  toggleAutoWalk() {
    if (this.isAutoWalking) {
      this.isAutoWalking = false;
      this.autoWalkCurrentSpeed = 0;
      this.btnAutoWalk.textContent = '🚶 Auto-Walk';
    } else {
      if (this.waypoints.length < 2) return;
      this.isAutoWalking = true;
      this.autoWalkIndex = 0;
      this.autoWalkCurrentSpeed = 0;
      const forward = this.camera.getWorldDirection(new THREE.Vector3());
      forward.y = 0;
      if (forward.lengthSq() < 0.0001) forward.set(0, 0, -1);
      forward.normalize();
      this.autoWalkYaw = Math.atan2(-forward.x, -forward.z);
      this.btnAutoWalk.textContent = '⏸ Pause';
    }
  }

  clearPathVisuals() {
    while (this.navGroup.children.length > 0) {
      const child = this.navGroup.children[0];
      if (child.geometry) child.geometry.dispose();
      if (child.material) child.material.dispose();
      this.navGroup.remove(child);
    }
  }

  clearPath() {
    this.isAutoWalking = false;
    this.autoWalkCurrentSpeed = 0;
    this.activePOI = null;
    this.routePoints = [];
    this.clearPathVisuals();
    this.guidanceGroup.visible = false;
    this.hudPill.style.display = 'none';
    this.waypoints = [];
    this.minimap?.setRoute([], null);
  }

  update(dt) {
    this.pulseTime += dt;
    if (this.pathLine && this.pathLine.material) {
      this.pathLine.material.opacity = 0.75 + 0.25 * Math.sin(this.pulseTime * 4.0);
    }

    this.updateGuidanceArrow();

    if (this.isAutoWalking && this.waypoints.length > 1) {
      const curPos = this.camera.position;
      curPos.y = this.autoWalkHeight;
      let targetWp = this.waypoints[this.autoWalkIndex];
      let toTarget = targetWp ? new THREE.Vector3(targetWp.x - curPos.x, 0, targetWp.z - curPos.z) : null;
      let dist = toTarget?.length() || 0;
      while (targetWp && dist < 0.15) {
        this.autoWalkIndex++;
        if (this.autoWalkIndex >= this.waypoints.length) {
          this.isAutoWalking = false;
          this.autoWalkCurrentSpeed = 0;
          this.btnAutoWalk.textContent = '✅ Arrived';
          targetWp = null;
          break;
        }
        targetWp = this.waypoints[this.autoWalkIndex];
        toTarget.set(targetWp.x - curPos.x, 0, targetWp.z - curPos.z);
        dist = toTarget.length();
      }

      if (targetWp && dist > 0) {
        const desiredSpeed = Math.min(
          this.autoWalkSpeed,
          Math.sqrt(2 * this.autoWalkDeceleration * dist),
        );
        const speedChange = desiredSpeed - this.autoWalkCurrentSpeed;
        const speedLimit = (speedChange < 0 ? this.autoWalkDeceleration : this.autoWalkAcceleration) * dt;
        this.autoWalkCurrentSpeed += THREE.MathUtils.clamp(speedChange, -speedLimit, speedLimit);
        toTarget.normalize();
        const moveDistance = Math.min(this.autoWalkCurrentSpeed * dt, dist);
        if (this.fpControls) {
          this.fpControls.moveHorizontal(toTarget.x * moveDistance, toTarget.z * moveDistance);
        } else {
          curPos.addScaledVector(toTarget, moveDistance);
        }

        const desiredYaw = Math.atan2(-toTarget.x, -toTarget.z);
        const yawDelta = Math.atan2(
          Math.sin(desiredYaw - this.autoWalkYaw),
          Math.cos(desiredYaw - this.autoWalkYaw),
        );
        this.autoWalkYaw += yawDelta * (1 - Math.exp(-this.autoWalkTurnRate * dt));
        this.autoWalkLookTarget.set(
          curPos.x - Math.sin(this.autoWalkYaw) * 2,
          curPos.y,
          curPos.z - Math.cos(this.autoWalkYaw) * 2,
        );
        this.camera.lookAt(this.autoWalkLookTarget);
        if (this.orbitControls) {
          this.orbitControls.target.copy(this.autoWalkLookTarget);
        }
      }
    }
  }
}
