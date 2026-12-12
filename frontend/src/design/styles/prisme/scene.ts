import * as THREE from "three";

export interface SceneController {
  setPalette?(colors: Record<string, string>): void;
  setExpanded(value: boolean): void;
  setPaused(value: boolean): void;
  dispose(): void;
}

/** A continuous luminous ribbon; all content and controls remain in HTML. */
export function createScene(host: HTMLElement, onLost: () => void): SceneController {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 40);
  camera.position.set(0, 0, 7.5);
  const assembly = new THREE.Group();
  assembly.rotation.set(0.25, 0.2, -0.3);
  scene.add(assembly);

  // Flattened tube around a torus knot, with a spectral gradient along its path.
  class RibbonPath extends THREE.Curve<THREE.Vector3> {
    constructor() { super(); }
    getPoint(t: number, target = new THREE.Vector3()) {
      const a = t * Math.PI * 2;
      const radius = 1.25 + 0.42 * Math.cos(3 * a);
      return target.set(radius * Math.cos(2 * a), radius * Math.sin(2 * a), 0.48 * Math.sin(3 * a));
    }
  }
  const path = new RibbonPath();
  const geometry = new THREE.TubeGeometry(path, 240, 0.13, 8, true);
  const positions = geometry.getAttribute("position");
  const colors = new Float32Array(positions.count * 3);
  const color = new THREE.Color();
  for (let i = 0; i < positions.count; i++) {
    color.setHSL(0.49 + 0.28 * (Math.sin(i / 9 / 240 * Math.PI * 2) * 0.5 + 0.5), 0.8, 0.65);
    color.toArray(colors, i * 3);
  }
  geometry.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  const material = new THREE.MeshStandardMaterial({ vertexColors: true, metalness: 0.55, roughness: 0.22, emissive: 0x463596, emissiveIntensity: 0.4 });
  const ribbon = new THREE.Mesh(geometry, material);
  assembly.add(ribbon);
  const wireMaterial = new THREE.MeshBasicMaterial({ color: 0x85e9ff, wireframe: true, transparent: true, opacity: 0.08 });
  const echo = new THREE.Mesh(geometry, wireMaterial);
  echo.scale.setScalar(1.09);
  assembly.add(echo);
  scene.add(new THREE.AmbientLight(0xc3c7ff, 2));
  const key = new THREE.DirectionalLight(0xc9faff, 5);
  key.position.set(3, 4, 5); scene.add(key);
  const rim = new THREE.DirectionalLight(0xb983ff, 4);
  rim.position.set(-4, -2, 1); scene.add(rim);

  let expanded = false, paused = false, visible = true, disposed = false, lost = false;
  let previous = 0, phase = 0, openness = 0;
  const pointer = { x: 0, y: 0 };
  const render = () => { if (!disposed && !lost) renderer.render(scene, camera); };
  const resize = () => {
    const { width, height } = host.getBoundingClientRect();
    renderer.setSize(Math.max(width, 1), Math.max(height, 1));
    camera.aspect = Math.max(width, 1) / Math.max(height, 1);
    camera.position.z = camera.aspect < 1.25 ? 9.5 : 7.5;
    camera.updateProjectionMatrix(); render();
  };
  const resizeObserver = new ResizeObserver(resize); resizeObserver.observe(host); resize();
  const shape = () => {
    ribbon.scale.set(1 + openness * 0.18, 1 - openness * 0.12, 1 + openness * 1.5);
    echo.scale.set(1.09 + openness * 0.28, 1.09, 1.09 + openness * 1.8);
  };
  const draw = (time: number) => {
    if (disposed || lost) return;
    const dt = previous ? Math.min((time - previous) / 1000, 0.05) : 0;
    previous = time; phase += dt;
    assembly.rotation.y = phase * 0.12 + pointer.x * 0.35;
    assembly.rotation.x = 0.25 + Math.sin(phase * 0.3) * 0.15 + pointer.y * 0.2;
    openness += ((expanded ? 1 : 0) - openness) * (1 - Math.exp(-dt * 4));
    shape(); render();
  };
  const syncLoop = () => {
    previous = 0;
    renderer.setAnimationLoop(!disposed && !lost && visible && !document.hidden && !paused ? draw : null);
  };
  const move = (event: PointerEvent) => {
    const rect = host.getBoundingClientRect();
    pointer.x = (event.clientX - rect.left) / Math.max(rect.width, 1) - 0.5;
    pointer.y = (event.clientY - rect.top) / Math.max(rect.height, 1) - 0.5;
  };
  const leave = () => { pointer.x = pointer.y = 0; };
  const contextLost = (event: Event) => { event.preventDefault(); lost = true; syncLoop(); onLost(); };
  host.addEventListener("pointermove", move); host.addEventListener("pointerleave", leave);
  renderer.domElement.addEventListener("webglcontextlost", contextLost);
  document.addEventListener("visibilitychange", syncLoop);
  const intersection = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver(entries => { visible = entries.some(entry => entry.isIntersecting); syncLoop(); });
  intersection?.observe(host); syncLoop();
  return {
    setPalette(palette) {
      const from = new THREE.Color(palette.secondary ?? "#76e4ec");
      const to = new THREE.Color(palette.accent ?? "#a69bff");
      for (let i = 0; i < positions.count; i++) {
        const blend = Math.sin(i / 9 / 240 * Math.PI * 2) * 0.5 + 0.5;
        if (palette.accent || palette.secondary) color.copy(from).lerp(to, blend);
        else color.setHSL(0.49 + 0.28 * blend, 0.8, 0.65);
        color.toArray(colors, i * 3);
      }
      geometry.getAttribute("color").needsUpdate = true;
      wireMaterial.color.copy(from);
      material.emissive.set(palette.accent ?? 0x463596);
      render();
    },
    setExpanded(value) { expanded = value; if (paused) { openness = value ? 1 : 0; shape(); render(); } },
    setPaused(value) { paused = value; syncLoop(); },
    dispose() {
      disposed = true; renderer.setAnimationLoop(null);
      resizeObserver.disconnect(); intersection?.disconnect();
      document.removeEventListener("visibilitychange", syncLoop);
      host.removeEventListener("pointermove", move); host.removeEventListener("pointerleave", leave);
      renderer.domElement.removeEventListener("webglcontextlost", contextLost);
      geometry.dispose(); material.dispose(); wireMaterial.dispose();
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove();
    },
  };
}
