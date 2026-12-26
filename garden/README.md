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

## Wiring the areas into PLACES
The garden areas are drop-in entries for `habitat.py`'s `PLACES`, but adding them edits
the core — do that deliberately when you're ready to extend past the 6.2 freeze.
