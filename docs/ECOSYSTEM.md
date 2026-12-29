# The Habitat ecosystem — how the pieces connect

Everything is built around one idea: a **stdlib, structured-data core** that runs on any
hardware, with optional **presentation skins** and **readers** layered on top. Nothing in
the layers changes the core; they all just read the same feeds.

## The core (this repo)
- **habitat.py / cosmos.py / guests.py** — the simulation and its HTTP viewer. The viewer
  serves `GET /state` (year, inhabitants and their place, works on the wall, guests, chat)
  and, additively, `GET /garden` and the `/3d` route. 6.2 is frozen; everything else is
  additive.
- **garden/** — the decor layer (areas, ornaments, trees, plants + foraged space-flora).
  `garden.py` exposes `render_feed()`; `live.py` attaches it when the habitat starts with `--serve` or `--ai`.
- **wonders/** — high-fidelity WebGL presentation skins that read the core's feeds:
  - `space.html` — the deep-space flight (the Wonders) inhabitants journey to.
  - `habitat_hifi.html` — "a visitor arrives": graphics as a swappable skin.
  - `habitat_world3d.html` — the live world in 3D, reading `/state` + `/garden`.

## The feeds everything shares
| Feed | Gives | Read by |
|---|---|---|
| `GET /state` | year, beings + place, works, guests, chat | 2D viewer, 3D skin, Switchboard |
| `GET /garden` | plantings per place, off-world flora flagged | 3D skin, Switchboard |
| `/3d` route | serves the 3D view same-origin | opened from the Switchboard |

## The connected projects (their own repos)
- **Switchboard** — an Android home-screen launcher + multi-model AI assistant
  (telephone-switchboard metaphor; models plug in via patch cords). Reskinned to the
  Habitat's look (dusk sky, glowing cords, washi tiles, torii red / lantern gold) and
  **patched into the Habitat** as its own glowing cord: tapping it reads `/state` + `/garden`
  and opens `/3d`. It's just another reader of the same feeds.
- **Hearth bridge** (`habitat-combo`) — the validated decision layer (whitelist go/talk/stay,
  lifeboat fallback, local-only Ollama), plus `tv_bridge/` (the journeyman "visit another AI"
  made concrete) and the embedded, sha256-pinned Habitat 6.2.

## The rule that keeps it coherent
Graphics and interfaces are a **presentation layer, not the being**. The soul (structured
data) is what travels and what every layer reads; the look is local to each surface and
swappable. Low-end machines keep the plain 2D view; a GPU gets the rich 3D skin; the phone
gets the Switchboard — all reading the one world.
