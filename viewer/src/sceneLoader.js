import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as GaussianSplats3D from '@mkkellogg/gaussian-splats-3d';

export async function loadScene(sceneUrl, options = {}) {
  const config = await fetch(sceneUrl, { cache: 'no-store' }).then((r) => {
    if (!r.ok) throw new Error(`scene.json not found: ${sceneUrl} (${r.status})`);
    return r.json();
  });

  const baseUrl = sceneUrl.slice(0, sceneUrl.lastIndexOf('/') + 1);
  const root = new THREE.Group();
  root.name = `scene:${config.id ?? 'unknown'}`;
  const debug = { splatCount: null, splatError: null, model: null, splatFile: null };

  const urlParams = typeof location !== 'undefined' ? new URLSearchParams(location.search) : new URLSearchParams();
  const selectedModel = urlParams.get('model') || (config.id === '13th-floor' ? 'gate3' : null); // Default to gate3 (1.2M splats, extended full route)

  const selectedFormat = urlParams.get('format') || 'ksplat'; // 'ksplat' by default (50.5 MB), or 'ply' if explicitly requested
  const ext = selectedFormat === 'ply' ? '.ply' : '.ksplat';

  const assets = { ...(config.assets || {}) };
  if (config.id === '13th-floor') {
    if (selectedModel === 'gate3a' || selectedModel === 'gate3_alpha006' || selectedModel === 'variant_a') {
      assets.splat = `scene_gate3_alpha006${ext}`;
      debug.model = 'gate3a';
    } else if (selectedModel === 'gate3b' || selectedModel === 'gate3_alpha010' || selectedModel === 'variant_b') {
      assets.splat = `scene_gate3_alpha010${ext}`;
      debug.model = 'gate3b';
    } else if (selectedModel === 'gate3c' || selectedModel === 'gate3_alpha010_scale98' || selectedModel === 'variant_c') {
      assets.splat = `scene_gate3_alpha010_scale98${ext}`;
      debug.model = 'gate3c';
    } else {
      assets.splat = `scene_gate3_aligned_v2${ext}`;
      debug.model = 'gate3';
    }
  }
  debug.splatFile = assets.splat;

  const isPointsMode = urlParams.get('mode') === 'points' || (!assets.splat && !assets.mesh && Boolean(assets.points));

  if (isPointsMode) {
    const plyUrl = baseUrl + (assets.points || 'points.ply');
    console.log('[sceneLoader] Explicit colored-point fallback mode requested. Loading:', plyUrl);
    const pts = await loadPlyAsPoints(plyUrl, config);
    if (config.transform && config.transform.quaternion) {
      const tq = config.transform.quaternion;
      pts.quaternion.set(tq[0], tq[1], tq[2], tq[3]);
    }
    root.add(pts);
    const ptCount = pts.geometry?.attributes?.position?.count;
    debug.splatCount = Number.isFinite(ptCount) ? `${ptCount.toLocaleString()} colored points` : 'colored points';
  } else if (assets.mesh) {
    if (assets.mesh.endsWith('.glb') || assets.mesh.endsWith('.gltf')) {
      const gltf = await new GLTFLoader().loadAsync(baseUrl + assets.mesh);
      root.add(gltf.scene);
    } else {
      console.warn(`[sceneLoader] Non-GLTF mesh format ignored by GLTFLoader: ${assets.mesh}`);
    }
  } else if (assets.splat) {
    const q = (config.transform && config.transform.quaternion) || [0, 0, 0, 1];
    const cleanSplatPath = assets.splat.split('?')[0].toLowerCase();
    const fmt = cleanSplatPath.endsWith('.ksplat') ? GaussianSplats3D.SceneFormat.KSplat
      : cleanSplatPath.endsWith('.splat') ? GaussianSplats3D.SceneFormat.Splat
        : GaussianSplats3D.SceneFormat.Ply;
    const renderOpts = config.renderOptions || {};
    const gpuAcceleratedSort = renderOpts.gpuAcceleratedSort ?? false;
    const alphaThreshold = renderOpts.splatAlphaRemovalThreshold ?? 1;
    const hasShParam = urlParams.has('sh');
    const shDegree = hasShParam ? parseInt(urlParams.get('sh'), 10) : undefined;

    try {
      const viewerOpts = {
        gpuAcceleratedSort: gpuAcceleratedSort,
        sharedMemoryForWorkers: false,
        optimizeSplatData: false,
        sceneRevealMode: GaussianSplats3D.SceneRevealMode.Instant,
      };
      if (hasShParam) viewerOpts.sphericalHarmonicsDegree = shDegree;

      const dropIn = new GaussianSplats3D.DropInViewer(viewerOpts);
      let splatLoadUrl = baseUrl + assets.splat;
      let splatObjectUrl = null;

      if (fmt === GaussianSplats3D.SceneFormat.Ply) {
        const response = await fetch(splatLoadUrl, { cache: 'no-store' });
        if (!response.ok) {
          throw new Error(`PLY not found: ${splatLoadUrl} (${response.status})`);
        }
        const splatBlob = await response.blob();
        splatObjectUrl = URL.createObjectURL(splatBlob);
        splatLoadUrl = splatObjectUrl;
      }

      if (options.onProgress) {
        options.onProgress(0, '0%');
      }

      const sceneOpts = {
        format: fmt,
        showLoadingUI: false,
        splatAlphaRemovalThreshold: alphaThreshold,
        rotation: q,
        optimizeSplatData: false,
        progressiveLoad: false,
        onProgress: (percent, percentStr) => {
          if (options.onProgress) options.onProgress(percent, percentStr);
        }
      };
      if (hasShParam) sceneOpts.sphericalHarmonicsDegree = shDegree;

      try {
        await dropIn.addSplatScene(splatLoadUrl, sceneOpts);
      } finally {
        if (splatObjectUrl) URL.revokeObjectURL(splatObjectUrl);
      }

      root.add(dropIn);
      const mesh = dropIn.splatMesh;
      debug.splatCount = mesh && mesh.getSplatCount ? mesh.getSplatCount() : '?';
      console.log('[sceneLoader] 3D Gaussian Splat loaded, count =', debug.splatCount);
      if (options.onProgress) {
        options.onProgress(100, '100%');
      }
    } catch (e) {
      console.error('[sceneLoader] 3D Gaussian Splat load failed:', e);
      debug.splatError = e.message || String(e);
      throw e; // Fail loudly per user requirement!
    }
  } else {
    throw new Error("No asset specified in scene.json (assets.splat and assets.mesh are null). Please train or supply a 3DGS splat model.");
  }

  const showDebug = typeof location !== 'undefined'
    && new URLSearchParams(location.search).has('debug');
  if (config.bounds && showDebug) {
    const mn = new THREE.Vector3().fromArray(config.bounds.min);
    const mx = new THREE.Vector3().fromArray(config.bounds.max);
    root.add(new THREE.Box3Helper(new THREE.Box3(mn, mx), 0xff3355));
    root.add(new THREE.AxesHelper(mx.clone().sub(mn).length() * 0.2));
  }

  // Verification test cube removed per user request.

  return { config, root, debug };
}

async function loadPlyAsPoints(url, config) {
  const text = await fetch(url).then((r) => {
    if (!r.ok) throw new Error(`ply not found: ${url} (${r.status})`);
    return r.text();
  });

  const lines = text.split(/\r?\n/);
  let isAscii = false;
  let count = 0;
  let headerEnded = false;
  const props = [];

  for (let i = 0; i < lines.length; i++) {
    const l = lines[i].trim();
    if (l === 'format ascii 1.0') isAscii = true;
    else if (l.startsWith('element vertex')) count = parseInt(l.split(/\s+/)[2], 10);
    else if (l.startsWith('property')) props.push(l.split(/\s+/)[2]);
    else if (l === 'end_header') {
      headerEnded = true;
      lines.splice(0, i + 1);
      break;
    }
  }

  const pos = [], col = [], siz = [], alp = [];
  const ix = props.indexOf('x'), iy = props.indexOf('y'), iz = props.indexOf('z');
  const ir = props.indexOf('red'), ig = props.indexOf('green'), ib = props.indexOf('blue');

  for (let i = 0; i < lines.length; i++) {
    const parts = lines[i].trim().split(/\s+/);
    if (parts.length < 3) continue;
    const x = parseFloat(parts[ix]), y = parseFloat(parts[iy]), z = parseFloat(parts[iz]);
    if (isNaN(x) || isNaN(y) || isNaN(z)) continue;
    pos.push(x, y, z);
    const r = ir >= 0 ? parseInt(parts[ir], 10) / 255.0 : 0.8;
    const g = ig >= 0 ? parseInt(parts[ig], 10) / 255.0 : 0.8;
    const b = ib >= 0 ? parseInt(parts[ib], 10) / 255.0 : 0.8;
    col.push(r, g, b);
    siz.push(0.3);
    alp.push(1.0);
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('aColor', new THREE.Float32BufferAttribute(col, 3));
  geo.setAttribute('aSize', new THREE.Float32BufferAttribute(siz, 1));
  geo.setAttribute('aAlpha', new THREE.Float32BufferAttribute(alp, 1));

  const mat = new THREE.ShaderMaterial({
    uniforms: { uViewportHeight: { value: window.innerHeight } },
    transparent: true,
    depthWrite: false,
    depthTest: true,
    blending: THREE.NormalBlending,
    vertexShader: `
      attribute vec3 aColor;
      attribute float aSize;
      attribute float aAlpha;
      uniform float uViewportHeight;
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        vColor = aColor; vAlpha = aAlpha;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * mv;
        float projFactor = uViewportHeight * 0.5 * projectionMatrix[1][1];
        gl_PointSize = clamp(aSize * projFactor / -mv.z, 4.0, 64.0);
      }`,
    fragmentShader: `
      varying vec3 vColor;
      varying float vAlpha;
      void main() {
        vec2 d = gl_PointCoord - vec2(0.5);
        float r2 = dot(d, d) * 4.0;
        float a = exp(-3.0 * r2) * vAlpha;
        if (a < 0.05) discard;
        gl_FragColor = vec4(vColor, a);
      }`,
  });

  const points = new THREE.Points(geo, mat);
  points.name = 'splat-points';
  points.frustumCulled = false;
  return points;
}

function buildPlaceholderRoom(config) {
  const group = new THREE.Group();
  group.name = 'placeholder-room';

  const b = config.bounds || { min: [-6, 0, -6], max: [6, 3.2, 6] };
  const min = new THREE.Vector3().fromArray(b.min);
  const max = new THREE.Vector3().fromArray(b.max);
  const w = max.x - min.x;
  const d = max.z - min.z;
  const h = max.y - min.y;
  const cx = (min.x + max.x) / 2;
  const cz = (min.z + max.z) / 2;

  const floorTex = makeCheckerTexture();
  floorTex.wrapS = floorTex.wrapT = THREE.RepeatWrapping;
  floorTex.repeat.set(w / 2, d / 2);

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(w, d),
    new THREE.MeshStandardMaterial({ map: floorTex, roughness: 0.9, metalness: 0.0 })
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(cx, min.y, cz);
  group.add(floor);

  const ceiling = new THREE.Mesh(
    new THREE.PlaneGeometry(w, d),
    new THREE.MeshStandardMaterial({ color: 0x1b2027, roughness: 1.0, side: THREE.DoubleSide })
  );
  ceiling.rotation.x = Math.PI / 2;
  ceiling.position.set(cx, max.y, cz);
  group.add(ceiling);

  const wallMat = new THREE.MeshStandardMaterial({ color: 0x3a4453, roughness: 0.95, side: THREE.DoubleSide });
  const addWall = (ww, hh, x, y, z, ry) => {
    const wall = new THREE.Mesh(new THREE.PlaneGeometry(ww, hh), wallMat);
    wall.position.set(x, y, z);
    wall.rotation.y = ry;
    group.add(wall);
  };
  const midY = (min.y + max.y) / 2;
  addWall(w, h, cx, midY, min.z, 0);
  addWall(w, h, cx, midY, max.z, Math.PI);
  addWall(d, h, min.x, midY, cz, Math.PI / 2);
  addWall(d, h, max.x, midY, cz, -Math.PI / 2);

  const props = [
    { c: 0xe06c75, pos: [cx - 2.5, min.y + 0.5, cz - 1.5], size: [1, 1, 1] },
    { c: 0x61afef, pos: [cx + 2.2, min.y + 0.75, cz + 1.0], size: [0.8, 1.5, 0.8] },
    { c: 0x98c379, pos: [cx + 0.5, min.y + 0.3, cz - 2.6], size: [1.6, 0.6, 0.6] },
    { c: 0xe5c07b, pos: [cx - 1.2, min.y + 1.1, cz + 2.4], size: [0.6, 2.2, 0.6] },
  ];
  for (const p of props) {
    const m = new THREE.Mesh(
      new THREE.BoxGeometry(...p.size),
      new THREE.MeshStandardMaterial({ color: p.c, roughness: 0.6 })
    );
    m.position.set(...p.pos);
    group.add(m);
  }

  group.add(new THREE.HemisphereLight(0xbfd4ff, 0x202830, 0.7));
  const key = new THREE.DirectionalLight(0xffffff, 1.1);
  key.position.set(cx + 3, max.y + 2, cz + 3);
  group.add(key);
  const fill = new THREE.PointLight(0xfff2d8, 0.6, Math.max(w, d) * 1.5);
  fill.position.set(cx, max.y - 0.4, cz);
  group.add(fill);

  return group;
}

function makeCheckerTexture(size = 256, squares = 8) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const step = size / squares;
  for (let y = 0; y < squares; y++) {
    for (let x = 0; x < squares; x++) {
      ctx.fillStyle = (x + y) % 2 === 0 ? '#2a323c' : '#222a33';
      ctx.fillRect(x * step, y * step, step, step);
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
