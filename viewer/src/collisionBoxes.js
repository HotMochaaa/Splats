import * as THREE from 'three';

const WALL_THICKNESS = 0.25;
const OUTLINE_COLOR = 0x00ffff;

function validBox(box) {
  return box && Array.isArray(box.min) && box.min.length === 3
    && Array.isArray(box.max) && box.max.length === 3
    && box.min.every(Number.isFinite) && box.max.every(Number.isFinite)
    && box.max.every((value, index) => value >= box.min[index]);
}

function normalizeBoxes(data) {
  if (!Array.isArray(data)) return [];
  return data.filter(validBox).map((box, index) => ({
    id: typeof box.id === 'string' ? box.id : `collision-box-${index + 1}`,
    label: typeof box.label === 'string' ? box.label : `Box ${index + 1}`,
    min: [...box.min],
    max: [...box.max],
    ...(box.collision === false ? { collision: false } : {}),
  }));
}

function buildFallbackBoxes(bounds, doorZones) {
  const min = bounds?.min;
  const max = bounds?.max;
  if (!Array.isArray(min) || min.length !== 3 || !Array.isArray(max) || max.length !== 3
    || min.some((value) => !Number.isFinite(value)) || max.some((value) => !Number.isFinite(value))) {
    return [];
  }

  const boxes = [
    { id: 'outer-west', label: 'Outer bounds (west)', min: [min[0], min[1], min[2]], max: [min[0] + WALL_THICKNESS, max[1], max[2]] },
    { id: 'outer-east', label: 'Outer bounds (east)', min: [max[0] - WALL_THICKNESS, min[1], min[2]], max: [max[0], max[1], max[2]] },
    { id: 'outer-back', label: 'Outer bounds (back)', min: [min[0], min[1], min[2]], max: [max[0], max[1], min[2] + WALL_THICKNESS] },
  ];

  const frontDoor = doorZones.find((zone) => Math.abs(zone.position[2] - max[2]) < 1.5);
  if (frontDoor) {
    const halfWidth = Math.max(0.5, (frontDoor.size[0] ?? 1) * 0.75);
    const doorMinX = frontDoor.position[0] - halfWidth;
    const doorMaxX = frontDoor.position[0] + halfWidth;
    if (doorMinX > min[0]) {
      boxes.push({ id: 'outer-front-left', label: 'Outer bounds (front left)', min: [min[0], min[1], max[2] - WALL_THICKNESS], max: [doorMinX, max[1], max[2]] });
    }
    if (doorMaxX < max[0]) {
      boxes.push({ id: 'outer-front-right', label: 'Outer bounds (front right)', min: [doorMaxX, min[1], max[2] - WALL_THICKNESS], max: [max[0], max[1], max[2]] });
    }
  } else {
    boxes.push({ id: 'outer-front', label: 'Outer bounds (front)', min: [min[0], min[1], max[2] - WALL_THICKNESS], max: [max[0], max[1], max[2]] });
  }

  return boxes;
}

export class CollisionBoxManager {
  constructor({ scene, camera, renderer, config, fpControls, doorZones = [] }) {
    this.scene = scene;
    this.camera = camera;
    this.renderer = renderer;
    this.config = config;
    this.fpControls = fpControls;
    this.doorZones = doorZones;
    this.boxes = [];
    this.outlines = new THREE.Group();
    this.outlines.name = 'collision-box-outlines';
    this.outlines.visible = false;
    this.scene.add(this.outlines);
    this.outlinesShown = false;
    this.editorActive = false;
    this.editorMeshes = [];
    this.selectedIndex = -1;
    this.hoverIndex = -1;
    this.dragStart = null;
    this.pendingBox = null;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this.hitPoint = new THREE.Vector3();
    this.floorY = config.bounds?.min?.[1] ?? 0;
    this.floorPlane.constant = -this.floorY;

    this.tooltip = document.createElement('div');
    this.tooltip.style.cssText = 'position:fixed;display:none;pointer-events:none;z-index:120;'
      + 'padding:3px 7px;border-radius:4px;background:rgba(4,12,18,.9);color:#67e8f9;'
      + 'border:1px solid #22d3ee;font:11px/1.3 monospace;';
    document.body.appendChild(this.tooltip);

    this._onPointerDown = (event) => this._pointerDown(event);
    this._onPointerMove = (event) => this._pointerMove(event);
    this._onPointerUp = (event) => this._pointerUp(event);
    this._onWheel = (event) => this._wheel(event);
    this._onKeyDown = (event) => this._keyDown(event);
    this._onContextMenu = (event) => event.preventDefault();
  }

  async load() {
    const url = `/scenes/${this.config.id}/collision_boxes.json`;
    let loaded = false;
    try {
      const response = await fetch(url, { cache: 'no-store' });
      if (response.ok) {
        const data = await response.json();
        this.boxes = normalizeBoxes(data);
        loaded = true;
      }
    } catch (error) {
      console.warn(`[CollisionBoxManager] Unable to read ${url}:`, error);
    }

    if (!loaded) {
      this.boxes = buildFallbackBoxes(this.config.bounds, this.doorZones);
    }

    this.fpControls?.setAABBs(this.boxes);
    this._rebuildOutlines();
    return this.boxes;
  }

  toggleOutlines(enabled) {
    this.outlinesShown = enabled;
    this.outlines.visible = enabled || this.editorActive;
    return true;
  }

  toggleEditor(enabled) {
    this.editorActive = enabled;
    this.outlines.visible = enabled || this.outlinesShown;
    this.editorMeshes.forEach((mesh) => { mesh.visible = enabled; });
    if (enabled) {
      document.exitPointerLock?.();
      this.renderer.domElement.addEventListener('pointerdown', this._onPointerDown);
      this.renderer.domElement.addEventListener('pointermove', this._onPointerMove);
      this.renderer.domElement.addEventListener('pointerup', this._onPointerUp);
      this.renderer.domElement.addEventListener('wheel', this._onWheel, { passive: false });
      this.renderer.domElement.addEventListener('contextmenu', this._onContextMenu);
      window.addEventListener('keydown', this._onKeyDown);
    } else {
      this.renderer.domElement.removeEventListener('pointerdown', this._onPointerDown);
      this.renderer.domElement.removeEventListener('pointermove', this._onPointerMove);
      this.renderer.domElement.removeEventListener('pointerup', this._onPointerUp);
      this.renderer.domElement.removeEventListener('wheel', this._onWheel);
      this.renderer.domElement.removeEventListener('contextmenu', this._onContextMenu);
      window.removeEventListener('keydown', this._onKeyDown);
      this.tooltip.style.display = 'none';
    }
    return enabled;
  }

  exportJSON() {
    const blob = new Blob([JSON.stringify(this.boxes, null, 2) + '\n'], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'collision_boxes.json';
    anchor.click();
    URL.revokeObjectURL(url);
  }

  _rebuildOutlines() {
    while (this.outlines.children.length) {
      const child = this.outlines.children[0];
      child.geometry?.dispose();
      child.material?.dispose();
      this.outlines.remove(child);
    }
    this.editorMeshes.forEach((mesh) => mesh.geometry?.dispose());
    this.editorMeshes = [];

    const linePositions = [];
    this.boxes.forEach((box, index) => {
      const min = new THREE.Vector3().fromArray(box.min);
      const max = new THREE.Vector3().fromArray(box.max);
      const helper = new THREE.Box3Helper(new THREE.Box3(min, max), OUTLINE_COLOR);
      const position = helper.geometry.getAttribute('position');
      for (let i = 0; i < position.count; i++) {
        linePositions.push(position.getX(i), position.getY(i), position.getZ(i));
      }
      helper.geometry.dispose();
      helper.material.dispose();

      const geometry = new THREE.BoxGeometry(max.x - min.x, max.y - min.y, max.z - min.z);
      const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0,
        depthWrite: false,
        colorWrite: false,
      }));
      mesh.position.copy(min).add(max).multiplyScalar(0.5);
      mesh.userData.boxIndex = index;
      mesh.visible = this.editorActive;
      this.outlines.add(mesh);
      this.editorMeshes.push(mesh);
    });

    const lineGeometry = new THREE.BufferGeometry();
    lineGeometry.setAttribute('position', new THREE.Float32BufferAttribute(linePositions, 3));
    const lineMaterial = new THREE.LineBasicMaterial({
      color: OUTLINE_COLOR,
      transparent: true,
      opacity: 0.4,
      depthTest: false,
      depthWrite: false,
      toneMapped: false,
    });
    const lines = new THREE.LineSegments(lineGeometry, lineMaterial);
    lines.name = 'collision-box-outline-lines';
    lines.renderOrder = 1000;
    this.outlines.add(lines);
  }

  _updatePointer(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);
  }

  _hitBox() {
    const hits = this.raycaster.intersectObjects(this.editorMeshes, false);
    return hits.length ? hits[0].object.userData.boxIndex : -1;
  }

  _floorHit() {
    return this.raycaster.ray.intersectPlane(this.floorPlane, this.hitPoint) ? this.hitPoint.clone() : null;
  }

  _pointerDown(event) {
    if (event.button !== 0) return;
    this._updatePointer(event);
    const hit = this._hitBox();
    if (hit >= 0) {
      this.selectedIndex = hit;
      this._syncControls();
      return;
    }
    const floor = this._floorHit();
    if (!floor) return;
    this.dragStart = floor;
    this.pendingBox = {
      id: `collision-box-${this.boxes.length + 1}`,
      label: `Box ${this.boxes.length + 1}`,
      min: [floor.x, this.floorY, floor.z],
      max: [floor.x, this.floorY + 0.5, floor.z],
    };
  }

  _pointerMove(event) {
    this._updatePointer(event);
    if (this.dragStart && this.pendingBox) {
      const floor = this._floorHit();
      if (!floor) return;
      this.pendingBox.min = [
        Math.min(this.dragStart.x, floor.x),
        this.floorY,
        Math.min(this.dragStart.z, floor.z),
      ];
      this.pendingBox.max = [
        Math.max(this.dragStart.x, floor.x),
        this.floorY + 0.5,
        Math.max(this.dragStart.z, floor.z),
      ];
      this._previewPending();
      return;
    }

    const hit = this._hitBox();
    this.hoverIndex = hit;
    if (hit >= 0) {
      this.tooltip.textContent = this.boxes[hit].label;
      this.tooltip.style.display = 'block';
      this.tooltip.style.left = `${event.clientX + 12}px`;
      this.tooltip.style.top = `${event.clientY + 12}px`;
    } else {
      this.tooltip.style.display = 'none';
    }
  }

  _pointerUp() {
    if (!this.pendingBox) return;
    const width = this.pendingBox.max[0] - this.pendingBox.min[0];
    const depth = this.pendingBox.max[2] - this.pendingBox.min[2];
    if (width >= 0.1 && depth >= 0.1) {
      this.boxes.push(this.pendingBox);
      this.selectedIndex = this.boxes.length - 1;
    }
    this.pendingBox = null;
    this.dragStart = null;
    this._rebuildOutlines();
    this._syncControls();
  }

  _previewPending() {
    const preview = this.pendingBox;
    const old = this.outlines.children.find((child) => child.userData.pending);
    if (old) {
      old.geometry?.dispose();
      old.material?.dispose();
      this.outlines.remove(old);
    }
    const helper = new THREE.Box3Helper(
      new THREE.Box3(new THREE.Vector3().fromArray(preview.min), new THREE.Vector3().fromArray(preview.max)),
      0xffeb3b,
    );
    helper.userData.pending = true;
    helper.material.transparent = true;
    helper.material.opacity = 0.7;
    helper.material.depthTest = false;
    helper.material.depthWrite = false;
    this.outlines.add(helper);
  }

  _wheel(event) {
    if (this.selectedIndex < 0) return;
    event.preventDefault();
    const box = this.boxes[this.selectedIndex];
    box.max[1] = Math.max(this.floorY + 0.1, box.max[1] + (event.deltaY < 0 ? 0.1 : -0.1));
    this._rebuildOutlines();
    this._syncControls();
  }

  _keyDown(event) {
    if (this.selectedIndex < 0) return;
    const box = this.boxes[this.selectedIndex];
    const amount = event.shiftKey ? 0.1 : 0.1;
    let changed = true;
    if (event.code === 'Delete' || event.code === 'Backspace') {
      this.boxes.splice(this.selectedIndex, 1);
      this.selectedIndex = -1;
    } else if (event.code === 'ArrowLeft') {
      if (event.shiftKey) box.min[0] -= amount;
      else { box.min[0] -= amount; box.max[0] -= amount; }
    } else if (event.code === 'ArrowRight') {
      if (event.shiftKey) box.max[0] += amount;
      else { box.min[0] += amount; box.max[0] += amount; }
    } else if (event.code === 'ArrowUp') {
      if (event.shiftKey) box.min[2] -= amount;
      else { box.min[2] -= amount; box.max[2] -= amount; }
    } else if (event.code === 'ArrowDown') {
      if (event.shiftKey) box.max[2] += amount;
      else { box.min[2] += amount; box.max[2] += amount; }
    } else if (event.code === 'PageUp') {
      box.max[1] += amount;
    } else if (event.code === 'PageDown') {
      box.max[1] = Math.max(box.min[1] + 0.1, box.max[1] - amount);
    } else {
      changed = false;
    }
    if (!changed) return;
    event.preventDefault();
    this._rebuildOutlines();
    this._syncControls();
  }

  _syncControls() {
    this.fpControls?.setAABBs(this.boxes);
  }

  dispose() {
    this.toggleEditor(false);
    this.scene.remove(this.outlines);
    this.outlines.children.forEach((child) => {
      child.geometry?.dispose();
      child.material?.dispose();
    });
    this.tooltip.remove();
  }
}
