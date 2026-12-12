import * as THREE from "three";

export interface SceneController {
  setPalette?(colors: Record<string, string>): void;
  setExpanded(value: boolean): void;
  setPaused(value: boolean): void;
  dispose(): void;
}

/** Décor seulement. Aucun contenu ni contrôle ne dépend du canvas. */
export function createScene(host: HTMLElement, onLost: () => void): SceneController {
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.5;
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
  camera.position.set(6, 5, 8);
  camera.lookAt(0, 0, 0);
  scene.add(new THREE.AmbientLight(0xffefd8, 2));
  const key = new THREE.DirectionalLight(0xffe6ce, 5);
  key.position.set(3, 5, 4);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xff713b, 4);
  rim.position.set(-4, 1, -3);
  scene.add(rim);

  const assembly = new THREE.Group();
  assembly.rotation.y = -0.22;
  scene.add(assembly);
  const geometry = new THREE.BoxGeometry(0.82, 0.32, 0.82);
  const edgeGeometry = new THREE.EdgesGeometry(geometry);
  const dark = new THREE.MeshStandardMaterial({ color: 0x343b37, metalness: 0.75, roughness: 0.3 });
  const copper = new THREE.MeshStandardMaterial({ color: 0xed784a, metalness: 0.55, roughness: 0.26, emissive: 0x9d3414, emissiveIntensity: 0.22 });
  const pale = new THREE.MeshStandardMaterial({ color: 0xd7d6c9, metalness: 0.6, roughness: 0.32 });
  const edgeMaterial = new THREE.LineBasicMaterial({ color: 0xccb8a0, transparent: true, opacity: 0.25 });
  const layers: THREE.Group[] = [];
  for (let layer = 0; layer < 3; layer++) {
    const group = new THREE.Group();
    for (let x = -1; x <= 1; x++) for (let z = -1; z <= 1; z++) {
      const material = layer === 1 ? copper : layer === 2 && x === 0 && z === 0 ? pale : dark;
      const box = new THREE.Mesh(geometry, material);
      box.position.set(x * 0.9, 0, z * 0.9);
      box.add(new THREE.LineSegments(edgeGeometry, edgeMaterial));
      group.add(box);
    }
    group.position.y = (layer - 1) * 0.95;
    assembly.add(group);
    layers.push(group);
  }
  const ringGeometry = new THREE.TorusGeometry(2.4, 0.008, 6, 100);
  const ringMaterial = new THREE.MeshBasicMaterial({ color: 0xb69c7b, transparent: true, opacity: 0.25 });
  const ring = new THREE.Mesh(ringGeometry, ringMaterial);
  ring.rotation.x = Math.PI / 2;
  ring.position.y = -1.6;
  scene.add(ring);

  let expanded = false;
  let paused = false;
  let visible = true;
  let disposed = false;
  let lost = false;
  let previous = 0;
  let phase = 0;
  const pointer = { x: 0, y: 0 };
  const resize = () => {
    const { width, height } = host.getBoundingClientRect();
    renderer.setSize(Math.max(width, 1), Math.max(height, 1));
    camera.aspect = Math.max(width, 1) / Math.max(height, 1);
    camera.updateProjectionMatrix();
  };
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(host);
  resize();
  const draw = (time: number) => {
    if (disposed || lost) return;
    const dt = previous ? Math.min((time - previous) / 1000, 0.05) : 0;
    previous = time;
    phase += dt;
    assembly.rotation.y += ((pointer.x * 0.25 - 0.22 + Math.sin(phase * 0.2) * 0.12) - assembly.rotation.y) * 0.04;
    assembly.rotation.x += (pointer.y * 0.08 - assembly.rotation.x) * 0.04;
    layers.forEach((layer, i) => {
      const target = (i - 1) * (expanded ? 1.55 : 0.95) + Math.sin(phase * 0.7 + i) * 0.045;
      layer.position.y += (target - layer.position.y) * 0.06;
      layer.rotation.y += ((expanded ? (i - 1) * 0.18 : 0) - layer.rotation.y) * 0.04;
    });
    renderer.render(scene, camera);
  };
  const syncLoop = () => {
    previous = 0;
    renderer.setAnimationLoop(!disposed && !lost && visible && !document.hidden && !paused ? draw : null);
  };
  const pointerMove = (event: PointerEvent) => {
    const rect = host.getBoundingClientRect();
    pointer.x = (event.clientX - rect.left) / rect.width - 0.5;
    pointer.y = (event.clientY - rect.top) / rect.height - 0.5;
  };
  const pointerLeave = () => { pointer.x = 0; pointer.y = 0; };
  const contextLost = (event: Event) => { event.preventDefault(); lost = true; syncLoop(); onLost(); };
  host.addEventListener("pointermove", pointerMove);
  host.addEventListener("pointerleave", pointerLeave);
  renderer.domElement.addEventListener("webglcontextlost", contextLost);
  document.addEventListener("visibilitychange", syncLoop);
  const intersection = new IntersectionObserver(entries => { visible = entries[0].isIntersecting; syncLoop(); });
  intersection.observe(host);
  syncLoop();

  return {
    setPalette(colors) { copper.color.set(colors.accent ?? 0xed784a); copper.emissive.set(colors.accent ?? 0x9d3414); if (!lost && !disposed) renderer.render(scene, camera); },
    setExpanded(value) { expanded = value; if (paused) { layers.forEach((layer, i) => { layer.position.y = (i - 1) * (expanded ? 1.55 : 0.95); layer.rotation.y = expanded ? (i - 1) * 0.18 : 0; }); if (!lost) renderer.render(scene, camera); } },
    setPaused(value) { paused = value; syncLoop(); },
    dispose() {
      disposed = true;
      renderer.setAnimationLoop(null);
      resizeObserver.disconnect();
      intersection.disconnect();
      document.removeEventListener("visibilitychange", syncLoop);
      host.removeEventListener("pointermove", pointerMove);
      host.removeEventListener("pointerleave", pointerLeave);
      renderer.domElement.removeEventListener("webglcontextlost", contextLost);
      geometry.dispose(); edgeGeometry.dispose(); ringGeometry.dispose();
      dark.dispose(); copper.dispose(); pale.dispose(); edgeMaterial.dispose(); ringMaterial.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
