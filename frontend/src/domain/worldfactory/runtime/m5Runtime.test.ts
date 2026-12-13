import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { alongPath, lumaStats, pathLength } from "../features/CapturePage";
import { applyLibrary, buildLods } from "./assetPool";

function mesh(name: string, material: string, lodMax?: number): THREE.Mesh {
  const m = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshStandardMaterial({ name: material }));
  m.name = name;
  if (lodMax !== undefined) m.userData.wf_lod_max_m = lodMax;
  return m;
}

describe("asset preparation (M5)", () => {
  it("groups wf_lod_max_m siblings into one LOD with increasing distances", () => {
    const root = new THREE.Group();
    root.add(mesh("LOD2", "wf/leaves", 1e5), mesh("LOD0", "wf/leaves", 25), mesh("LOD1", "wf/leaves", 60));
    expect(buildLods(root)).toBe(1);
    const lod = root.children.find((c) => (c as THREE.LOD).isLOD) as THREE.LOD;
    expect(lod.levels.map((l) => [l.object.name, l.distance])).toEqual([["LOD0", 0], ["LOD1", 25], ["LOD2", 60]]);
    // Clones keep exactly three levels (no duplicated children).
    const clone = root.clone(true);
    const cloned = clone.children.find((c) => (c as THREE.LOD).isLOD) as THREE.LOD;
    expect(cloned.levels).toHaveLength(3);
    expect(cloned.children).toHaveLength(3);
  });

  it("swaps wf/ materials for the shared library and reports unknown names", () => {
    const root = new THREE.Group();
    const wall = mesh("wall", "wf/plaster-cream");
    const odd = mesh("odd", "wf/unknown");
    const plain = mesh("plain", "greybox");
    root.add(wall, odd, plain);
    const shared = new THREE.MeshStandardMaterial({ name: "wf/plaster-cream" });
    const missing = applyLibrary(root, new Map([["wf/plaster-cream", shared]]));
    expect(wall.material).toBe(shared);
    expect((odd.material as THREE.Material).name).toBe("wf/unknown");
    expect((plain.material as THREE.Material).name).toBe("greybox");
    expect(missing).toEqual(["wf/unknown"]);
    // Without a library nothing is reported missing (greybox worlds).
    expect(applyLibrary(new THREE.Group().add(mesh("x", "wf/x")), null)).toEqual([]);
  });
});

describe("capture helpers", () => {
  it("measures mean luma and clipping", () => {
    const data = new Uint8ClampedArray([255, 255, 255, 255, 0, 0, 0, 255, 128, 128, 128, 255, 128, 128, 128, 255]);
    const stats = lumaStats(data);
    expect(stats.clipped_high).toBe(0.25);
    expect(stats.clipped_low).toBe(0.25);
    expect(stats.mean_luma).toBeCloseTo((1 + 0 + 2 * (128 / 255)) / 4, 3);
  });

  it("walks a polyline at a given distance", () => {
    const path = [[0, 1.7, 0], [0, 1.7, -10], [10, 1.7, -10]];
    expect(pathLength(path)).toBeCloseTo(20);
    const mid = alongPath(path, 15);
    expect(mid.position.toArray()).toEqual([5, 1.7, -10]);
    expect(mid.ahead.toArray()).toEqual([1, 0, 0]);
    expect(alongPath(path, 99).position.toArray()).toEqual([10, 1.7, -10]);
  });
});
