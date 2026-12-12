// Content-addressed GLB pool with reference counting.
// One parsed template per sha256; entities get clones that SHARE geometry and
// materials (instancing of repeated assets). GPU resources are disposed only
// when the last reference is released — never while another entity uses them.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

type Fetcher = (sha256: string, signal?: AbortSignal) => Promise<ArrayBuffer>;

interface PoolEntry {
  promise: Promise<THREE.Object3D>;
  template: THREE.Object3D | null;
  refs: number;
}

export class AssetPool {
  private entries = new Map<string, PoolEntry>();
  private loader = new GLTFLoader();
  bytesLoaded = 0;

  constructor(private fetchBlob: Fetcher) {}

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
        const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        for (const material of materials) material.dispose();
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
