import { afterEach, describe, expect, it, vi } from "vitest";
import { createScene } from "./scene";

const renderer = vi.hoisted(() => ({
  setPixelRatio: vi.fn(), setClearColor: vi.fn(), setSize: vi.fn(),
  setAnimationLoop: vi.fn(), render: vi.fn(), dispose: vi.fn(), forceContextLoss: vi.fn(),
}));
vi.mock("three", async importOriginal => {
  const actual = await importOriginal<typeof import("three")>();
  return { ...actual, WebGLRenderer: class { domElement = document.createElement("canvas"); constructor() { Object.assign(this, renderer); } } };
});
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("Cycle de vie du renderer Orbital", () => {
  it("arrête la boucle hors écran, en pause et à la destruction ; libère le canvas", () => {
    let visibility: (entries: { isIntersecting: boolean }[]) => void = () => {};
    const disconnectResize = vi.fn();
    const disconnectIntersection = vi.fn();
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect = disconnectResize; });
    vi.stubGlobal("IntersectionObserver", class {
      constructor(callback: typeof visibility) { visibility = callback; }
      observe() {} disconnect = disconnectIntersection;
    });
    const host = document.createElement("div");
    const scene = createScene(host, vi.fn());
    expect(host.querySelectorAll("canvas")).toHaveLength(1);
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(expect.any(Function));
    scene.setPaused(true);
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(null);
    scene.setExpanded(true);
    expect(renderer.render).toHaveBeenCalled();
    scene.setPaused(false);
    visibility([{ isIntersecting: false }]);
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(null);
    visibility([{ isIntersecting: true }]);
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(expect.any(Function));
    scene.dispose();
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(null);
    expect(renderer.dispose).toHaveBeenCalledOnce();
    expect(renderer.forceContextLoss).toHaveBeenCalledOnce();
    expect(disconnectResize).toHaveBeenCalledOnce();
    expect(disconnectIntersection).toHaveBeenCalledOnce();
    expect(host.querySelector("canvas")).toBeNull();
  });
  it("signale la perte de contexte et suspend le rendu", () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} });
    const host = document.createElement("div");
    const onLost = vi.fn();
    const scene = createScene(host, onLost);
    host.querySelector("canvas")!.dispatchEvent(new Event("webglcontextlost", { cancelable: true }));
    expect(onLost).toHaveBeenCalledOnce();
    expect(renderer.setAnimationLoop).toHaveBeenLastCalledWith(null);
    scene.dispose();
  });
});
