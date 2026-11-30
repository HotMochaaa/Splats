import * as THREE from 'three';

const FALLBACK_BOUNDS = {
  min: [-50, 0, -50],
  max: [50, 10, 50],
};
const TRAIL_LIFETIME_MS = 4000;

export class Minimap {
  constructor(canvas, camera, bounds = FALLBACK_BOUNDS) {
    this.canvas = canvas;
    this.camera = camera;
    this.bounds = this.normalizeBounds(bounds);
    this.context = canvas.getContext('2d');
    this.trail = [];
    this.lastTrailPosition = null;
    this.forward = new THREE.Vector3();
    this.pois = [];
    this.route = [];
    this.selectedPOIId = null;
  }

  setPOIs(pois) {
    this.pois = Array.isArray(pois) ? pois : [];
  }

  setRoute(route, selectedPOIId = null) {
    this.route = Array.isArray(route) ? route : [];
    this.selectedPOIId = selectedPOIId;
  }

  normalizeBounds(bounds) {
    const minX = bounds?.min?.[0];
    const maxX = bounds?.max?.[0];
    const minZ = bounds?.min?.[2];
    const maxZ = bounds?.max?.[2];

    if ([minX, maxX, minZ, maxZ].every(Number.isFinite) && maxX > minX && maxZ > minZ) {
      return { minX, maxX, minZ, maxZ };
    }

    return {
      minX: FALLBACK_BOUNDS.min[0],
      maxX: FALLBACK_BOUNDS.max[0],
      minZ: FALLBACK_BOUNDS.min[2],
      maxZ: FALLBACK_BOUNDS.max[2],
    };
  }

  update() {
    const { canvas, context, camera, bounds } = this;
    const size = canvas.clientWidth;
    if (!size) return;

    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    const pixelSize = Math.round(size * pixelRatio);
    if (canvas.width !== pixelSize || canvas.height !== pixelSize) {
      canvas.width = pixelSize;
      canvas.height = pixelSize;
    }
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, size, size);

    const centerX = size / 2;
    const centerY = size / 2;
    const radius = size / 2 - 5;
    const sceneCenterX = (bounds.minX + bounds.maxX) / 2;
    const sceneCenterZ = (bounds.minZ + bounds.maxZ) / 2;
    const halfWidth = (bounds.maxX - bounds.minX) / 2;
    const halfDepth = (bounds.maxZ - bounds.minZ) / 2;
    const scale = (radius * 0.82) / Math.max(Math.hypot(halfWidth, halfDepth), 0.001);

    camera.getWorldDirection(this.forward);
    const heading = Math.atan2(-this.forward.x, -this.forward.z);
    const cosine = Math.cos(heading);
    const sine = Math.sin(heading);
    const mapPoint = (x, z) => {
      const dx = (x - sceneCenterX) * scale;
      const dz = (z - sceneCenterZ) * scale;
      return [
        centerX + dx * cosine - dz * sine,
        centerY + dx * sine + dz * cosine,
      ];
    };

    context.save();
    context.beginPath();
    context.arc(centerX, centerY, radius, 0, Math.PI * 2);
    context.clip();
    context.fillStyle = '#101820';
    context.fillRect(0, 0, size, size);

    const corners = [
      [bounds.minX, bounds.minZ],
      [bounds.maxX, bounds.minZ],
      [bounds.maxX, bounds.maxZ],
      [bounds.minX, bounds.maxZ],
    ].map(([x, z]) => mapPoint(x, z));
    context.beginPath();
    context.moveTo(...corners[0]);
    for (let i = 1; i < corners.length; i++) context.lineTo(...corners[i]);
    context.closePath();
    context.fillStyle = 'rgba(56, 189, 248, 0.12)';
    context.fill();
    context.strokeStyle = 'rgba(125, 211, 252, 0.7)';
    context.lineWidth = 1.5;
    context.stroke();

    context.beginPath();
    for (let division = 1; division < 4; division++) {
      const x = bounds.minX + (bounds.maxX - bounds.minX) * division / 4;
      const z = bounds.minZ + (bounds.maxZ - bounds.minZ) * division / 4;
      const verticalStart = mapPoint(x, bounds.minZ);
      const verticalEnd = mapPoint(x, bounds.maxZ);
      const horizontalStart = mapPoint(bounds.minX, z);
      const horizontalEnd = mapPoint(bounds.maxX, z);
      context.moveTo(...verticalStart);
      context.lineTo(...verticalEnd);
      context.moveTo(...horizontalStart);
      context.lineTo(...horizontalEnd);
    }
    context.strokeStyle = 'rgba(148, 163, 184, 0.2)';
    context.lineWidth = 1;
    context.stroke();

    const position = camera.position;
    const trailPosition = new THREE.Vector2(position.x, position.z);
    const now = performance.now();
    this.trail = this.trail.filter((point) => now - point.time < TRAIL_LIFETIME_MS);
    if (!this.lastTrailPosition || this.lastTrailPosition.distanceToSquared(trailPosition) >= 0.04) {
      this.trail.push({ x: position.x, z: position.z, time: now });
      this.lastTrailPosition = trailPosition;
      if (this.trail.length > 500) this.trail.splice(0, this.trail.length - 500);
    }

    if (this.trail.length > 1) {
      context.lineWidth = 2;
      context.lineCap = 'round';
      for (let index = 1; index < this.trail.length; index++) {
        const start = this.trail[index - 1];
        const end = this.trail[index];
        const [startX, startY] = mapPoint(start.x, start.z);
        const [endX, endY] = mapPoint(end.x, end.z);
        const alpha = Math.max(0, 1 - (now - end.time) / TRAIL_LIFETIME_MS) * 0.8;
        context.beginPath();
        context.moveTo(startX, startY);
        context.lineTo(endX, endY);
        context.strokeStyle = `rgba(34, 197, 94, ${alpha})`;
        context.stroke();
      }
    }

    if (this.route.length > 1) {
      context.beginPath();
      this.route.forEach(([x, z], index) => {
        const point = mapPoint(x, z);
        if (index === 0) context.moveTo(...point);
        else context.lineTo(...point);
      });
      context.strokeStyle = '#3b82f6';
      context.lineWidth = 3;
      context.lineJoin = 'round';
      context.lineCap = 'round';
      context.stroke();
    }

    this.pois.forEach((poi) => {
      if (!Array.isArray(poi.position) || poi.position.length < 3) return;
      const [x, y] = mapPoint(poi.position[0], poi.position[2]);
      const selected = poi.id === this.selectedPOIId;
      context.beginPath();
      context.arc(x, y, selected ? 4.5 : 3, 0, Math.PI * 2);
      context.fillStyle = '#ef4444';
      context.fill();
      context.strokeStyle = selected ? '#fff' : '#7f1d1d';
      context.lineWidth = selected ? 1.5 : 1;
      context.stroke();
    });

    const [playerX, playerY] = mapPoint(position.x, position.z);
    context.translate(playerX, playerY);
    context.beginPath();
    context.moveTo(0, -9);
    context.lineTo(6, 6);
    context.lineTo(0, 3);
    context.lineTo(-6, 6);
    context.closePath();
    context.fillStyle = '#f8fafc';
    context.fill();
    context.strokeStyle = '#0f172a';
    context.lineWidth = 1.5;
    context.stroke();
    context.restore();

    context.beginPath();
    context.arc(centerX, centerY, radius, 0, Math.PI * 2);
    context.strokeStyle = 'rgba(203, 213, 225, 0.55)';
    context.lineWidth = 1;
    context.stroke();
  }
}
