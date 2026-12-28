# The Wonders — deep-space flight (high-fidelity renderer)

A self-contained WebGL scene for the habitat's "virtual outer space" — where graduated
inhabitants journey (the journeyman path) and forage seeds to bring home.

`space.html` is standalone (loads Three.js from a CDN). Open it in a browser.

## What it shows (the 8 techniques)
1. Asteroids displaced by layered 3D noise + craters (vertex shader, recomputed normals)
2. 40,000 asteroids via InstancedMesh, with a clear flight corridor
3. PBR materials: roughness / metalness / bump map + environment map
4. Planet with Rayleigh + Mie atmospheric scattering
5. Ray-marched accretion disk as volumetric gas (noise + heat gradient)
6. Schwarzschild ray bending so the disk wraps over the black hole (background pass)
7. Emissive engines + bloom
8. Motion blur (afterimage) + ACES tone mapping + warm/cool grade

## Notes
- Heavy: 40k displaced asteroids + a 180-step ray-march. Smooth on a discrete GPU,
  choppy on integrated graphics. Dials near the top: `COUNT`, the BH loop `i<180`,
  and `setPixelRatio`.
- The lensing is a background pass: it bends the starfield and wraps the disk, but does
  not physically lens the rasterized asteroid field in front of it (a real-time
  approximation, by design).
- This is a PRESENTATION layer, separate from the stdlib core sim — a swappable "skin",
  not a change to the simulation. The core stays 2D/structured so it runs on anything.
