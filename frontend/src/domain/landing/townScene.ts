// Illustration 3D de la landing : un village se construit au fil du défilement.
// Tout est procédural et déterministe (aucun asset téléchargé), calculé dans le
// navigateur du visiteur. C'est une illustration : la vraie construction se
// suit dans le studio, révision par révision.
import * as THREE from "three";

export interface TownSceneOptions {
  reducedMotion: boolean;
  lowPower: boolean;
}

export interface TownScene {
  /** Avancement du récit, 0 (plan) → 1 (rue jouable, au crépuscule). */
  setProgress(p: number): void;
  setPointer(x: number, y: number): void;
  resize(width: number, height: number): void;
  start(): void;
  stop(): void;
  dispose(): void;
}

// ---------- utilitaires ----------
const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v);
const range = (p: number, a: number, b: number) => clamp01((p - a) / (b - a));
const smooth = (t: number) => t * t * (3 - 2 * t);
const easeOutBack = (t: number) => {
  const c1 = 1.4;
  const c3 = c1 + 1;
  return t <= 0 ? 0 : t >= 1 ? 1 : 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
};

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash2(x: number, y: number) {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return s - Math.floor(s);
}
function valueNoise(x: number, y: number) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = smooth(x - xi);
  const yf = smooth(y - yi);
  const a = hash2(xi, yi);
  const b = hash2(xi + 1, yi);
  const c = hash2(xi, yi + 1);
  const d = hash2(xi + 1, yi + 1);
  return a + (b - a) * xf + (c - a) * yf + (a - b - c + d) * xf * yf;
}
function fbm(x: number, y: number) {
  let v = 0;
  let amp = 0.5;
  let f = 1;
  for (let i = 0; i < 5; i++) {
    v += amp * valueNoise(x * f, y * f);
    f *= 2.03;
    amp *= 0.5;
  }
  return v;
}

const TOWN_R = 30; // rayon du village (plat)
const WORLD = 220;

/** Hauteur finale du terrain : île vallonnée, village à plat au centre. */
export function terrainHeight(x: number, z: number): number {
  const r = Math.hypot(x, z);
  const island = 1 - smooth(clamp01((r - 55) / 50)); // 1 au centre → 0 au large
  const hills = Math.pow(fbm(x * 0.018 + 3.1, z * 0.018 - 1.7), 1.6) * 34;
  const ridge = smooth(clamp01((r - TOWN_R) / 30)); // 0 dans le village
  const h = hills * ridge * island - 5.5 * (1 - island);
  return Math.max(-6, h);
}

// ---------- palettes / images-clés ----------
interface Mood {
  top: THREE.Color;
  horizon: THREE.Color;
  bottom: THREE.Color;
  sun: THREE.Color;
  sunIntensity: number;
  hemiSky: THREE.Color;
  hemiGround: THREE.Color;
  hemiIntensity: number;
  sunDir: THREE.Vector3;
  fogDensity: number;
  exposure: number;
}
const mood = (o: {
  top: string; horizon: string; bottom: string; sun: string; sunI: number;
  hs: string; hg: string; hi: number; dir: [number, number, number]; fog: number; exp: number;
}): Mood => ({
  top: new THREE.Color(o.top), horizon: new THREE.Color(o.horizon), bottom: new THREE.Color(o.bottom),
  sun: new THREE.Color(o.sun), sunIntensity: o.sunI,
  hemiSky: new THREE.Color(o.hs), hemiGround: new THREE.Color(o.hg), hemiIntensity: o.hi,
  sunDir: new THREE.Vector3(...o.dir).normalize(), fogDensity: o.fog, exposure: o.exp,
});
// plan (nuit bleue) → plein jour → heure dorée
const MOODS: Array<[number, Mood]> = [
  [0.0, mood({ top: "#03070d", horizon: "#0b2233", bottom: "#02050a", sun: "#7fd3ff", sunI: 0.6, hs: "#3b6c8f", hg: "#0a1218", hi: 0.55, dir: [0.4, 0.9, 0.3], fog: 0.0042, exp: 1.0 })],
  [0.42, mood({ top: "#0b2540", horizon: "#4f88a8", bottom: "#0a1520", sun: "#dbeeff", sunI: 1.6, hs: "#9cc4e4", hg: "#33403a", hi: 0.7, dir: [0.5, 0.8, 0.25], fog: 0.0038, exp: 1.0 })],
  [0.66, mood({ top: "#2d6fb8", horizon: "#cfe4f2", bottom: "#6f8794", sun: "#fff4e2", sunI: 3.0, hs: "#bcdcff", hg: "#5d5a45", hi: 0.9, dir: [0.55, 0.75, 0.35], fog: 0.0028, exp: 1.0 })],
  [0.86, mood({ top: "#24467e", horizon: "#f4b179", bottom: "#4f4a52", sun: "#ffb46b", sunI: 2.6, hs: "#8fa6d6", hg: "#5a4636", hi: 0.75, dir: [0.85, 0.28, 0.35], fog: 0.0042, exp: 1.05 })],
  [1.0, mood({ top: "#141e44", horizon: "#ff8c55", bottom: "#2c2733", sun: "#ff9a5a", sunI: 1.9, hs: "#8a97d0", hg: "#6a4a3a", hi: 1.05, dir: [0.9, 0.16, 0.3], fog: 0.005, exp: 1.1 })],
];
function moodAt(p: number, out: Mood) {
  let i = 0;
  while (i < MOODS.length - 2 && p > MOODS[i + 1][0]) i++;
  const [pa, a] = MOODS[i];
  const [pb, b] = MOODS[i + 1];
  const t = smooth(range(p, pa, pb));
  out.top.copy(a.top).lerp(b.top, t);
  out.horizon.copy(a.horizon).lerp(b.horizon, t);
  out.bottom.copy(a.bottom).lerp(b.bottom, t);
  out.sun.copy(a.sun).lerp(b.sun, t);
  out.sunIntensity = a.sunIntensity + (b.sunIntensity - a.sunIntensity) * t;
  out.hemiSky.copy(a.hemiSky).lerp(b.hemiSky, t);
  out.hemiGround.copy(a.hemiGround).lerp(b.hemiGround, t);
  out.hemiIntensity = a.hemiIntensity + (b.hemiIntensity - a.hemiIntensity) * t;
  out.sunDir.copy(a.sunDir).lerp(b.sunDir, t).normalize();
  out.fogDensity = a.fogDensity + (b.fogDensity - a.fogDensity) * t;
  out.exposure = a.exposure + (b.exposure - a.exposure) * t;
}

// ---------- trajectoire caméra ----------
// [progrès, position, cible]
const SHOTS: Array<[number, [number, number, number], [number, number, number]]> = [
  [0.0, [0, 120, 150], [0, 0, 0]],
  [0.16, [-120, 62, 80], [0, 2, 0]],
  [0.34, [-70, 44, -55], [0, 3, 0]],
  [0.52, [42, 30, -58], [0, 5, 0]],
  [0.7, [58, 16, 20], [6, 4, -2]],
  [0.86, [9, 10, 40], [0, 4, 0]],
  [1.0, [0.5, 1.75, 31], [0, 3.6, -10]],
];
const camCurve = new THREE.CatmullRomCurve3(SHOTS.map((s) => new THREE.Vector3(...s[1])), false, "centripetal");
const tgtCurve = new THREE.CatmullRomCurve3(SHOTS.map((s) => new THREE.Vector3(...s[2])), false, "centripetal");
/** progrès du récit → paramètre de courbe (les plans sont espacés en progrès, pas en distance). */
function shotParam(p: number) {
  const n = SHOTS.length - 1;
  for (let i = 0; i < n; i++) {
    const [pa] = SHOTS[i];
    const [pb] = SHOTS[i + 1];
    if (p <= pb || i === n - 1) return (i + smooth(range(p, pa, pb))) / n;
  }
  return 1;
}

// ---------- géométrie du village ----------
interface Building {
  x: number; z: number; w: number; d: number; h: number; yaw: number;
  delay: number; color: THREE.Color; roof: "hip" | "flat"; roofColor: THREE.Color;
}
interface Road { x: number; z: number; len: number; wid: number; yaw: number; delay: number }
interface Tree { x: number; y: number; z: number; s: number; kind: 0 | 1; delay: number; color: THREE.Color }

const PLASTER = ["#efe6d6", "#e9d2a6", "#f3ece2", "#e3b98c", "#e8c9c0", "#d9dfe0", "#f1dcb5", "#e6d8c2"];
const TERRACOTTA = ["#b5532f", "#a8482a", "#c0643a", "#9e4a2e", "#b86a45"];

// pas d'arbre sur la trajectoire de la caméra (ni en portrait, où elle recule)
const PATH_SAMPLES = Array.from({ length: 80 }, (_, i) => camCurve.getPoint(i / 79));
function nearCameraPath(x: number, y: number, z: number) {
  for (const c of PATH_SAMPLES) {
    if (y + 7 < c.y - 1) continue;
    for (const k of [1, 1.25]) {
      const px = c.x * k;
      const pz = c.z * k;
      if ((px - x) ** 2 + (pz - z) ** 2 < 12 * 12) return true;
    }
  }
  return false;
}

function layoutTown(lowPower: boolean) {
  const rnd = mulberry32(20261213);
  const buildings: Building[] = [];
  const roads: Road[] = [];
  const cell = 18; // îlot + rue
  const street = 4.5;
  const grid = Math.ceil(TOWN_R / cell) + 1;
  const yaw = 0; // grille alignée : l'avenue x=0 est la rue de la fin du récit
  // rues : lignes de la grille, décalées pour qu'une avenue passe par x = 0
  for (let i = -grid; i <= grid; i++) {
    const c = i * cell;
    const halfLen = Math.sqrt(Math.max(0, (TOWN_R + 6) ** 2 - c * c));
    if (halfLen < 4) continue;
    const delay = Math.abs(i) / (grid + 1);
    roads.push({ x: c, z: 0, len: halfLen * 2, wid: street, yaw: 0, delay });
    roads.push({ x: 0, z: c, len: halfLen * 2, wid: street, yaw: Math.PI / 2, delay: delay * 0.9 + 0.05 });
  }
  // îlots : entre deux rues, centrés sur (i + 0.5) * cell
  for (let i = -grid; i < grid; i++) {
    for (let j = -grid; j < grid; j++) {
      const cx = (i + 0.5) * cell;
      const cz = (j + 0.5) * cell;
      const r = Math.hypot(cx, cz);
      if (r > TOWN_R) continue;
      if ((i === 0 || i === -1) && j === 0) continue; // place, de part et d'autre de l'avenue
      const inner = cell - street - 1.5; // trottoirs de 0,75 m
      // îlot en 3 × 3 parcelles jointives autour d'une cour
      const nx = 3;
      const nz = 3;
      for (let a = 0; a < nx; a++) {
        for (let b = 0; b < nz; b++) {
          if (a === 1 && b === 1) continue; // cour
          if (rnd() < 0.05) continue;
          const pw = inner / nx;
          const pd = inner / nz;
          const w = pw * (0.86 + rnd() * 0.12);
          const d = pd * (0.86 + rnd() * 0.12);
          const x = cx - inner / 2 + pw * (a + 0.5);
          const z = cz - inner / 2 + pd * (b + 0.5);
          const centre = 1 - r / TOWN_R;
          const floors = 1 + Math.floor(rnd() * 1.8 + centre * 2.2);
          const h = floors * 3.1 + 0.4;
          const roof = rnd() < 0.2 ? "flat" : "hip";
          buildings.push({
            x, z, w, d, h, yaw,
            delay: clamp01(r / TOWN_R * 0.75 + rnd() * 0.25),
            color: new THREE.Color(PLASTER[Math.floor(rnd() * PLASTER.length)]),
            roof,
            roofColor: new THREE.Color(TERRACOTTA[Math.floor(rnd() * TERRACOTTA.length)]),
          });
        }
      }
    }
  }
  // arbres : collines autour du village + alignements de l'avenue
  const trees: Tree[] = [];
  const target = lowPower ? 260 : 620;
  let guard = 0;
  while (trees.length < target && guard++ < target * 30) {
    const ang = rnd() * Math.PI * 2;
    const rad = TOWN_R + 6 + Math.pow(rnd(), 0.8) * 62;
    const x = Math.cos(ang) * rad;
    const z = Math.sin(ang) * rad;
    const y = terrainHeight(x, z);
    if (y < 0.6) continue;
    if (z > 22 && Math.abs(x) < 34) continue; // couloir de la caméra
    if (nearCameraPath(x, y, z)) continue;
    const slope = Math.abs(terrainHeight(x + 1, z) - y) + Math.abs(terrainHeight(x, z + 1) - y);
    if (slope > 1.6 && rnd() < 0.7) continue;
    if (fbm(x * 0.05, z * 0.05) < 0.42 && rnd() < 0.75) continue; // bosquets
    const kind = rnd() < 0.35 ? 1 : 0; // 1 = cyprès
    trees.push({
      x, y, z, s: 0.8 + rnd() * 0.7, kind,
      delay: clamp01((rad - TOWN_R) / 70 * 0.7 + rnd() * 0.3),
      color: new THREE.Color().setHSL(0.24 + rnd() * 0.08, 0.38 + rnd() * 0.2, 0.2 + rnd() * 0.1),
    });
  }
  // clocher sur la place
  buildings.push({ x: -13, z: 13, w: 4.2, d: 4.2, h: 19, yaw: 0, delay: 0.5, color: new THREE.Color("#e2cfa8"),
    roof: "hip", roofColor: new THREE.Color("#9e4a2e") });
  // arbres de la place (îlots (±9, 9) laissés libres)
  for (const [x, z] of [[-14, 4.5], [-4.5, 14], [5, 4.5], [5, 14], [14, 4.5], [14, 14]]) {
    trees.push({ x, y: 0, z, s: 0.7, kind: 0, delay: 0.2, color: new THREE.Color("#3f6b34") });
  }
  return { buildings, roads, trees };
}

// ---------- scène ----------
export function createTownScene(canvas: HTMLCanvasElement, opts: TownSceneOptions): TownScene {
  const { lowPower, reducedMotion } = opts;
  const renderer = new THREE.WebGLRenderer({
    canvas, antialias: !lowPower, alpha: false, powerPreference: "high-performance",
    failIfMajorPerformanceCaveat: false,
  });
  let dpr = Math.min(window.devicePixelRatio || 1, lowPower ? 1 : 1.6);
  renderer.setPixelRatio(dpr);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  let shadows = !lowPower;
  renderer.shadowMap.enabled = shadows;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  const scene = new THREE.Scene();
  const fog = new THREE.FogExp2(0x0b2233, 0.004);
  scene.fog = fog;
  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.3, 900);

  const disposables: Array<{ dispose(): void }> = [];
  const track = <T extends { dispose(): void }>(o: T) => { disposables.push(o); return o; };

  // --- ciel ---
  const skyUniforms = {
    uTop: { value: new THREE.Color() },
    uHorizon: { value: new THREE.Color() },
    uBottom: { value: new THREE.Color() },
    uSunDir: { value: new THREE.Vector3(0, 1, 0) },
    uSun: { value: new THREE.Color() },
    uStars: { value: 1 },
  };
  const sky = new THREE.Mesh(
    track(new THREE.SphereGeometry(600, 32, 16)),
    track(new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false, uniforms: skyUniforms,
      vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); vec4 p = projectionMatrix * modelViewMatrix * vec4(position,1.0); gl_Position = p.xyww; }`,
      fragmentShader: `
        uniform vec3 uTop, uHorizon, uBottom, uSun, uSunDir; uniform float uStars; varying vec3 vDir;
        float h(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,45.164))) * 43758.5453); }
        void main(){
          float y = vDir.y;
          vec3 c = y > 0.0 ? mix(uHorizon, uTop, pow(clamp(y,0.0,1.0), 0.55)) : mix(uHorizon, uBottom, pow(clamp(-y*3.0,0.0,1.0),0.6));
          float sd = max(dot(normalize(vDir), normalize(uSunDir)), 0.0);
          c += uSun * (pow(sd, 900.0) * 6.0 + pow(sd, 12.0) * 0.35);
          vec3 q = floor(vDir * 420.0);
          float s = step(0.9975, h(q)) * smoothstep(0.05, 0.5, y) * uStars;
          c += vec3(s) * 0.9;
          gl_FragColor = vec4(c, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    })),
  );
  sky.frustumCulled = false;
  scene.add(sky);

  // --- lumières ---
  const hemi = new THREE.HemisphereLight(0xffffff, 0x223322, 0.7);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffffff, 2);
  sun.castShadow = shadows;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -60;
  sun.shadow.camera.right = 60;
  sun.shadow.camera.top = 60;
  sun.shadow.camera.bottom = -60;
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 260;
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.04;
  scene.add(sun, sun.target);

  // --- uniforms partagés de construction ---
  const build = {
    uGrow: { value: 0 }, // relief
    uMix: { value: 0 }, // greybox → matières
    uNight: { value: 0 }, // fenêtres allumées
    uScan: { value: 0 }, // rayon de l'onde de construction
    uScanOn: { value: 0 },
  };
  const GREY = new THREE.Color("#8fa3b3");
  const BLUE = new THREE.Color("#5fd4ff");

  // --- grille de plan ---
  const grid = new THREE.GridHelper(WORLD, 88, 0x2fb6e6, 0x1a5a75);
  const gridMat = grid.material as THREE.LineBasicMaterial;
  gridMat.transparent = true;
  gridMat.depthWrite = false;
  gridMat.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader.replace("void main() {", "varying float vRad;\nvoid main() {")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\n vRad = length(position.xz);");
    radialFade(shader);
  };
  grid.position.y = 0.05;
  track(grid.geometry);
  track(gridMat);
  scene.add(grid);

  // --- terrain ---
  const seg = lowPower ? 110 : 180;
  const terrainGeo = track(new THREE.PlaneGeometry(WORLD, WORLD, seg, seg));
  terrainGeo.rotateX(-Math.PI / 2);
  {
    const pos = terrainGeo.attributes.position as THREE.BufferAttribute;
    const colors = new Float32Array(pos.count * 3);
    const c = new THREE.Color();
    const sand = new THREE.Color("#d9c18f");
    const grass = new THREE.Color("#6f8a43");
    const dry = new THREE.Color("#a49155");
    const rock = new THREE.Color("#8c8173");
    const paving = new THREE.Color("#cdb895");
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      const y = terrainHeight(x, z);
      pos.setY(i, y);
      const r = Math.hypot(x, z);
      const n = fbm(x * 0.08, z * 0.08);
      if (r < TOWN_R + 3) c.copy(paving).offsetHSL(0, 0, (n - 0.5) * 0.06);
      else if (y < 1.6) c.copy(sand);
      else if (y > 20) c.copy(rock).lerp(dry, n * 0.5);
      else c.copy(grass).lerp(dry, clamp01(n * 1.4 - 0.3));
      colors[i * 3] = c.r;
      colors[i * 3 + 1] = c.g;
      colors[i * 3 + 2] = c.b;
    }
    terrainGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    terrainGeo.computeVertexNormals();
  }
  const growVertex = (shader: THREE.WebGLProgramParametersWithUniforms) => {
    shader.uniforms.uGrow = build.uGrow;
    shader.vertexShader = shader.vertexShader.replace(
      "#include <begin_vertex>",
      "#include <begin_vertex>\n vRad = length(position.xz);\n transformed.y = transformed.y > 0.0 ? transformed.y * uGrow : mix(0.0, transformed.y, uGrow);",
    ).replace("void main() {", "uniform float uGrow; varying float vRad;\nvoid main() {");
  };
  // efface le bord carré du plan : fondu radial du fil de fer et de la grille
  const radialFade = (shader: THREE.WebGLProgramParametersWithUniforms) => {
    shader.fragmentShader = shader.fragmentShader
      .replace("void main() {", "varying float vRad;\nvoid main() {")
      .replace("#include <opaque_fragment>", "diffuseColor.a *= 1.0 - smoothstep(62.0, 104.0, vRad);\n#include <opaque_fragment>");
  };
  const terrainMat = track(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, metalness: 0, transparent: true }));
  terrainMat.onBeforeCompile = (shader) => {
    growVertex(shader);
    shader.uniforms.uMix = build.uMix;
    shader.uniforms.uGrey = { value: GREY };
    shader.fragmentShader = shader.fragmentShader
      .replace("void main() {", "uniform float uMix; uniform vec3 uGrey;\nvoid main() {")
      .replace("#include <color_fragment>", "#include <color_fragment>\n diffuseColor.rgb = mix(uGrey * 0.75, diffuseColor.rgb, uMix);");
  };
  const terrain = new THREE.Mesh(terrainGeo, terrainMat);
  terrain.receiveShadow = true;
  scene.add(terrain);
  const wireMat = track(new THREE.MeshBasicMaterial({ color: BLUE, wireframe: true, transparent: true, opacity: 0, depthWrite: false, fog: true }));
  wireMat.onBeforeCompile = (shader) => {
    growVertex(shader);
    radialFade(shader);
  };
  const wire = new THREE.Mesh(terrainGeo, wireMat);
  wire.position.y = 0.04;
  scene.add(wire);

  // --- eau ---
  const waterMat = track(new THREE.MeshStandardMaterial({ color: "#1d5f79", roughness: 0.18, metalness: 0.1, transparent: true, opacity: 0 }));
  const water = new THREE.Mesh(track(new THREE.CircleGeometry(WORLD * 1.4, 64)), waterMat);
  water.rotation.x = -Math.PI / 2;
  water.position.y = -0.4;
  scene.add(water);

  // --- village ---
  const town = layoutTown(lowPower);
  const dummy = new THREE.Object3D();
  const tmpColor = new THREE.Color();

  // rues
  const roadMat = track(new THREE.MeshStandardMaterial({ color: "#5d5a57", roughness: 0.9, transparent: true }));
  const roads = new THREE.InstancedMesh(track(new THREE.BoxGeometry(1, 0.12, 1)), roadMat, town.roads.length);
  roads.receiveShadow = true;
  scene.add(roads);

  // bâtiments, avec fenêtres procédurales (allumées au crépuscule)
  const boxGeo = track(new THREE.BoxGeometry(1, 1, 1));
  boxGeo.translate(0, 0.5, 0);
  const wallMat = track(new THREE.MeshStandardMaterial({ roughness: 0.85, metalness: 0 }));
  wallMat.onBeforeCompile = (shader) => {
    shader.uniforms.uMix = build.uMix;
    shader.uniforms.uNight = build.uNight;
    shader.vertexShader = shader.vertexShader
      .replace("void main() {", "varying vec3 vWPos; varying vec3 vWNor; varying float vTop;\nvoid main() {")
      .replace("#include <project_vertex>", `#include <project_vertex>
        mat4 wm = modelMatrix * instanceMatrix;
        vWPos = (wm * vec4(transformed, 1.0)).xyz;
        vWNor = normalize(mat3(wm) * objectNormal);
        vTop = (wm * vec4(0.0, 1.0, 0.0, 1.0)).y;`);
    shader.fragmentShader = shader.fragmentShader
      .replace("void main() {", `uniform float uMix; uniform float uNight; varying vec3 vWPos; varying vec3 vWNor; varying float vTop;
        float wh(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 15731.743); }
        void main() {`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        float wallMask = 1.0 - step(0.5, abs(vWNor.y));
        vec2 t2 = normalize(vec2(-vWNor.z, vWNor.x));
        float u = dot(vWPos.xz, t2);
        float v = vWPos.y;
        float cu = floor(u / 2.3); float cv = floor((v - 0.4) / 3.1);
        float fu = fract(u / 2.3); float fv = fract((v - 0.4) / 3.1);
        float win = step(0.3, fu) * step(fu, 0.7) * step(0.3, fv) * step(fv, 0.78) * step(1.0, v) * step(v, vTop - 0.8) * wallMask;
        float lit = step(0.42, wh(vec2(cu, cv) + floor(vWPos.xz * 0.02) * 7.0));
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.08, 0.1, 0.13), win * uMix * 0.85);
        float glow = win * lit * uNight;`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        totalEmissiveRadiance += vec3(1.0, 0.62, 0.3) * glow * (0.55 + 0.6 * wh(vec2(cv, cu)));`);
  };
  const walls = new THREE.InstancedMesh(boxGeo, wallMat, town.buildings.length);
  walls.castShadow = true;
  walls.receiveShadow = true;
  walls.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(town.buildings.length * 3), 3);
  scene.add(walls);
  // arêtes lumineuses du greybox (phase « volumes »)
  const edgeMat = track(new THREE.MeshBasicMaterial({ color: BLUE, wireframe: true, transparent: true, opacity: 0, depthWrite: false }));
  const edges = new THREE.InstancedMesh(boxGeo, edgeMat, town.buildings.length);
  scene.add(edges);

  // toits en croupe
  const hipGeo = track(new THREE.ConeGeometry(Math.SQRT1_2, 1, 4, 1));
  hipGeo.rotateY(Math.PI / 4);
  hipGeo.translate(0, 0.5, 0);
  const roofMat = track(new THREE.MeshStandardMaterial({ roughness: 0.75, flatShading: true }));
  const hipped = town.buildings.filter((b) => b.roof === "hip");
  const roofs = new THREE.InstancedMesh(hipGeo, roofMat, hipped.length);
  roofs.castShadow = true;
  roofs.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(hipped.length * 3), 3);
  scene.add(roofs);
  // acrotères des toits plats
  const flat = town.buildings.filter((b) => b.roof === "flat");
  const parapets = new THREE.InstancedMesh(boxGeo, roofMat, flat.length);
  parapets.castShadow = true;
  parapets.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(flat.length * 3), 3);
  scene.add(parapets);

  // fontaine sur la place
  const fountainMat = track(new THREE.MeshStandardMaterial({ color: "#d8cfc0", roughness: 0.7 }));
  const fountain = new THREE.Group();
  const basin = new THREE.Mesh(track(new THREE.CylinderGeometry(3.2, 3.4, 0.8, 28)), fountainMat);
  basin.position.y = 0.4;
  const column = new THREE.Mesh(track(new THREE.CylinderGeometry(0.35, 0.5, 2.6, 12)), fountainMat);
  column.position.y = 1.3;
  const pool = new THREE.Mesh(track(new THREE.CylinderGeometry(2.9, 2.9, 0.1, 28)), track(new THREE.MeshStandardMaterial({ color: "#3c8fae", roughness: 0.1 })));
  pool.position.y = 0.78;
  fountain.add(basin, column, pool);
  fountain.position.set(-9, 0, 9);
  basin.castShadow = column.castShadow = true;
  scene.add(fountain);

  // arbres
  const crownGeo = track(new THREE.IcosahedronGeometry(1.6, 0));
  crownGeo.translate(0, 3.4, 0);
  const cypressGeo = track(new THREE.ConeGeometry(0.9, 5.2, 7));
  cypressGeo.translate(0, 3.8, 0);
  const trunkGeo = track(new THREE.CylinderGeometry(0.16, 0.24, 2.2, 6));
  trunkGeo.translate(0, 1.1, 0);
  const leafMat = track(new THREE.MeshStandardMaterial({ roughness: 0.9, flatShading: true }));
  const trunkMat = track(new THREE.MeshStandardMaterial({ color: "#5a4330", roughness: 1 }));
  const pines = town.trees.filter((t) => t.kind === 0);
  const cypresses = town.trees.filter((t) => t.kind === 1);
  const crowns = new THREE.InstancedMesh(crownGeo, leafMat, pines.length);
  const cones = new THREE.InstancedMesh(cypressGeo, leafMat, cypresses.length);
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, town.trees.length);
  for (const m of [crowns, cones, trunks]) {
    m.castShadow = true;
    scene.add(m);
  }
  crowns.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(pines.length * 3), 3);
  cones.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(cypresses.length * 3), 3);

  // lampadaires de l'avenue (points chauds au crépuscule)
  const lampMat = track(new THREE.MeshBasicMaterial({ color: "#ffb35c", transparent: true, opacity: 0, fog: false }));
  const lampGeo = track(new THREE.SphereGeometry(0.09, 8, 6));
  const lampCount = Math.floor((TOWN_R * 2) / 9) * 2;
  const lamps = new THREE.InstancedMesh(lampGeo, lampMat, lampCount);
  {
    let k = 0;
    for (let z = -TOWN_R + 2; z <= TOWN_R && k < lampCount; z += 9) {
      for (const side of [-1, 1]) {
        if (k >= lampCount) break;
        dummy.position.set(side * 2.55, 4.2, z + 4.5);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.setScalar(1);
        dummy.updateMatrix();
        lamps.setMatrixAt(k++, dummy.matrix);
      }
    }
    lamps.count = k;
  }
  scene.add(lamps);
  // lumière chaude de l'avenue, au crépuscule seulement
  const streetLights = [6, 18, 30].map((z) => {
    const l = new THREE.PointLight(0xffa860, 0, 22, 1.6);
    l.position.set(0, 4, z);
    scene.add(l);
    return l;
  });

  // onde de construction
  const scanMat = track(new THREE.MeshBasicMaterial({ color: BLUE, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
  const scan = new THREE.Mesh(track(new THREE.RingGeometry(0.96, 1, 96, 1)), scanMat);
  scan.rotation.x = -Math.PI / 2;
  scan.position.y = 0.3;
  scene.add(scan);

  // ---------- mise à jour de l'état selon le progrès ----------
  const m: Mood = { ...MOODS[0][1], top: new THREE.Color(), horizon: new THREE.Color(), bottom: new THREE.Color(), sun: new THREE.Color(), hemiSky: new THREE.Color(), hemiGround: new THREE.Color(), sunDir: new THREE.Vector3() };
  let appliedP = -1;

  function applyState(p: number) {
    if (Math.abs(p - appliedP) < 1e-4) return;
    appliedP = p;

    // ciel et lumière
    moodAt(p, m);
    skyUniforms.uTop.value.copy(m.top);
    skyUniforms.uHorizon.value.copy(m.horizon);
    skyUniforms.uBottom.value.copy(m.bottom);
    skyUniforms.uSun.value.copy(m.sun);
    skyUniforms.uSunDir.value.copy(m.sunDir);
    skyUniforms.uStars.value = 1 - range(p, 0.2, 0.5) + range(p, 0.9, 1) * 0.6;
    fog.color.copy(m.horizon).lerp(m.bottom, 0.25);
    fog.density = m.fogDensity;
    hemi.color.copy(m.hemiSky);
    hemi.groundColor.copy(m.hemiGround);
    hemi.intensity = m.hemiIntensity;
    sun.color.copy(m.sun);
    sun.intensity = m.sunIntensity;
    sun.position.copy(m.sunDir).multiplyScalar(150);
    renderer.toneMappingExposure = m.exposure;

    // plan → terrain
    const gridIn = 0.75 + 0.25 * range(p, 0.0, 0.05);
    const solid = smooth(range(p, 0.14, 0.3));
    gridMat.opacity = 0.55 * gridIn * (1 - range(p, 0.22, 0.36));
    grid.visible = gridMat.opacity > 0.01;
    build.uGrow.value = 0.3 + 0.7 * smooth(range(p, 0.06, 0.3));
    wireMat.opacity = (0.3 + 0.12 * range(p, 0.0, 0.1)) * (1 - range(p, 0.28, 0.4));
    wire.visible = wireMat.opacity > 0.01;
    terrainMat.opacity = solid;
    terrainMat.transparent = solid < 1;
    terrainMat.depthWrite = solid > 0.5;
    terrain.visible = solid > 0.005;
    waterMat.opacity = 0.92 * range(p, 0.2, 0.32);
    water.visible = waterMat.opacity > 0.01;

    // matières
    const mix = smooth(range(p, 0.56, 0.74));
    build.uMix.value = mix;
    build.uNight.value = smooth(range(p, 0.84, 0.97));
    lampMat.opacity = build.uNight.value;
    for (const l of streetLights) l.intensity = 38 * build.uNight.value;
    lamps.visible = lampMat.opacity > 0.01;

    // rues
    const roadT = range(p, 0.26, 0.42);
    roadMat.opacity = Math.min(1, roadT * 3);
    roads.visible = roadT > 0;
    tmpColor.set("#3c9fc9").lerp(new THREE.Color("#6a6460"), mix);
    roadMat.color.copy(tmpColor);
    town.roads.forEach((r, i) => {
      const t = easeOutBack(range(roadT, r.delay * 0.5, r.delay * 0.5 + 0.5));
      dummy.position.set(r.x, 0.06, r.z);
      // une rue de yaw 0 longe l'axe z : la longueur (axe x de la boîte) pivote de 90°
      dummy.rotation.set(0, r.yaw === 0 ? Math.PI / 2 : 0, 0);
      dummy.scale.set(Math.max(1e-3, r.len * clamp01(t)), 1, r.wid);
      dummy.updateMatrix();
      roads.setMatrixAt(i, dummy.matrix);
    });
    roads.instanceMatrix.needsUpdate = true;

    // volumes
    const riseT = range(p, 0.32, 0.56);
    const roofT = range(p, 0.48, 0.66);
    edgeMat.opacity = 0.6 * range(p, 0.32, 0.38) * (1 - range(p, 0.56, 0.68));
    edges.visible = edgeMat.opacity > 0.01;
    let hi = 0;
    let fi = 0;
    town.buildings.forEach((b, i) => {
      const t = easeOutBack(range(riseT, b.delay * 0.55, b.delay * 0.55 + 0.45));
      const h = Math.max(1e-3, b.h * t);
      dummy.position.set(b.x, 0, b.z);
      dummy.rotation.set(0, b.yaw, 0);
      dummy.scale.set(b.w, h, b.d);
      dummy.updateMatrix();
      walls.setMatrixAt(i, dummy.matrix);
      edges.setMatrixAt(i, dummy.matrix);
      const local = smooth(range(mix, b.delay * 0.4, b.delay * 0.4 + 0.6));
      tmpColor.copy(GREY).lerp(b.color, local);
      walls.setColorAt(i, tmpColor);
      const rt = easeOutBack(range(roofT, b.delay * 0.5, b.delay * 0.5 + 0.5));
      if (b.roof === "hip") {
        const rh = Math.min(b.w, b.d) * 0.34;
        dummy.position.set(b.x, h + (1 - clamp01(rt)) * 8, b.z);
        dummy.scale.set(b.w * 1.06 * Math.max(1e-3, rt), rh * Math.max(1e-3, rt), b.d * 1.06 * Math.max(1e-3, rt));
        dummy.updateMatrix();
        roofs.setMatrixAt(hi, dummy.matrix);
        tmpColor.copy(GREY).multiplyScalar(0.8).lerp(b.roofColor, local);
        roofs.setColorAt(hi++, tmpColor);
      } else {
        dummy.position.set(b.x, h, b.z);
        dummy.scale.set(b.w * 1.02, 0.6 * Math.max(1e-3, rt), b.d * 1.02);
        dummy.updateMatrix();
        parapets.setMatrixAt(fi, dummy.matrix);
        tmpColor.copy(GREY).lerp(b.color, local).multiplyScalar(0.92);
        parapets.setColorAt(fi++, tmpColor);
      }
    });
    for (const mesh of [walls, edges, roofs, parapets]) {
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }
    walls.visible = riseT > 0;
    roofs.visible = parapets.visible = roofT > 0;
    const ft = easeOutBack(range(p, 0.5, 0.62));
    fountain.scale.set(1, Math.max(1e-3, ft), 1);
    fountain.visible = ft > 0;

    // végétation
    const treeT = range(p, 0.58, 0.8);
    let pi = 0;
    let ci = 0;
    town.trees.forEach((tr, i) => {
      const t = easeOutBack(range(treeT, tr.delay * 0.6, tr.delay * 0.6 + 0.4));
      const s = Math.max(1e-3, tr.s * t);
      dummy.position.set(tr.x, tr.y * build.uGrow.value - 0.1, tr.z);
      dummy.rotation.set(0, tr.x * 3.1, 0);
      dummy.scale.set(s, s, s);
      dummy.updateMatrix();
      trunks.setMatrixAt(i, dummy.matrix);
      if (tr.kind === 0) {
        crowns.setMatrixAt(pi, dummy.matrix);
        crowns.setColorAt(pi++, tr.color);
      } else {
        cones.setMatrixAt(ci, dummy.matrix);
        cones.setColorAt(ci++, tmpColor.copy(tr.color).multiplyScalar(0.7));
      }
    });
    for (const mesh of [crowns, cones, trunks]) {
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      mesh.visible = treeT > 0;
    }

    // onde de construction : une par phase (relief, volumes, matières)
    const waves: Array<[number, number]> = [[0.06, 0.3], [0.32, 0.56], [0.56, 0.76]];
    let on = 0;
    let radius = 1;
    for (const [a, b] of waves) {
      const t = range(p, a, b);
      if (t > 0 && t < 1) {
        on = Math.sin(t * Math.PI);
        radius = 4 + t * 110;
      }
    }
    scanMat.opacity = on * 0.75;
    scan.visible = on > 0.01;
    scan.scale.set(radius, radius, 1);
  }

  // ---------- caméra ----------
  const camPos = new THREE.Vector3();
  const camTgt = new THREE.Vector3();
  const pointer = new THREE.Vector2();
  const pointerSmooth = new THREE.Vector2();

  function placeCamera(p: number, time: number) {
    const u = shotParam(p);
    camCurve.getPoint(u, camPos);
    tgtCurve.getPoint(u, camTgt);
    if (!reducedMotion) {
      // respiration lente + parallaxe du pointeur, plus forte en vue aérienne
      const air = 1 - range(p, 0.8, 1);
      const sway = 0.6 + air * 3.4;
      camPos.x += Math.sin(time * 0.13) * sway + pointerSmooth.x * (1.2 + air * 6);
      camPos.y += Math.sin(time * 0.17) * sway * 0.3 - pointerSmooth.y * (0.4 + air * 3);
      camPos.z += Math.cos(time * 0.11) * sway * 0.6;
    }
    if (camera.aspect < 1) {
      // portrait : recule la caméra (sauf dans la rue finale) pour tout cadrer
      const pull = 1 + (1 - camera.aspect) * 0.5 * (1 - range(p, 0.84, 0.96));
      camPos.sub(camTgt).multiplyScalar(pull).add(camTgt);
    }
    camera.position.copy(camPos);
    camera.lookAt(camTgt);
    const fov = 42 + range(p, 0.86, 1) * 16; // grand angle à hauteur d'yeux
    // portrait (mobile) : élargit le champ pour garder le village dans le cadre
    camera.fov = camera.aspect < 1 ? Math.min(82, fov * (1 + (1 - camera.aspect) * 0.75)) : fov;
    camera.updateProjectionMatrix();
  }

  // ---------- boucle ----------
  let target = 0;
  let current = 0;
  let raf = 0;
  let running = false;
  let last = performance.now();
  const clock0 = performance.now();
  // adaptation : si les images sont lentes, on allège (ombres, résolution)
  let slowFrames = 0;
  let sampled = 0;

  function frame(now: number) {
    if (!running) return;
    raf = requestAnimationFrame(frame);
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    const time = (now - clock0) / 1000;
    if (reducedMotion) current = target;
    else current += (target - current) * (1 - Math.exp(-dt * 3.2));
    pointerSmooth.lerp(pointer, 1 - Math.exp(-dt * 2.5));
    applyState(current);
    if (current < 0.06) {
      // hero : une onde de balayage tourne sur le plan en attendant le défilement
      const t = (time * 0.22) % 1;
      scan.visible = true;
      scan.scale.set(4 + t * 100, 4 + t * 100, 1);
      scanMat.opacity = Math.sin(t * Math.PI) * 0.7 * (1 - current / 0.06);
    }
    placeCamera(current, time);
    renderer.render(scene, camera);

    if (sampled < 240) {
      sampled++;
      if (dt > 0.034) slowFrames++;
      if (sampled === 120 && slowFrames > 60) degrade();
      if (sampled === 240 && slowFrames > 150) degrade();
    }
  }

  function degrade() {
    if (shadows) {
      shadows = false;
      renderer.shadowMap.enabled = false;
      sun.castShadow = false;
      scene.traverse((o) => {
        const mat = (o as THREE.Mesh).material as THREE.Material | undefined;
        if (mat) mat.needsUpdate = true;
      });
    } else if (dpr > 0.75) {
      dpr = Math.max(0.75, dpr * 0.75);
      renderer.setPixelRatio(dpr);
    }
    slowFrames = 0;
  }

  return {
    setProgress(p) {
      target = clamp01(p);
      if (reducedMotion && !running) {
        current = target;
        applyState(current);
        placeCamera(current, 0);
        renderer.render(scene, camera);
      }
    },
    setPointer(x, y) {
      pointer.set(x, y);
    },
    resize(width, height) {
      renderer.setSize(width, height, false);
      camera.aspect = width / Math.max(1, height);
      camera.updateProjectionMatrix();
      if (!running) {
        applyState(current);
        placeCamera(current, 0);
        renderer.render(scene, camera);
      }
    },
    start() {
      if (running || reducedMotion) {
        // mouvement réduit : rendu à la demande seulement
        if (reducedMotion) {
          applyState(target);
          placeCamera(target, 0);
          renderer.render(scene, camera);
        }
        return;
      }
      running = true;
      last = performance.now();
      raf = requestAnimationFrame(frame);
    },
    stop() {
      running = false;
      cancelAnimationFrame(raf);
    },
    dispose() {
      running = false;
      cancelAnimationFrame(raf);
      for (const d of disposables) d.dispose();
      for (const mesh of [roads, walls, edges, roofs, parapets, crowns, cones, trunks, lamps]) mesh.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}
