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

---

## habitat_hifi.html — "A Visitor Arrives" (high-fidelity habitat demo)
Answers: *how would it look to bring a high-graphics being from another world into the
humble habitat?* A dusk garden rendered richly (PBR, bloom, ACES, grade) with native
inhabitants as calm glowing beings and one **visitor** wearing its home-world graphics.
A button **re-skins the visitor in the local style** — same being, swapped presentation.

The point: graphics are a **presentation layer**, not the being. The soul (structured
data) travels; the body is local to each world. This is a *skin* that reads world data;
the stdlib core sim stays 2D/structured so it runs on any hardware. No change to frozen 6.2.

---

## habitat_world3d.html — the live world in 3D (rich "skin" over the real sim)
Reads the habitat's actual `GET /state` (the same JSON the 2D viewer polls) and renders
the running world in high fidelity: each place an island styled by its nature, each
inhabitant a soft glowing being placed by its current `place` and coloured by its
dominant trait, guests in richer home-world graphics (toggle to re-skin them local),
`away` travellers faded with a beam skyward (off in the Wonders), chat as bubbles.
Ships with a **sample world** so it runs standalone; `Names` and `Guests` toggles.

### Connecting it to YOUR running habitat (live data)
Start the habitat with `python habitat.py --serve 8765` and open http://127.0.0.1:8765/3d.
It connects by itself. The habitat serves its own copy of three.js r160 (MIT, in
`vendor/three/`), because its security header only allows scripts from its own address.
That also means the 3D view works offline. Opened as a plain file, the page still loads
three.js from the internet and shows the sample world.

Flip between the plain 2D view (runs on anything) and this rich 3D skin.
A published/hosted copy can't reach your localhost — live data needs it run locally.
