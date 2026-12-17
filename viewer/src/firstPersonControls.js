import * as THREE from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';

const MAX_COLLISION_RADIUS = 0.08;

export class FirstPersonControls {
  constructor(camera, domElement, sceneConfig) {
    this.camera = camera;
    this.controls = new PointerLockControls(camera, domElement);

    this.limitLookUp = true;
    this.controls.minPolarAngle = Math.PI * 0.25;
    this.controls.maxPolarAngle = Math.PI * 0.95;

    const p = sceneConfig.player || {};
    this.eyeHeight = p.eyeHeight ?? 1.6;
    this.walkSpeed = p.walkSpeed ?? 3.2;
    this.sprintMultiplier = p.sprintMultiplier ?? 2.2;

    const b = sceneConfig.bounds || { min: [-50, 0, -50], max: [50, 10, 50] };

    this.collisionRadius = 0.25;
    this.collisionHeight = Math.max(0.5, Math.abs(p.eyeHeight ?? 1.6));
    this.min = new THREE.Vector3().fromArray(b.min).add(new THREE.Vector3(this.collisionRadius, 0, this.collisionRadius));
    this.max = new THREE.Vector3().fromArray(b.max).sub(new THREE.Vector3(this.collisionRadius, 0, this.collisionRadius));

    this.spawn = sceneConfig.spawn || { position: [0, this.eyeHeight, 0], yaw: 0 };

    this.keys = Object.create(null);
    this.verticalMotionEnabled = false;
    this._velocity = new THREE.Vector3();
    this._forward = new THREE.Vector3();
    this._right = new THREE.Vector3();
    this.navGrid = null;
    this.voxelGrid = null;
    this.collisionBoxes = [];
    this.aabbBoxes = [];
    this.collisionEnabled = true;

    this._onKeyDown = (e) => this._setKey(e.code, true, e);
    this._onKeyUp = (e) => this._setKey(e.code, false);
    this._onBlur = () => this.clearKeys();
    document.addEventListener('keydown', this._onKeyDown);
    document.addEventListener('keyup', this._onKeyUp);
    window.addEventListener('blur', this._onBlur);

    this.reset();
  }

  clearKeys() {
    for (const key in this.keys) {
      this.keys[key] = false;
    }
  }

  setVerticalMotionEnabled(enabled) {
    this.verticalMotionEnabled = enabled;
    this.keys.up = false;
    this.keys.down = false;
    this._velocity.y = 0;
    if (!enabled) {
      this._lockedY = this.camera.position.y;
    }
  }

  get object() { return this.controls.object; }

  lock() { this.controls.lock(); }

  onLockChange(lockedCb, unlockedCb) {
    this.controls.addEventListener('lock', lockedCb);
    this.controls.addEventListener('unlock', unlockedCb);
  }

  setNavMesh(navData) {
    const meta = navData?.metadata;
    const grid = navData?.grid_rle;
    const obstacles = navData?.obstacle_cells;
    const width = meta?.width;
    const height = meta?.height;
    const cellSize = meta?.cell_size;

    if (!Array.isArray(grid) || !Number.isInteger(width) || !Number.isInteger(height)
      || grid.length !== height || grid.some((row) => !Array.isArray(row) || row.length !== width)
      || !Array.isArray(obstacles) || obstacles.some((cell) => !Array.isArray(cell)
        || !Number.isFinite(cell[0]) || !Number.isFinite(cell[1]))
      || !Number.isFinite(meta.min_x) || !Number.isFinite(meta.min_z)
      || !Number.isFinite(cellSize) || cellSize <= 0) {
      throw new Error('[FirstPersonControls] NavMesh has no valid walkability grid.');
    }

    const agentRadius = Number.isFinite(meta.agent_radius) && meta.agent_radius > 0
      ? meta.agent_radius
      : MAX_COLLISION_RADIUS;
    const collisionRadius = Math.min(agentRadius, MAX_COLLISION_RADIUS);
    const buildObstacleMask = (radius) => {
      const mask = new Uint8Array(width * height);
      const radiusCells = Math.ceil(radius / cellSize);
      for (const [worldX, worldZ] of obstacles) {
        const baseX = Math.floor((worldX - meta.min_x) / cellSize);
        const baseZ = Math.floor((worldZ - meta.min_z) / cellSize);
        for (let dz = -radiusCells; dz <= radiusCells; dz++) {
          for (let dx = -radiusCells; dx <= radiusCells; dx++) {
            const x = baseX + dx;
            const z = baseZ + dz;
            const centerX = meta.min_x + (x + 0.5) * cellSize;
            const centerZ = meta.min_z + (z + 0.5) * cellSize;
            const distanceX = centerX - worldX;
            const distanceZ = centerZ - worldZ;
            if (distanceX * distanceX + distanceZ * distanceZ > radius * radius) continue;
            if (x >= 0 && x < width && z >= 0 && z < height) {
              mask[z * width + x] = 1;
            }
          }
        }
      }
      return mask;
    };

    const originalObstacleMask = buildObstacleMask(agentRadius);
    const obstacleMask = buildObstacleMask(collisionRadius);
    const collisionGrid = new Uint8Array(width * height);
    for (let z = 0; z < height; z++) {
      for (let x = 0; x < width; x++) {
        const index = z * width + x;
        if (grid[z][x] === 1 || (originalObstacleMask[index] && !obstacleMask[index])) {
          collisionGrid[index] = 1;
        }
      }
    }

    this.navGrid = {
      grid: collisionGrid,
      obstacleMask,
      width,
      height,
      minX: meta.min_x,
      minZ: meta.min_z,
      cellSize,
      collisionRadius,
    };
  }

  setCollisionVolume(collisionData) {
    const meta = collisionData?.metadata;
    const origin = meta?.origin;
    const { width, height, depth, cell_size: cellSize } = meta || {};
    if (!Array.isArray(origin) || origin.length !== 3 || origin.some((value) => !Number.isFinite(value))
      || !Number.isInteger(width) || width <= 0
      || !Number.isInteger(height) || height <= 0
      || !Number.isInteger(depth) || depth <= 0
      || !Number.isFinite(cellSize) || cellSize <= 0
      || !Number.isFinite(meta.collision_radius) || meta.collision_radius <= 0
      || !Number.isInteger(meta.blocked_count) || meta.blocked_count <= 0
      || meta.encoding !== 'base64-lsb-bitset'
      || typeof collisionData.blocked_bitset !== 'string') {
      throw new Error('[FirstPersonControls] Collision volume has invalid metadata.');
    }

    const voxelCount = width * height * depth;
    const decoded = atob(collisionData.blocked_bitset);
    if (decoded.length !== Math.ceil(voxelCount / 8)) {
      throw new Error('[FirstPersonControls] Collision volume bitset has an invalid length.');
    }
    const blocked = new Uint8Array(voxelCount);
    let blockedCount = 0;
    for (let index = 0; index < voxelCount; index++) {
      blocked[index] = (decoded.charCodeAt(index >> 3) >> (index & 7)) & 1;
      blockedCount += blocked[index];
    }
    if (blockedCount !== meta.blocked_count) {
      throw new Error('[FirstPersonControls] Collision volume blocked count does not match its metadata.');
    }

    const bodyBand = Array.isArray(meta.body_band) && meta.body_band.length === 2
      && Number.isFinite(meta.body_band[0]) && Number.isFinite(meta.body_band[1])
      ? [Math.max(0, meta.body_band[0]), Math.max(0, meta.body_band[1])]
      : [Math.min(0.35, cellSize * 3.0), Math.min(0.20, cellSize * 1.5)];

    this.voxelGrid = {
      blocked,
      width,
      height,
      depth,
      minX: origin[0],
      minY: origin[1],
      minZ: origin[2],
      cellSize,
      collisionRadius: meta.collision_radius,
      bodyBand,
    };

    this.collisionBoxes = Array.isArray(collisionData.boxes)
      ? collisionData.boxes.filter((b) => Array.isArray(b?.min) && b.min.length === 3
        && Array.isArray(b?.max) && b.max.length === 3
        && b.min.every(Number.isFinite) && b.max.every(Number.isFinite))
      : [];
  }

  setAABBs(boxes) {
    this.aabbBoxes = Array.isArray(boxes)
      ? boxes.filter((box) => box?.collision !== false
        && Array.isArray(box?.min) && box.min.length === 3
        && Array.isArray(box?.max) && box.max.length === 3
        && box.min.every(Number.isFinite) && box.max.every(Number.isFinite))
      : [];
  }

  toggleCollision() {
    this.collisionEnabled = !this.collisionEnabled;
    return this.collisionEnabled;
  }

  setCollisionEnabled(enabled) {
    this.collisionEnabled = Boolean(enabled);
  }

  _isNavCellWalkable(x, z) {
    const { grid, width, height, minX, minZ, cellSize } = this.navGrid;
    const gx = Math.floor((x - minX) / cellSize);
    const gz = Math.floor((z - minZ) / cellSize);
    return gx >= 0 && gx < width && gz >= 0 && gz < height && grid[gz * width + gx] === 1;
  }

  _moveWithNavMesh(deltaX, deltaZ) {
    const maxStep = this.navGrid.cellSize * 0.5;
    const steps = Math.max(1, Math.ceil(Math.max(Math.abs(deltaX), Math.abs(deltaZ)) / maxStep));
    const stepX = deltaX / steps;
    const stepZ = deltaZ / steps;

    for (let i = 0; i < steps; i++) {
      if (stepX !== 0) {
        const nextX = THREE.MathUtils.clamp(this.camera.position.x + stepX, this.min.x, this.max.x);
        if (this._isNavCellWalkable(nextX, this.camera.position.z)) {
          this.camera.position.x = nextX;
        } else {
          this._velocity.x = 0;
        }
      }

      if (stepZ !== 0) {
        const nextZ = THREE.MathUtils.clamp(this.camera.position.z + stepZ, this.min.z, this.max.z);
        if (this._isNavCellWalkable(this.camera.position.x, nextZ)) {
          this.camera.position.z = nextZ;
        } else {
          this._velocity.z = 0;
        }
      }
    }
  }

  _isVoxelCellBlocked(x, y, z) {
    const { blocked, width, height, depth, minX, minY, minZ, cellSize } = this.voxelGrid;
    const gx = Math.floor((x - minX) / cellSize);
    const gy = Math.floor((y - minY) / cellSize);
    const gz = Math.floor((z - minZ) / cellSize);
    if (gx < 0 || gx >= width || gy < 0 || gy >= height || gz < 0 || gz >= depth) return true;
    return blocked[(gy * depth + gz) * width + gx] === 1;
  }

  _isBodyBlocked(x, y, z) {
    const bodyBand = this.voxelGrid?.bodyBand;
    const bodyMinY = y - (bodyBand?.[0] ?? 0.35);
    const bodyMaxY = y + (bodyBand?.[1] ?? 0.2);
    if (this.voxelGrid) {
      const { blocked, width, height, depth, minX, minY, minZ, cellSize } = this.voxelGrid;
      const gx = Math.floor((x - minX) / cellSize);
      const gz = Math.floor((z - minZ) / cellSize);
      if (gx < 0 || gx >= width || gz < 0 || gz >= depth) return true;
      const gy0 = THREE.MathUtils.clamp(Math.floor((bodyMinY - minY) / cellSize), 0, height - 1);
      const gy1 = THREE.MathUtils.clamp(Math.floor((bodyMaxY - minY) / cellSize), 0, height - 1);
      for (let gy = gy0; gy <= gy1; gy++) {
        if (blocked[(gy * depth + gz) * width + gx] === 1) return true;
      }
    }
    if (this.collisionBoxes.length > 0) {
      const pad = 0.04;
      for (let i = 0; i < this.collisionBoxes.length; i++) {
        const b = this.collisionBoxes[i];
        if (x >= b.min[0] - pad && x <= b.max[0] + pad
          && z >= b.min[2] - pad && z <= b.max[2] + pad
          && bodyMaxY >= b.min[1] && bodyMinY <= b.max[1]) {
          return true;
        }
      }
    }
    for (let i = 0; i < this.aabbBoxes.length; i++) {
      const box = this.aabbBoxes[i];
      if (x + this.collisionRadius > box.min[0] && x - this.collisionRadius < box.max[0]
        && z + this.collisionRadius > box.min[2] && z - this.collisionRadius < box.max[2]
        && bodyMaxY > box.min[1] && bodyMinY < box.max[1]) {
        return true;
      }
    }
    return false;
  }

  _moveWithVoxelGrid(deltaX, deltaZ) {
    const maxStep = this.voxelGrid.cellSize * 0.5;
    const steps = Math.max(1, Math.ceil(Math.max(Math.abs(deltaX), Math.abs(deltaZ)) / maxStep));
    const stepX = deltaX / steps;
    const stepZ = deltaZ / steps;

    for (let i = 0; i < steps; i++) {
      if (stepX !== 0) {
        const nextX = THREE.MathUtils.clamp(this.camera.position.x + stepX, this.min.x, this.max.x);
        if (!this._isBodyBlocked(nextX, this.camera.position.y, this.camera.position.z)) {
          this.camera.position.x = nextX;
        } else {
          this._velocity.x = 0;
        }
      }

      if (stepZ !== 0) {
        const nextZ = THREE.MathUtils.clamp(this.camera.position.z + stepZ, this.min.z, this.max.z);
        if (!this._isBodyBlocked(this.camera.position.x, this.camera.position.y, nextZ)) {
          this.camera.position.z = nextZ;
        } else {
          this._velocity.z = 0;
        }
      }
    }
  }

  _isAABBBlocked(x, z) {
    const bodyMinY = this.camera.position.y - this.collisionHeight * 0.5;
    const bodyMaxY = this.camera.position.y + this.collisionHeight * 0.5;
    const radius = this.collisionRadius;
    for (let i = 0; i < this.aabbBoxes.length; i++) {
      const box = this.aabbBoxes[i];
      if (x + radius > box.min[0] && x - radius < box.max[0]
        && z + radius > box.min[2] && z - radius < box.max[2]
        && bodyMaxY > box.min[1] && bodyMinY < box.max[1]) {
        return true;
      }
    }
    return false;
  }

  _moveWithAABBs(deltaX, deltaZ) {
    const maxStep = this.collisionRadius * 0.5;
    const steps = Math.max(1, Math.ceil(Math.max(Math.abs(deltaX), Math.abs(deltaZ)) / maxStep));
    const stepX = deltaX / steps;
    const stepZ = deltaZ / steps;

    for (let i = 0; i < steps; i++) {
      if (stepX !== 0) {
        const nextX = THREE.MathUtils.clamp(this.camera.position.x + stepX, this.min.x, this.max.x);
        if (!this._isAABBBlocked(nextX, this.camera.position.z)) {
          this.camera.position.x = nextX;
        } else {
          this._velocity.x = 0;
        }
      }

      if (stepZ !== 0) {
        const nextZ = THREE.MathUtils.clamp(this.camera.position.z + stepZ, this.min.z, this.max.z);
        if (!this._isAABBBlocked(this.camera.position.x, nextZ)) {
          this.camera.position.z = nextZ;
        } else {
          this._velocity.z = 0;
        }
      }
    }
  }

  _moveVerticalWithVoxelGrid(deltaY) {
    const nextY = THREE.MathUtils.clamp(this.camera.position.y + deltaY, this.min.y, this.max.y);
    const maxStep = this.voxelGrid.cellSize * 0.5;
    const steps = Math.max(1, Math.ceil(Math.abs(nextY - this.camera.position.y) / maxStep));
    const stepY = (nextY - this.camera.position.y) / steps;

    for (let i = 0; i < steps; i++) {
      const candidateY = this.camera.position.y + stepY;
      if (!this._isVoxelCellBlocked(this.camera.position.x, candidateY, this.camera.position.z)) {
        this.camera.position.y = candidateY;
      } else {
        this._velocity.y = 0;
        break;
      }
    }
  }

  moveHorizontal(deltaX, deltaZ, ignoreCollisions = false) {
    if (this.collisionEnabled) {
      this.camera.position.x = THREE.MathUtils.clamp(this.camera.position.x, this.min.x, this.max.x);
      this.camera.position.z = THREE.MathUtils.clamp(this.camera.position.z, this.min.z, this.max.z);
    }
    const nextX = THREE.MathUtils.clamp(this.camera.position.x + deltaX, this.min.x, this.max.x);
    const nextZ = THREE.MathUtils.clamp(this.camera.position.z + deltaZ, this.min.z, this.max.z);
    if (ignoreCollisions || !this.collisionEnabled) {
      this.camera.position.x = nextX;
      this.camera.position.z = nextZ;
    } else if (this.voxelGrid) {
      this._moveWithVoxelGrid(nextX - this.camera.position.x, nextZ - this.camera.position.z);
    } else if (this.aabbBoxes.length > 0) {
      this._moveWithAABBs(nextX - this.camera.position.x, nextZ - this.camera.position.z);
    } else if (this.navGrid) {
      this._moveWithNavMesh(nextX - this.camera.position.x, nextZ - this.camera.position.z);
    } else {
      this.camera.position.x = nextX;
      this.camera.position.z = nextZ;
    }
  }

  _setKey(code, isDown, event) {
    switch (code) {
      case 'KeyW': case 'ArrowUp': this.keys.forward = isDown; break;
      case 'KeyS': case 'ArrowDown': this.keys.back = isDown; break;
      case 'KeyA': case 'ArrowLeft': this.keys.left = isDown; break;
      case 'KeyD': case 'ArrowRight': this.keys.right = isDown; break;
      case 'ShiftLeft': case 'ShiftRight': this.keys.sprint = isDown; break;
      case 'KeyE': case 'Space':
        if (this.verticalMotionEnabled) this.keys.up = isDown;
        if (event) event.preventDefault();
        break;
      case 'KeyQ':
        if (this.verticalMotionEnabled) this.keys.down = isDown;
        if (event) event.preventDefault();
        break;
      case 'KeyR':
        if (isDown) { this.reset(); if (event) event.preventDefault(); }
        break;
    }
  }

  reset() {
    const s = this.spawn.position;
    this._lockedY = s[1] ?? this.eyeHeight;
    this.camera.position.set(s[0], this._lockedY, s[2]);

    this.camera.rotation.set(0, this.spawn.yaw ?? 0, 0, 'YXZ');
    this._velocity.set(0, 0, 0);
  }

  update(dt) {

    this.camera.getWorldDirection(this._forward);
    this._forward.y = 0;
    this._forward.normalize();
    this._right.crossVectors(this._forward, this.camera.up).normalize();

    const speed = this.walkSpeed * (this.keys.sprint ? this.sprintMultiplier : 1);
    const wish = new THREE.Vector3();
    if (this.keys.forward) wish.add(this._forward);
    if (this.keys.back) wish.sub(this._forward);
    if (this.keys.right) wish.add(this._right);
    if (this.keys.left) wish.sub(this._right);
    if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(speed);
    let wishY = 0;
    if (this.verticalMotionEnabled) {
      if (this.keys.up) wishY += speed;
      if (this.keys.down) wishY -= speed;
    }

    const t = 1 - Math.exp(-12 * dt);
    this._velocity.x += (wish.x - this._velocity.x) * t;
    this._velocity.z += (wish.z - this._velocity.z) * t;
    if (this.verticalMotionEnabled) {
      this._velocity.y += (wishY - this._velocity.y) * t;
      if (this.voxelGrid) {
        this._moveVerticalWithVoxelGrid(this._velocity.y * dt);
      } else {
        this.camera.position.y = THREE.MathUtils.clamp(
          this.camera.position.y + this._velocity.y * dt,
          this.min.y,
          this.max.y,
        );
      }
    } else {
      this._velocity.y = 0;
    }
    this.moveHorizontal(this._velocity.x * dt, this._velocity.z * dt);
    if (!this.verticalMotionEnabled) this.camera.position.y = this._lockedY;

    if (this.limitLookUp) {
      const maxUp = Math.PI * 0.28;
      if (this.camera.rotation.x > maxUp) {
        this.camera.rotation.x = THREE.MathUtils.lerp(this.camera.rotation.x, maxUp, 1 - Math.exp(-15 * dt));
      }
    }
  }

  setAngleLimit(enabled) {
    this.limitLookUp = enabled;
    this.controls.minPolarAngle = enabled ? Math.PI * 0.25 : 0.05;
  }

  dispose() {
    document.removeEventListener('keydown', this._onKeyDown);
    document.removeEventListener('keyup', this._onKeyUp);
    window.removeEventListener('blur', this._onBlur);
    this.controls.dispose();
  }
}
