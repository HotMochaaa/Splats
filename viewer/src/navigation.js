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

  // String-pulling line-of-sight smoothing to remove 5cm grid staircases
  const hasLineOfSight = (a, b) => {
    const dx = b.x - a.x;
    const dz = b.z - a.z;
    const steps = Math.ceil(Math.hypot(dx, dz) * 3);
    if (steps <= 1) return true;
    for (let s = 1; s < steps; s++) {
      const t = s / steps;
      const fx = a.x + dx * t;
      const fz = a.z + dz * t;
      const cx = Math.round(fx);
      const cz = Math.round(fz);
      if (!canWalk(cx, cz)) return false;
      // Prevent grazing obstacle corners diagonally
      const ix = Math.floor(fx + 0.5);
      const iz = Math.floor(fz + 0.5);
      if (!canWalk(ix, cz) || !canWalk(cx, iz)) return false;
    }
    return true;
  };

  const pulled = [cells[0]];
  let anchorIdx = 0;
  while (anchorIdx < cells.length - 1) {
    let farthest = anchorIdx + 1;
    for (let probe = cells.length - 1; probe > anchorIdx + 1; probe--) {
      if (hasLineOfSight(cells[anchorIdx], cells[probe])) {
        farthest = probe;
        break;
      }
    }
    pulled.push(cells[farthest]);
    anchorIdx = farthest;
  }

  // Subdivide pulled segments gently (every ~0.35m) for smooth lookahead & progress tracking
  const densePath = [];
  const toWorld = ({ x, z }) => [
    grid.minX + (x + 0.5) * grid.cellSize,
    grid.minZ + (z + 0.5) * grid.cellSize,
  ];
  const pulledWorld = pulled.map(toWorld);
  let smoothedDist = 0;
  for (let i = 0; i < pulledWorld.length; i++) {
    const curr = pulledWorld[i];
    if (i === 0) {
      densePath.push(curr);
      continue;
    }
    const prev = pulledWorld[i - 1];
    const segLen = Math.hypot(curr[0] - prev[0], curr[1] - prev[1]);
    smoothedDist += segLen;
    const subSteps = Math.max(1, Math.ceil(segLen / 0.35));
    for (let s = 1; s <= subSteps; s++) {
      const t = s / subSteps;
      densePath.push([
        prev[0] + (curr[0] - prev[0]) * t,
        prev[1] + (curr[1] - prev[1]) * t,
      ]);
    }
  }

  return {
    points: pulledWorld,
    path: densePath,
    distance: smoothedDist > 0 ? smoothedDist : distances[goalIndex] * grid.cellSize,
  };
}

function createRouteRibbonGeometry(waypoints, width) {
  const clean = [];
  for (const pt of waypoints) {
    if (!clean.length) {
      clean.push(pt);
    } else {
      const prev = clean[clean.length - 1];
      if (Math.hypot(pt.x - prev.x, pt.z - prev.z) > 0.01) clean.push(pt);
    }
  }
  const geometry = new THREE.BufferGeometry();
  if (clean.length < 2) {
    geometry.setAttribute('position', new THREE.Float32BufferAttribute([], 3));
    return geometry;
  }

  const positions = [];
  const indices = [];
  const halfWidth = width / 2;

  for (let i = 0; i < clean.length; i++) {
    const p = clean[i];
    let dirX = 0;
    let dirZ = 0;
    if (i === 0) {
      dirX = clean[1].x - p.x;
      dirZ = clean[1].z - p.z;
    } else if (i === clean.length - 1) {
      dirX = p.x - clean[i - 1].x;
      dirZ = p.z - clean[i - 1].z;
    } else {
      const aX = p.x - clean[i - 1].x;
      const aZ = p.z - clean[i - 1].z;
      const aLen = Math.hypot(aX, aZ) || 1;
      const bX = clean[i + 1].x - p.x;
      const bZ = clean[i + 1].z - p.z;
      const bLen = Math.hypot(bX, bZ) || 1;
      dirX = aX / aLen + bX / bLen;
      dirZ = aZ / aLen + bZ / bLen;
      if (Math.hypot(dirX, dirZ) < 0.001) {
        dirX = bX / bLen;
        dirZ = bZ / bLen;
      }
    }
    const len = Math.hypot(dirX, dirZ) || 1;
    const tx = dirX / len;
    const tz = dirZ / len;
    let nx = tz;
    let nz = -tx;
    let miterScale = halfWidth;

    if (i > 0 && i < clean.length - 1) {
      const segX = clean[i + 1].x - p.x;
      const segZ = clean[i + 1].z - p.z;
      const segLen = Math.hypot(segX, segZ) || 1;
      const sNx = segZ / segLen;
      const sNz = -segX / segLen;
      const dot = Math.max(0.55, nx * sNx + nz * sNz);
      miterScale = Math.min(halfWidth * 1.5, halfWidth / dot);
    }

    positions.push(
      p.x + nx * miterScale, p.y, p.z + nz * miterScale,
      p.x - nx * miterScale, p.y, p.z - nz * miterScale,
    );
    if (i > 0) {
      const base = (i - 1) * 2;
      indices.push(base, base + 1, base + 2, base + 2, base + 1, base + 3);
    }
  }

  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  return geometry;
}

function createChevronGeometry(width = 0.28, length = 0.22, thickness = 0.07) {
  const shape = new THREE.Shape();
  const halfW = width / 2;
  shape.moveTo(0, length * 0.55);
  shape.lineTo(halfW, -length * 0.45);
  shape.lineTo(halfW - thickness, -length * 0.45);
  shape.lineTo(0, length * 0.55 - thickness * 1.25);
  shape.lineTo(-(halfW - thickness), -length * 0.45);
  shape.lineTo(-halfW, -length * 0.45);
  shape.closePath();

  const geometry = new THREE.ShapeGeometry(shape);
  geometry.rotateX(Math.PI / 2);
  return geometry;
}

function createFloatingArrowGroup() {
  const group = new THREE.Group();
  const shaftGeo = new THREE.BoxGeometry(0.11, 0.04, 0.28);
  shaftGeo.translate(0, 0, 0.02);
  const headShape = new THREE.Shape();
  headShape.moveTo(0, 0.24);
  headShape.lineTo(0.18, -0.06);
  headShape.lineTo(-0.18, -0.06);
  headShape.closePath();
  const headGeo = new THREE.ExtrudeGeometry(headShape, { depth: 0.04, bevelEnabled: false });
  headGeo.rotateX(Math.PI / 2);
  headGeo.translate(0, 0.02, 0.22);

  const mat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.92,
    depthTest: false,
    toneMapped: false,
  });
  const outlineMat = new THREE.MeshBasicMaterial({
    color: 0xe0f2fe,
    wireframe: true,
    transparent: true,
    opacity: 0.55,
    depthTest: false,
    toneMapped: false,
  });

  const shaft = new THREE.Mesh(shaftGeo, mat);
  const head = new THREE.Mesh(headGeo, mat);
  const headOutline = new THREE.Mesh(headGeo, outlineMat);
  shaft.renderOrder = 950;
  head.renderOrder = 950;
  headOutline.renderOrder = 951;
  group.add(shaft, head, headOutline);
  return group;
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
    this.isARMode = false;
    this.chevronMeshes = [];
    this.beaconMesh = null;
    this.lookaheadPoint = null;
    this.routeDirection = new THREE.Vector3(0, 0, -1);
    this._lastRerouteTime = 0;
    this._camForward = new THREE.Vector3();
    this._camLocalPos = new THREE.Vector3();
    this._camWorldQuat = new THREE.Quaternion();
    this._sceneInvQuat = new THREE.Quaternion();
    this._tmpDir = new THREE.Vector3();
    this._desiredArrowPos = new THREE.Vector3();
    this._arArrowHasPos = false;
    this._arArrowYaw = 0;
    this.cameraPoseProvider = null;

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

    this.arGuideArrow = createFloatingArrowGroup();
    this.arGuideArrow.name = 'ar-floating-guide-arrow';
    this.arGuideArrow.visible = false;
    this.guidanceGroup.add(this.arGuideArrow);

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
      return this.buildVoxelCollisionBoxes();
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

  buildVoxelCollisionBoxes() {
    const vg = this.fpControls?.voxelGrid;
    if (!vg || !vg.blocked) {
      console.warn('[NavigationController] Cannot build collision boxes: navmesh and voxel collision data are missing.');
      return false;
    }

    const { blocked, width, height, depth, minX, minY, minZ, cellSize } = vg;
    const occupied = [];
    for (let y = 0; y < height; y++) {
      for (let z = 0; z < depth; z++) {
        for (let x = 0; x < width; x++) {
          const idx = (y * depth + z) * width + x;
          if (blocked[idx]) {
            occupied.push([
              minX + (x + 0.5) * cellSize,
              minY + (y + 0.5) * cellSize,
              minZ + (z + 0.5) * cellSize,
            ]);
          }
        }
      }
    }

    if (!occupied.length) {
      console.info('[NavigationController] Voxel collision volume has 0 blocked cells.');
      return false;
    }

    const boxGeom = new THREE.BoxGeometry(cellSize, cellSize, cellSize);
    const edgeGeom = new THREE.EdgesGeometry(boxGeom);
    const wireSegments = new THREE.LineSegments(
      edgeGeom,
      new THREE.LineBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.45 })
    );
    // Merge all voxel edge segments into one static BufferGeometry for fast rendering
    const posAttr = edgeGeom.getAttribute('position');
    const vertsPerBox = posAttr.count;
    const merged = new Float32Array(occupied.length * vertsPerBox * 3);
    for (let i = 0; i < occupied.length; i++) {
      const [ox, oy, oz] = occupied[i];
      const base = i * vertsPerBox * 3;
      for (let v = 0; v < vertsPerBox; v++) {
        merged[base + v * 3] = posAttr.getX(v) + ox;
        merged[base + v * 3 + 1] = posAttr.getY(v) + oy;
        merged[base + v * 3 + 2] = posAttr.getZ(v) + oz;
      }
    }
    boxGeom.dispose();
    edgeGeom.dispose();

    const mergedGeom = new THREE.BufferGeometry();
    mergedGeom.setAttribute('position', new THREE.BufferAttribute(merged, 3));
    wireSegments.geometry.dispose();
    wireSegments.geometry = mergedGeom;
    wireSegments.renderOrder = 1001;
    this.collisionGroup.add(wireSegments);

    this.collisionBoxesBuilt = true;
    console.log(`[NavigationController] Built ${occupied.length} voxel collision hitbox outlines.`);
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
      if (!this.navData || !this.navData.metadata) {
        this.navData = null;
        console.info(`[NavigationController] Empty NavMesh placeholder for ${sceneId}; using scene bounds.`);
        return;
      }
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

  setCameraPoseProvider(provider) {
    this.cameraPoseProvider = provider;
  }

  _getLocalCameraPosition() {
    if (typeof this.cameraPoseProvider === 'function') {
      const pose = this.cameraPoseProvider();
      if (pose?.position) {
        return this._camLocalPos.copy(pose.position);
      }
    }
    this.scene.updateMatrixWorld();
    this.camera.getWorldPosition(this._camLocalPos);
    return this.scene.worldToLocal(this._camLocalPos);
  }

  _getLocalCameraForward() {
    if (typeof this.cameraPoseProvider === 'function') {
      const pose = this.cameraPoseProvider();
      if (pose?.forward) {
        return this._camForward.copy(pose.forward);
      }
    }
    this.camera.getWorldDirection(this._camForward);
    this.scene.getWorldQuaternion(this._sceneInvQuat).invert();
    return this._camForward.applyQuaternion(this._sceneInvQuat);
  }

  navigateToPOI(poiItem) {
    this.activePOI = poiItem;
    const name = poiItem.label || poiItem.name || 'selected POI';
    const cameraPosition = this._getLocalCameraPosition();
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
    this._lastRerouteTime = performance.now();
    this.minimap?.setRoute(displayPoints, poiItem.id);
    this.renderFloorPath(waypoints, name, route.distance, allowAutoWalk);
    this.guidanceGroup.visible = true;
    this.updateGuidanceArrow();
    return true;
  }

  setARMode(enabled) {
    this.isARMode = Boolean(enabled);
    if (this.pathLine?.material) {
      this.pathLine.material.depthTest = !this.isARMode;
      this.pathLine.renderOrder = this.isARMode ? 900 : 0;
    }
    this.chevronMeshes.forEach((chevron) => {
      chevron.material.depthTest = !this.isARMode;
      chevron.renderOrder = this.isARMode ? 905 : 1;
    });
    if (this.beaconMesh) {
      this.beaconMesh.renderOrder = this.isARMode ? 910 : 1;
    }
    this.arGuideArrow.visible = this.isARMode && this.guidanceGroup.visible;
  }

  showRouteFailure(targetName, message) {
    this.clearPathVisuals();
    this.waypoints = [];
    this.routePoints = [];
    this.lookaheadPoint = null;
    this.isAutoWalking = false;
    this.autoWalkCurrentSpeed = 0;
    this.guidanceGroup.visible = false;
    this.arGuideArrow.visible = false;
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

    const geometry = createRouteRibbonGeometry(waypoints, 0.14);

    this.pathLine = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color: 0x0ea5e9,
      transparent: true,
      opacity: 0.92,
      side: THREE.DoubleSide,
      depthWrite: false,
      depthTest: !this.isARMode,
    }));
    this.pathLine.renderOrder = this.isARMode ? 900 : 0;
    this.navGroup.add(this.pathLine);

    // Add animated directional chevrons along each segment
    const chevronGeo = createChevronGeometry(0.28, 0.22, 0.065);
    let chevronIdx = 0;
    for (let i = 1; i < waypoints.length; i++) {
      const start = waypoints[i - 1];
      const end = waypoints[i];
      const segDx = end.x - start.x;
      const segDz = end.z - start.z;
      const segLen = Math.hypot(segDx, segDz);
      if (segLen < 0.25) continue;
      const yaw = Math.atan2(segDx, segDz);
      const count = Math.max(1, Math.floor(segLen / 0.65));
      for (let c = 0; c < count; c++) {
        const t = (c + 0.5) / count;
        const chevronMat = new THREE.MeshBasicMaterial({
          color: 0x7dd3fc,
          transparent: true,
          opacity: 0.9,
          side: THREE.DoubleSide,
          depthWrite: false,
          depthTest: !this.isARMode,
        });
        const chevron = new THREE.Mesh(chevronGeo, chevronMat);
        chevron.position.set(
          start.x + segDx * t,
          this.routeRenderY + 0.015,
          start.z + segDz * t,
        );
        chevron.rotation.y = yaw;
        chevron.userData.chevronIndex = chevronIdx++;
        chevron.renderOrder = this.isARMode ? 905 : 1;
        this.navGroup.add(chevron);
        this.chevronMeshes.push(chevron);
      }
    }

    // Add waypoint rings
    const markerGeo = new THREE.RingGeometry(0.08, 0.12, 20);
    markerGeo.rotateX(-Math.PI / 2);
    const markerMat = new THREE.MeshBasicMaterial({ color: 0x60a5fa, side: THREE.DoubleSide });

    waypoints.slice(1, -1).forEach(pt => {
      const ring = new THREE.Mesh(markerGeo, markerMat);
      ring.position.copy(pt);
      ring.position.y = this.routeRenderY + 0.01;
      this.navGroup.add(ring);
    });

    // Destination beacon ring + floating marker at target POI
    const destPos = this.activePOI?.position;
    if (Array.isArray(destPos) && destPos.length >= 3) {
      const beaconRingGeo = new THREE.RingGeometry(0.24, 0.34, 28);
      beaconRingGeo.rotateX(-Math.PI / 2);
      const beaconRingMat = new THREE.MeshBasicMaterial({
        color: 0x22d3ee,
        transparent: true,
        opacity: 0.9,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      const beaconRing = new THREE.Mesh(beaconRingGeo, beaconRingMat);
      beaconRing.position.set(destPos[0], this.routeRenderY + 0.02, destPos[2]);
      this.navGroup.add(beaconRing);

      const diamondGeo = new THREE.OctahedronGeometry(0.14, 0);
      const diamondMat = new THREE.MeshBasicMaterial({
        color: 0x22d3ee,
        transparent: true,
        opacity: 0.85,
        depthWrite: false,
      });
      this.beaconMesh = new THREE.Mesh(diamondGeo, diamondMat);
      this.beaconMesh.position.set(destPos[0], destPos[1] + 0.35, destPos[2]);
      this.beaconMesh.userData.baseY = destPos[1] + 0.35;
      this.beaconMesh.renderOrder = this.isARMode ? 910 : 1;
      this.navGroup.add(this.beaconMesh);
    }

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

  updateGuidanceArrow(dt = 0.016) {
    if (this.routePoints.length < 2) {
      this.guidanceGroup.visible = false;
      this.arGuideArrow.visible = false;
      this._arArrowHasPos = false;
      this.lookaheadPoint = null;
      return;
    }

    const cameraPosition = this._getLocalCameraPosition();

    // Find closest route point so walking shortcuts or minor deviations stay in sync
    let closestIdx = 0;
    let minDistSq = Infinity;
    for (let i = 0; i < this.routePoints.length; i++) {
      const [rx, rz] = this.routePoints[i];
      const dSq = (rx - cameraPosition.x) ** 2 + (rz - cameraPosition.z) ** 2;
      if (dSq < minDistSq) {
        minDistSq = dSq;
        closestIdx = i;
      }
    }

    // Dynamic reroute in AR mode only if user walks meaningfully (>2.0m) off-path
    if (this.isARMode && this.activePOI && minDistSq > 2.0 * 2.0) {
      const now = performance.now();
      if (now - this._lastRerouteTime > 2500) {
        this._lastRerouteTime = now;
        this.navigateToPOI(this.activePOI);
        return;
      }
    }

    this.guidanceIndex = Math.max(this.guidanceIndex, closestIdx);
    while (this.guidanceIndex < this.routePoints.length - 1) {
      const [x, z] = this.routePoints[this.guidanceIndex];
      if (Math.hypot(x - cameraPosition.x, z - cameraPosition.z) > this.guidanceAdvanceRadius) break;
      this.guidanceIndex++;
    }

    if (this.guidanceIndex >= this.routePoints.length - 1) {
      this.guidanceGroup.visible = false;
      this.arGuideArrow.visible = false;
      this._arArrowHasPos = false;
      this.lookaheadPoint = this.routePoints[this.routePoints.length - 1];
      return;
    }

    // Compute smooth lookahead point ~1.1m ahead along the route
    let lookIdx = this.guidanceIndex;
    let accumDist = 0;
    while (lookIdx < this.routePoints.length - 1 && accumDist < 1.1) {
      const [ax, az] = this.routePoints[lookIdx];
      const [bx, bz] = this.routePoints[lookIdx + 1];
      accumDist += Math.hypot(bx - ax, bz - az);
      lookIdx++;
    }
    const lookPt = this.routePoints[lookIdx];
    this.lookaheadPoint = lookPt;

    const currentPoint = this.routePoints[this.guidanceIndex];
    let dirX = lookPt[0] - cameraPosition.x;
    let dirZ = lookPt[1] - cameraPosition.z;
    let dirLen = Math.hypot(dirX, dirZ);
    if (dirLen <= 0.001) {
      dirX = lookPt[0] - currentPoint[0];
      dirZ = lookPt[1] - currentPoint[1];
      dirLen = Math.hypot(dirX, dirZ);
    }

    if (dirLen > 0.0001) {
      this._tmpDir.set(dirX / dirLen, 0, dirZ / dirLen);
      const dirSmooth = 1 - Math.exp(-10 * dt);
      this.routeDirection.lerp(this._tmpDir, dirSmooth).normalize();
    }

    this.guidanceArrow.position.set(
      currentPoint[0],
      this.routeRenderY + 0.04,
      currentPoint[1],
    );
    this.guidanceArrow.setDirection(this.routeDirection);
    this.guidanceArrow.setLength(0.8, 0.28, 0.18);
    this.guidanceGroup.visible = true;

    // Position the 3D AR floating guide arrow ahead of the camera with smooth damping
    if (this.isARMode) {
      this._getLocalCameraForward();
      this._camForward.y = 0;
      if (this._camForward.lengthSq() < 0.0001) {
        this._camForward.copy(this.routeDirection);
      } else {
        this._camForward.normalize();
      }
      const arrowY = Math.max(this.routeRenderY + 0.35, cameraPosition.y - 0.32);
      this._desiredArrowPos.set(
        cameraPosition.x + this._camForward.x * 1.35,
        arrowY,
        cameraPosition.z + this._camForward.z * 1.35,
      );
      const desiredYaw = Math.atan2(this.routeDirection.x, this.routeDirection.z);

      if (!this._arArrowHasPos) {
        this._arArrowHasPos = true;
        this.arGuideArrow.position.copy(this._desiredArrowPos);
        this._arArrowYaw = desiredYaw;
      } else {
        const posAlpha = 1 - Math.exp(-14 * dt);
        const yawAlpha = 1 - Math.exp(-10 * dt);
        this.arGuideArrow.position.lerp(this._desiredArrowPos, posAlpha);
        const yawDiff = Math.atan2(
          Math.sin(desiredYaw - this._arArrowYaw),
          Math.cos(desiredYaw - this._arArrowYaw),
        );
        this._arArrowYaw += yawDiff * yawAlpha;
      }
      this.arGuideArrow.rotation.set(0, this._arArrowYaw, 0);
      this.arGuideArrow.visible = true;
    } else {
      this.arGuideArrow.visible = false;
      this._arArrowHasPos = false;
    }
  }

  getGuidanceState() {
    if (!this.activePOI || !Array.isArray(this.activePOI.position)) {
      return {
        hasTarget: false,
        targetName: null,
        hasRoute: false,
        distanceToTarget: Infinity,
        lookaheadPoint: null,
        routeDirection: null,
        arrived: false,
      };
    }
    const camLocal = this._getLocalCameraPosition();
    const tp = this.activePOI.position;
    const dx = tp[0] - camLocal.x;
    const dz = tp[2] - camLocal.z;
    const distanceToTarget = Math.hypot(dx, dz);
    const hasRoute = this.routePoints.length > 1;
    return {
      hasTarget: true,
      targetName: this.activePOI.label || this.activePOI.name || 'Destination',
      hasRoute,
      distanceToTarget,
      lookaheadPoint: this.lookaheadPoint,
      routeDirection: hasRoute ? this.routeDirection.clone() : null,
      arrived: distanceToTarget < 0.75,
    };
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
    this.chevronMeshes = [];
    this.beaconMesh = null;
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
    this.lookaheadPoint = null;
    this.clearPathVisuals();
    this.guidanceGroup.visible = false;
    this.arGuideArrow.visible = false;
    this.hudPill.style.display = 'none';
    this.waypoints = [];
    this.minimap?.setRoute([], null);
  }

  update(dt) {
    this.pulseTime += dt;
    if (this.pathLine && this.pathLine.material) {
      this.pathLine.material.opacity = 0.75 + 0.25 * Math.sin(this.pulseTime * 4.0);
    }
    if (this.chevronMeshes.length) {
      for (const chevron of this.chevronMeshes) {
        const phase = this.pulseTime * 5.0 - (chevron.userData.chevronIndex || 0) * 0.65;
        chevron.material.opacity = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(phase));
      }
    }
    if (this.beaconMesh) {
      this.beaconMesh.rotation.y += dt * 1.8;
      this.beaconMesh.position.y = (this.beaconMesh.userData.baseY ?? 1.5) + Math.sin(this.pulseTime * 3.0) * 0.08;
    }

    this.updateGuidanceArrow(dt);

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
