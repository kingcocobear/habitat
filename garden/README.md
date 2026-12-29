# Habitat Garden

A light, **additive** decor layer for Habitat: garden areas, ornaments, trees, and
plants your inhabitants can choose and plant **for aesthetics, not resources.**

It is standard-library only and **does not import or modify the frozen 6.2 core** —
it keeps its own state and just reads the catalog, so you can try it without
unfreezing anything.

## Files
- `garden_catalog.json` — the data: 11 garden areas, 29 ornaments, 11 trees, 10 plants,
  across five styles (zen, meadow, desert, cottage, night). Each item carries the real
  habitat `scenic` field plus a one-line *affordance* (what an inhabitant perceives).
- `garden.py` — the module: plant / remove, `scenic_bonus` and `effective_scenic`
  (diminishing returns, capped at 1.0 — "within reason"), `perceive(place)` as
  structured data, and `auto_plant(agent, place)` so an inhabitant furnishes a plain
  place over time and then leaves it alone once it looks lovely. Run `python3 garden.py`
  for a self-check demo.
- `garden_picker.html` — a Browse + Compose page: see every asset, or compose a place
  by planting items into a live scene with the scenic meter updating by the same rules.

- `live.py` — switches the garden on in a running habitat. Nothing to set up: start with
  `python habitat.py --serve 8765` and the beings start planting. Travelers who saw a wonder
  bring a seed home. With `--save world.json` the garden is kept in `world.garden.json`, and
  `--load` brings it back. It has its own random numbers and never touches a being's memories,
  so the same seed gives the same world with or without the garden.

## Design notes
- **Caps:** `DECOR_CAP_PER_PLACE` (8) and `PER_AGENT_PLANTS` (3) bound how much can be
  planted — the walls are in the code, not the inhabitant's restraint.
- **Aesthetics by default:** plantings are `functional:false`, so they change how a place
  *looks and feels* (its `scenic`, a calmer perception), not energy or any resource.
  Flip `FUNCTIONAL_DECOR = True` to let the `need` hooks gently nudge needs.
- **Perception:** `perceive()` returns affordances for an inhabitant to *weigh*, never
  commands — the same words-as-data wall used everywhere else.

## Licensing
Everything here is **original**, inspired only by the general forms of a garden
(a torii, a rake, river stones, a pine). It derives from no third-party model, so it's
yours and commercial-safe. (The uploaded Zen Temple Set that sparked this is CC BY-NC-SA
by Thingiverse user *Lrplana* and was deliberately **not** used or copied.)

## Seeds from space
When an inhabitant travels out to the wonders / outer space and finds flora, they can
carry a seed home and plant it. In `garden.py`:
- `forage(agent, where)` — find a seed at a wonder: usually a known off-world species
  (the `space` style: Starbell, Driftmoss, Glowcap, Ringfern), sometimes an **all-new
  exotic** invented on the spot (`generate_exotic`) and registered so it becomes
  plantable and drawable — the first of its kind ever seen in the world.
- `plant_seed(place, seed, by)` — plant a foraged seed back home (consumes it from the
  seed bank). Off-world species don't occur natively; foraging is the only way they
  enter a world (`native_plants()` vs `offworld_plants()`).

## Art that remembers where it came from — `art_lineage.py`
A separate additive helper (does not touch core) that fills the song record's existing
`inspired` field from what a composer has actually heard, so an art history grows itself:
- `choose_inspiration(artist, songbook, heard=...)` — pick the song that plausibly
  inspired a new work (weighted by popularity, shared mood/subject, recency).
- `lineage_of` / `describe_chain` — trace a song's chain of influence back to its root
  (the "1,000 dominoes" made legible).
- `roots()` (songs inspired by nothing) and `influence_counts()` (the influential works).
One-line hookup when you extend past the freeze:
`world.new_song(a, title, inst, inspired=choose_inspiration(a.name, world.songbook, heard=a.heard))`

## Wiring the areas into PLACES
The garden areas are drop-in entries for `habitat.py`'s `PLACES`, but adding them edits
the core — do that deliberately when you're ready to extend past the 6.2 freeze.
