// Content-addressed GLB pool with reference counting.
// One parsed template per sha256; entities get clones that SHARE geometry and
// materials (instancing of repeated assets). GPU resources are disposed only
// when the last reference is released — never while another entity uses them.
// M5: templates are prepared once at parse time —
// - nodes carrying the glTF extra `wf_lod_max_m` (Blender trees) become one
//   THREE.LOD (level i shown from the previous level's max distance);
// - materials named `wf/<name>` are swapped for the shared PBR library
//   material of the same name (metric UVs, tiling in the library), so every
//   asset shares one set of textures. Missing names are reported.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

// Each template mesh's own (fallback) materials, before any library swap.
const fallbackMaterials = new WeakMap<THREE.Mesh, THREE.Material | THREE.Material[]>();

type Fetcher = (sha256: string, signal?: AbortSignal) => Promise<ArrayBuffer>;

interface PoolEntry {
  promise: Promise<THREE.Object3D>;
  template: THREE.Object3D | null;
  refs: number;
}

/** Group sibling nodes with `wf_lod_max_m` extras into a THREE.LOD (in place). */
export function buildLods(root: THREE.Object3D): number {
  let built = 0;
  const parents = new Set<THREE.Object3D>();
  root.traverse((node) => {
    if (typeof node.userData.wf_lod_max_m === "number" && node.parent) parents.add(node.parent);
  });
  for (const parent of parents) {
    const levels = parent.children
      .filter((c) => typeof c.userData.wf_lod_max_m === "number")
      .sort((a, b) => (a.userData.wf_lod_max_m as number) - (b.userData.wf_lod_max_m as number));
    if (levels.length < 2) continue;
    const lod = new THREE.LOD();
    lod.name = "wf-lod";
    let from = 0;
    for (const level of levels) {
      parent.remove(level);
      level.visible = true;
      lod.addLevel(level, from, 0.08);
      from = level.userData.wf_lod_max_m as number;
    }
    parent.add(lod);
    built += 1;
  }
  return built;
}

/** Swap `wf/<name>` materials for the library's; returns unknown names. */
export function applyLibrary(root: THREE.Object3D, library: Map<string, THREE.Material> | null): string[] {
  const missing = new Set<string>();
  root.traverse((node) => {
    const mesh = node as THREE.Mesh;
    if (!mesh.isMesh) return;
    const swap = (material: THREE.Material): THREE.Material => {
      const name = material.name;
      if (!name.startsWith("wf/")) return material;
      const shared = library?.get(name);
      if (!shared) {
        if (library) missing.add(name);
        return material;
      }
      return shared;
    };
    mesh.material = Array.isArray(mesh.material) ? mesh.material.map(swap) : swap(mesh.material);
  });
  return [...missing];
}

export class AssetPool {
  private entries = new Map<string, PoolEntry>();
  private loader = new GLTFLoader();
  private library: Map<string, THREE.Material> | null = null;
  readonly missingMaterials = new Set<string>();
  bytesLoaded = 0;

  constructor(private fetchBlob: Fetcher) {}

  /** Parse the material library GLB: name -> shared material. */
  async loadLibrary(sha: string): Promise<Map<string, THREE.Material>> {
    const buffer = await this.fetchBlob(sha);
    this.bytesLoaded += buffer.byteLength;
    const gltf = await this.loader.parseAsync(buffer, "");
    const library = new Map<string, THREE.Material>();
    gltf.scene.traverse((node) => {
      const mesh = node as THREE.Mesh;
      if (!mesh.isMesh) return;
      for (const material of Array.isArray(mesh.material) ? mesh.material : [mesh.material]) {
        if (material.name.startsWith("wf/") && !library.has(material.name)) library.set(material.name, material);
      }
    });
    return library;
  }

  /** New library: re-prepare loaded templates (later clones share it). */
  setLibrary(library: Map<string, THREE.Material> | null) {
    this.library = library;
    this.missingMaterials.clear();
    for (const entry of this.entries.values()) {
      if (entry.template) this.prepareMaterials(entry.template);
    }
  }

  get libraryLoaded(): boolean {
    return this.library !== null;
  }

  private prepareMaterials(template: THREE.Object3D) {
    // Restore each mesh's own fallback material, then swap from the library.
    template.traverse((node) => {
      const mesh = node as THREE.Mesh;
      if (!mesh.isMesh) return;
      const own = fallbackMaterials.get(mesh) ?? mesh.material;
      fallbackMaterials.set(mesh, own);
      mesh.material = own;
    });
    for (const name of applyLibrary(template, this.library)) this.missingMaterials.add(name);
  }

  /** Resolve the template for `sha` (cached). Does not take a reference. */
  load(sha: string): Promise<THREE.Object3D> {
    let entry = this.entries.get(sha);
    if (!entry) {
      const created: PoolEntry = { template: null, refs: 0, promise: Promise.resolve(new THREE.Object3D()) };
      created.promise = this.fetchBlob(sha)
        .then((buffer) => {
          this.bytesLoaded += buffer.byteLength;
          // Blobs are our own validated GLBs: no external URI is resolved.
          return this.loader.parseAsync(buffer, "");
        })
        .then((gltf) => {
          const template = gltf.scene;
          buildLods(template);
          this.prepareMaterials(template);
          template.traverse((node) => {
            const mesh = node as THREE.Mesh;
            if (mesh.isMesh) {
              mesh.castShadow = true;
              mesh.receiveShadow = true;
            }
          });
          created.template = template;
          return template;
        })
        .catch((error) => {
          this.entries.delete(sha); // allow a bounded retry later
          throw error;
        });
      entry = created;
      this.entries.set(sha, entry);
    }
    return entry.promise;
  }

  /** Clone an already-loaded template and take a reference. */
  acquire(sha: string): THREE.Object3D {
    const entry = this.entries.get(sha);
    if (!entry?.template) throw new Error(`asset ${sha} not loaded`);
    entry.refs += 1;
    const instance = entry.template.clone(true); // shares geometry + material
    instance.userData.assetSha = sha;
    return instance;
  }

  release(sha: string): void {
    const entry = this.entries.get(sha);
    if (!entry) return;
    entry.refs -= 1;
    if (entry.refs <= 0 && entry.template) {
      entry.template.traverse((node) => {
        const mesh = node as THREE.Mesh;
        if (!mesh.isMesh) return;
        mesh.geometry.dispose();
        // Library materials are shared by every asset: never disposed here.
        const own = fallbackMaterials.get(mesh) ?? mesh.material;
        for (const material of Array.isArray(own) ? own : [own]) material.dispose();
      });
      this.entries.delete(sha);
    }
  }

  stats(): { assets: number; references: number; bytesLoaded: number } {
    let references = 0;
    for (const entry of this.entries.values()) references += entry.refs;
    return { assets: this.entries.size, references, bytesLoaded: this.bytesLoaded };
  }

  disposeAll(): void {
    for (const [sha, entry] of [...this.entries]) {
      entry.refs = 0;
      this.release(sha);
    }
  }
}
