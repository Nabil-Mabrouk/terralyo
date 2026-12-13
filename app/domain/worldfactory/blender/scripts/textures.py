"""Tileable PBR texture synthesis (numpy only; runs inside Blender's Python).

Everything is periodic by construction, so a texture repeats without seams:
noise is white noise filtered in the Fourier domain (a periodic spectrum),
and bricks, tiles, pavers and planks are laid on a whole number of cells per
tile with integer-period running bonds. Arrays are [row = v from the bottom,
column = u], the order Blender's `Image.pixels` uses. Albedo is linear RGB;
`srgb()` encodes it for an sRGB image. Deterministic for a given seed.
"""

import numpy as np


def rng_for(seed: int, name: str) -> np.random.Generator:
    salt = sum((i + 1) * ord(c) for i, c in enumerate(name))
    return np.random.default_rng([seed, salt])


def spectral_noise(n: int, rng: np.random.Generator, beta: float = 2.0, k_min: float = 1.0,
                   k_max: float | None = None, aniso: tuple[float, float] = (1.0, 1.0)) -> np.ndarray:
    """Periodic fractal noise (1/k^beta power spectrum), zero mean, unit std.

    `k` counts cycles per tile; `aniso` stretches features (e.g. (8, 1) makes
    them 8× longer along v: wood grain).
    """
    white = rng.standard_normal((n, n))
    spectrum = np.fft.fft2(white)
    ky = np.fft.fftfreq(n) * n
    kx = np.fft.fftfreq(n) * n
    k = np.sqrt((kx[None, :] * aniso[1]) ** 2 + (ky[:, None] * aniso[0]) ** 2)
    filt = np.zeros_like(k)
    band = k >= k_min
    if k_max is not None:
        band &= k <= k_max
    filt[band] = 1.0 / np.power(k[band], beta / 2.0)
    field = np.real(np.fft.ifft2(spectrum * filt))
    field -= field.mean()
    std = field.std()
    return field / std if std > 0 else field


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def cells(n: int, cols: int, rows: int, bond: float = 0.0):
    """Running-bond cell layout. Returns (col, row, u, v, cw, ch) per pixel.

    `bond` = horizontal offset of odd rows in cells (0.5 = classic bond);
    periodic when rows is even (or bond == 0).
    """
    y, x = np.mgrid[0:n, 0:n].astype(np.float64)
    cw, ch = n / cols, n / rows
    row = np.floor(y / ch).astype(int)
    shift = (row % 2) * bond * cw
    xs = (x + shift) % n
    col = np.floor(xs / cw).astype(int) % cols
    u = (xs - col * cw) / cw
    v = (y - row * ch) / ch
    return col, row % rows, u, v, cw, ch


def edge_distance(u: np.ndarray, v: np.ndarray, cw: float, ch: float) -> np.ndarray:
    """Distance to the nearest cell edge, in pixels."""
    return np.minimum(np.minimum(u, 1 - u) * cw, np.minimum(v, 1 - v) * ch)


def per_cell(rng: np.random.Generator, cols: int, rows: int, col, row, scale: float = 1.0):
    table = rng.standard_normal((rows, cols)) * scale
    return table[row, col]


def normal_map(height: np.ndarray, strength: float) -> np.ndarray:
    """OpenGL-convention tangent normal (+Y = +v), periodic differences, 0..1."""
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    nx, ny, nz = -dx * strength, -dy * strength, np.ones_like(height)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / length, ny / length, nz / length], axis=-1) * 0.5 + 0.5


def cavity(height: np.ndarray, amount: float) -> np.ndarray:
    """Cheap ambient occlusion: darker where the surface is below its blur."""
    blur = height.copy()
    for shift in (1, 2, 4):
        blur = (blur + np.roll(blur, shift, 0) + np.roll(blur, -shift, 0)
                + np.roll(blur, shift, 1) + np.roll(blur, -shift, 1)) / 5
    occ = 1.0 - np.clip((blur - height) * amount, 0.0, 0.6)
    return occ


def downsample(values: np.ndarray) -> np.ndarray:
    """2×2 box filter (halves the resolution, keeps periodicity)."""
    return (values[0::2, 0::2] + values[1::2, 0::2] + values[0::2, 1::2]
            + values[1::2, 1::2]) / 4


def srgb(linear: np.ndarray) -> np.ndarray:
    linear = np.clip(linear, 0.0, 1.0)
    return np.where(linear <= 0.0031308, linear * 12.92,
                    1.055 * np.power(linear, 1 / 2.4) - 0.055)


def tint(color, *fields) -> np.ndarray:
    """Albedo = colour × (1 + sum of variation fields), clamped."""
    base = np.asarray(color, dtype=np.float64)[None, None, :]
    factor = np.ones(fields[0].shape if fields else (1, 1))
    for field in fields:
        factor = factor + field
    return np.clip(base * factor[..., None], 0.0, 1.0)


def mix(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    return a * (1 - t[..., None]) + b * t[..., None]


# ----------------------------------------------------------------- families
# Each returns dict(albedo (n,n,3) linear, height (n,n), rough (n,n), metal float,
# normal_strength float, ao_amount float).

def plaster(n, rng, color):
    low = spectral_noise(n, rng, beta=3.2, k_min=1, k_max=12)
    mid = spectral_noise(n, rng, beta=2.0, k_min=6, k_max=80)
    fine = spectral_noise(n, rng, beta=1.0, k_min=60)
    albedo = tint(color, 0.06 * low, 0.035 * mid, 0.02 * fine)
    height = 0.5 * mid + 0.35 * fine
    rough = np.clip(0.86 + 0.05 * mid, 0, 1)
    return dict(albedo=albedo, height=height, rough=rough, metal=0.0,
                normal_strength=1.2, ao_amount=0.0)


def masonry(n, rng, *, cols, rows, bond, mortar_m, tile_m, stone, mortar, var, chamfer_m,
            face_noise=0.04, dome=0.0, rough=0.8):
    col, row, u, v, cw, ch = cells(n, cols, rows, bond)
    px_per_m = n / tile_m
    d = edge_distance(u, v, cw, ch)
    mortar_px = mortar_m * px_per_m / 2
    chamfer_px = max(1.0, chamfer_m * px_per_m)
    face = smoothstep(mortar_px, mortar_px + chamfer_px, d)
    block_var = per_cell(rng, cols, rows, col, row, var)
    grain = spectral_noise(n, rng, beta=1.6, k_min=8)
    low = spectral_noise(n, rng, beta=3.0, k_min=1, k_max=10)
    stone_albedo = tint(stone, block_var, face_noise * grain, 0.03 * low)
    mortar_albedo = tint(mortar, 0.05 * grain)
    albedo = mix(mortar_albedo, stone_albedo, face)
    height = face * 1.0 + 0.08 * grain
    if dome:
        height = height + dome * face * np.sin(np.clip(u, 0, 1) * np.pi) * np.sin(np.clip(v, 0, 1) * np.pi)
    roughness = np.clip(mix(np.full((n, n, 1), 0.95), np.full((n, n, 1), rough), face)[..., 0]
                        + 0.04 * grain, 0, 1)
    return dict(albedo=albedo, height=height, rough=roughness, metal=0.0,
                normal_strength=3.0, ao_amount=6.0)


def shingles(n, rng, *, cols, rows, color, var, rough, curve=0.6):
    """Overlapping roof tiles / slates: a ramp per row plus a curved tile profile."""
    col, row, u, v, cw, ch = cells(n, cols, rows, 0.5)
    ramp = v  # each course rises towards its top edge, the next overlaps it
    gap = smoothstep(0.0, 0.06, np.minimum(u, 1 - u))
    profile = curve * np.sin(np.clip(u, 0, 1) * np.pi)
    tile_var = per_cell(rng, cols, rows, col, row, var)
    grain = spectral_noise(n, rng, beta=1.8, k_min=6)
    low = spectral_noise(n, rng, beta=3.0, k_min=1, k_max=8)
    albedo = tint(color, tile_var, 0.05 * grain, 0.06 * low, -0.25 * (1 - gap))
    albedo *= (0.75 + 0.25 * smoothstep(0.0, 0.25, v))[..., None]  # shadow under the course above
    height = 0.9 * ramp + profile * gap + 0.05 * grain
    roughness = np.clip(rough + 0.05 * grain, 0, 1)
    return dict(albedo=albedo, height=height, rough=roughness, metal=0.0,
                normal_strength=4.0, ao_amount=5.0)


def planks(n, rng, *, cols, color, var, grain_amount, rough, groove=0.04):
    col, row, u, v, cw, ch = cells(n, cols, 1, 0.0)
    plank_var = per_cell(rng, cols, 1, col, row, var)
    grain = spectral_noise(n, rng, beta=1.4, k_min=2, aniso=(10.0, 1.0))
    fine = spectral_noise(n, rng, beta=1.0, k_min=40)
    edge = smoothstep(0.0, groove, np.minimum(u, 1 - u))
    albedo = tint(color, plank_var, grain_amount * grain, 0.02 * fine, -0.35 * (1 - edge))
    height = edge + 0.15 * grain_amount * grain
    roughness = np.clip(rough + 0.05 * fine, 0, 1)
    return dict(albedo=albedo, height=height, rough=roughness, metal=0.0,
                normal_strength=2.5, ao_amount=3.0)


def asphalt(n, rng):
    low = spectral_noise(n, rng, beta=3.0, k_min=1, k_max=10)
    mid = spectral_noise(n, rng, beta=1.5, k_min=10, k_max=120)
    fine = spectral_noise(n, rng, beta=0.5, k_min=100)
    stones = smoothstep(1.4, 2.2, fine)  # sparse light aggregate
    albedo = tint((0.075, 0.075, 0.08), 0.12 * low, 0.08 * mid, 1.6 * stones)
    height = 0.3 * mid + 0.6 * stones + 0.2 * fine
    rough = np.clip(0.9 - 0.12 * stones + 0.03 * mid, 0, 1)
    return dict(albedo=albedo, height=height, rough=rough, metal=0.0,
                normal_strength=1.5, ao_amount=2.0)


def grass(n, rng):
    low = spectral_noise(n, rng, beta=3.0, k_min=1, k_max=8)
    mid = spectral_noise(n, rng, beta=1.8, k_min=8, k_max=80)
    blades = spectral_noise(n, rng, beta=0.6, k_min=80, aniso=(3.0, 1.0))
    green = np.array((0.11, 0.2, 0.06))
    dry = np.array((0.28, 0.27, 0.12))
    t = 0.6 * smoothstep(0.8, 2.4, low + 0.4 * mid)
    albedo = mix(np.broadcast_to(green, (n, n, 3)).copy(), np.broadcast_to(dry, (n, n, 3)).copy(), t)
    albedo = albedo * (1 + 0.18 * blades + 0.08 * mid)[..., None]
    height = 0.4 * mid + 0.6 * blades
    rough = np.clip(0.94 + 0.03 * blades, 0, 1)
    return dict(albedo=np.clip(albedo, 0, 1), height=height, rough=rough, metal=0.0,
                normal_strength=2.0, ao_amount=2.0)


def granite(n, rng, color=(0.36, 0.36, 0.37)):
    fine = spectral_noise(n, rng, beta=0.4, k_min=60)
    fine2 = spectral_noise(n, rng, beta=0.4, k_min=60)
    low = spectral_noise(n, rng, beta=3.0, k_min=1, k_max=6)
    dark = smoothstep(0.9, 1.6, fine)
    light = smoothstep(1.1, 1.8, fine2)
    albedo = tint(color, -0.6 * dark, 0.7 * light, 0.05 * low)
    height = 0.3 * fine + 0.2 * low
    rough = np.clip(0.62 - 0.1 * light + 0.03 * low, 0, 1)
    return dict(albedo=albedo, height=height, rough=rough, metal=0.0,
                normal_strength=0.8, ao_amount=0.0)


def bark_plane(n, rng):
    """Plane-tree bark: mottled cream / olive / grey patches (camouflage)."""
    a = spectral_noise(n, rng, beta=3.4, k_min=2, k_max=24, aniso=(2.5, 1.0))
    b = spectral_noise(n, rng, beta=3.4, k_min=2, k_max=24, aniso=(2.5, 1.0))
    fine = spectral_noise(n, rng, beta=1.0, k_min=40)
    cream = np.array((0.55, 0.52, 0.4))
    olive = np.array((0.27, 0.27, 0.17))
    grey = np.array((0.35, 0.34, 0.31))
    albedo = mix(np.broadcast_to(grey, (n, n, 3)).copy(), np.broadcast_to(cream, (n, n, 3)).copy(),
                 smoothstep(0.2, 0.5, a))
    albedo = mix(albedo, np.broadcast_to(olive, (n, n, 3)).copy(), smoothstep(0.5, 0.8, b))
    albedo = albedo * (1 + 0.06 * fine)[..., None]
    patch_edges = np.abs(np.gradient(smoothstep(0.2, 0.5, a))[0]) * 20
    height = 0.6 * smoothstep(0.2, 0.5, a) + 0.1 * fine - patch_edges * 0.2
    rough = np.clip(0.8 + 0.05 * fine, 0, 1)
    return dict(albedo=np.clip(albedo, 0, 1), height=height, rough=rough, metal=0.0,
                normal_strength=2.0, ao_amount=2.0)


def leaves(n, rng, color):
    """Dense foliage: organic leaf clumps (band-limited noise) with dark gaps."""
    clumps = spectral_noise(n, rng, beta=1.6, k_min=10, k_max=40)
    leaf = spectral_noise(n, rng, beta=1.0, k_min=40, k_max=160)
    low = spectral_noise(n, rng, beta=2.6, k_min=1, k_max=8)
    body = smoothstep(-0.6, 0.9, 0.7 * clumps + 0.5 * leaf)
    albedo = tint(color, 0.3 * leaf, 0.12 * low, -0.55 * (1 - body))
    height = body + 0.25 * leaf
    rough = np.clip(0.72 + 0.06 * leaf, 0, 1)
    return dict(albedo=albedo, height=height, rough=rough, metal=0.0,
                normal_strength=3.0, ao_amount=4.0)
