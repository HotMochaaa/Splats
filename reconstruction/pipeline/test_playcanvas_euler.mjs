import { pathToFileURL } from 'url';

const pcPath = 'C:\\Users\\abhij\\AppData\\Roaming\\npm\\node_modules\\@playcanvas\\splat-transform\\node_modules\\playcanvas\\build\\playcanvas.js';
await import(pathToFileURL(pcPath).href);
const pc = globalThis.pc;

// Our COLMAP Sim3d quaternion: qw qx qy qz
// From sim3d_transform.txt:
// scale=1.0 qw=0.5735236692 qx=0.0718457482 qy=0.0000000000 qz=-0.8160323458
// tx=-0.4807511212 ty=0.9002661954 tz=0.1808386284

// PlayCanvas Quat constructor takes (x, y, z, w)
const q = new pc.Quat(0.0718457482, 0.0, -0.8160323458, 0.5735236692);
const euler = new pc.Vec3();
q.getEulerAngles(euler);

console.log('PlayCanvas Euler Angles:');
console.log(`rx = ${euler.x.toFixed(6)} deg`);
console.log(`ry = ${euler.y.toFixed(6)} deg`);
console.log(`rz = ${euler.z.toFixed(6)} deg`);

// Verify reconstruct
const q_recon = new pc.Quat().setFromEulerAngles(euler.x, euler.y, euler.z);
console.log('Reconstructed Quat (x,y,z,w):', q_recon.x.toFixed(6), q_recon.y.toFixed(6), q_recon.z.toFixed(6), q_recon.w.toFixed(6));
console.log('Original Quat (x,y,z,w):     ', q.x.toFixed(6), q.y.toFixed(6), q.z.toFixed(6), q.w.toFixed(6));

// Check rotation of floor normal [-0.936028, -0.342141, -0.082410]
const m = new pc.Mat4();
m.setTRS(new pc.Vec3(-0.480751, 0.900266, 0.180839), q_recon, new pc.Vec3(1, 1, 1));
const n_old = new pc.Vec3(-0.936028, -0.342141, -0.082410);
const n_new = new pc.Vec3();
m.transformVector(n_old, n_new);
console.log('Transformed floor normal:', n_new.x.toFixed(6), n_new.y.toFixed(6), n_new.z.toFixed(6), '(Target: [0, 1, 0])');

// Check point 2 transformation
const p2_in = new pc.Vec3(0.44148754, -0.63002012, -1.5669356);
const p2_out = new pc.Vec3();
m.transformPoint(p2_in, p2_out);
console.log('Transformed point 2:', p2_out.x.toFixed(6), p2_out.y.toFixed(6), p2_out.z.toFixed(6));
console.log('Target COLMAP p2:    -1.033227 0.831709 -1.473608');
