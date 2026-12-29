#!/usr/bin/env python3
"""
garden.py -- a light, additive decor layer for Habitat.
Standard library only. Does NOT import or modify the frozen 6.2 core; it just
reads the catalog and keeps its own state, so you can try it without unfreezing
anything.

What it is: inhabitants can plant ornaments and trees around a place for
AESTHETICS. Each planted thing adds "scenic" to the place, with diminishing
returns and a cap, so a place can't be buried under decor -- "within reason,"
where the reason is this code, not the inhabitant's restraint.

What it is NOT: a resource sim. Trees default to functional:false, so by default
planting changes how a place LOOKS and FEELS (scenic / a gently-touched need in
perception), not energy or oxygen. Flip FUNCTIONAL_DECOR = True to let the
need-hooks actually nudge needs.
"""

import json
import math
import time
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name("garden_catalog.json")

# ---- knobs ----
DECOR_CAP_PER_PLACE = 8      # most planted things one place will hold
SCENIC_CEILING = 1.0         # a place's total scenic never exceeds this
DIMINISH = 0.6               # each additional item of the same kind counts less
FUNCTIONAL_DECOR = False     # False = pure aesthetics; True = need-hooks nudge needs
PER_AGENT_PLANTS = 3         # an inhabitant may plant at most this many at once
COMFORT_SCENIC = 0.8         # at/above this a place looks lovely; auto-planting leaves it alone


class GardenError(Exception):
    """A planting that hit a wall (unknown item, place full, agent over limit)."""


def load_catalog(path=CATALOG_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Garden:
    """Decor planted around places. State is a plain dict, JSON-serialisable."""

    def __init__(self, catalog=None):
        self.cat = catalog or load_catalog()
        self.decor = self.cat.get("decor", {})
        self.trees = self.cat.get("trees", {})
        self.plants = self.cat.get("plants", {})     # shrubs, flowers, grasses, arid plants
        self.plots = {}          # place -> list of {id, key, kind, by, tick}
        self.seed_bank = []      # seeds foraged off-world, waiting to be planted
        self._seq = 0
        self._exotic_n = 0

    # ---- the catalog, for a chooser ----

    def choices(self):
        """Everything an inhabitant (or you) can pick from, as structured data."""
        return {
            "places": self.cat.get("places", {}),
            "decor": {k: {"name": v["name"], "scenic": v["scenic"], "size": v["size"],
                          "style": v.get("style"), "affords": v["affords"]} for k, v in self.decor.items()},
            "trees": {k: {"name": v["name"], "scenic": v["scenic"], "season": v["season"],
                          "style": v.get("style"), "affords": v["affords"]} for k, v in self.trees.items()},
            "plants": {k: {"name": v["name"], "scenic": v["scenic"], "size": v["size"],
                           "style": v.get("style"), "affords": v["affords"]} for k, v in self.plants.items()},
        }

    def _lookup(self, key):
        if key in self.decor:
            return "decor", self.decor[key]
        if key in self.trees:
            return "tree", self.trees[key]
        if key in self.plants:
            return "plant", self.plants[key]
        raise GardenError(f"'{key}' is not in the garden catalog")

    # ---- planting: the bounded "inhabitants choose" entrypoint ----

    def plant(self, place, key, by="world", tick=None):
        """Plant one item at a place. Enforces the caps (the wall). Returns the record."""
        kind, item = self._lookup(key)
        plot = self.plots.setdefault(place, [])
        if len(plot) >= DECOR_CAP_PER_PLACE:
            raise GardenError(f"{place} already holds its limit of {DECOR_CAP_PER_PLACE} plantings")
        if by != "world":
            mine = sum(1 for p in plot if p["by"] == by)
            if mine >= PER_AGENT_PLANTS:
                raise GardenError(f"{by} has already planted {PER_AGENT_PLANTS} things here")
        self._seq += 1
        rec = {"id": self._seq, "key": key, "kind": kind,
               "by": by, "tick": tick if tick is not None else int(time.time())}
        plot.append(rec)
        return rec

    def _place_style(self, place):
        return self.cat.get("places", {}).get(place, {}).get("style")

    def candidates(self, styles=None):
        """Catalog keys an inhabitant could plant, optionally filtered to some styles."""
        out = []
        for store, _kind in ((self.decor, "decor"), (self.trees, "tree"), (self.plants, "plant")):
            for key, meta in store.items():
                if meta.get("found_offworld"):
                    continue                     # off-world species only arrive as foraged seeds
                if styles is None or meta.get("style") in styles:
                    out.append(key)
        return out

    def auto_plant(self, agent_name, place, prefer_styles=None, rng=None):
        """An inhabitant furnishes a sparse place over time -- bounded, and only if it needs it.

        - Does nothing once the place already looks lovely (>= COMFORT_SCENIC) -- restraint by design.
        - Picks from the place's own style, plus any styles the inhabitant prefers.
        - Weighted toward higher-scenic choices, with randomness, so it isn't deterministic-ugly.
        - Still passes through plant(), so every cap (per place, per agent) is enforced.
        Returns the planting record, or None if it chose to leave the place as it is.
        """
        import random as _random
        rng = rng or _random
        if self.effective_scenic(place) >= COMFORT_SCENIC:
            return None
        if len(self.plots.get(place, [])) >= DECOR_CAP_PER_PLACE:
            return None
        styles = set(filter(None, [self._place_style(place)] + list(prefer_styles or [])))
        pool = self.candidates(styles or None)
        # don't double up on something already here if there's anything new to add
        here = {p["key"] for p in self.plots.get(place, [])}
        fresh = [k for k in pool if k not in here] or pool
        if not fresh:
            return None
        weights = [float(self._lookup(k)[1]["scenic"]) for k in fresh]
        key = rng.choices(fresh, weights=weights, k=1)[0]
        try:
            return self.plant(place, key, by=agent_name)
        except GardenError:
            return None

    # ---- seeds from space: forage at a wonder, carry the seed home, plant it ----

    def native_plants(self):
        """Plants that occur in-world by default (everything except off-world finds)."""
        return {k: v for k, v in self.plants.items() if not v.get("found_offworld")}

    def offworld_plants(self):
        return {k: v for k, v in self.plants.items() if v.get("found_offworld")}

    _SYL_A = ["ae", "xi", "vol", "lu", "zan", "quo", "the", "ny", "or", "sel", "pha", "cy"]
    _SYL_B = ["lara", "mir", "theon", "vash", "nel", "quane", "dros", "lyn", "sora", "pex"]

    def generate_exotic(self, rng=None):
        """Invent an ENTIRELY NEW plant species found off-world (original, procedural),
        register it so it becomes plantable and drawable, and return its key."""
        import random as _random
        rng = rng or _random
        self._exotic_n += 1
        key = f"exotic_{self._exotic_n}"
        name = (rng.choice(self._SYL_A) + rng.choice(self._SYL_B)).capitalize()
        leaf = rng.choice(["#3f7f86", "#6a7fa0", "#48566b", "#3f8a7a", "#5a6f8a", "#4a7a6a"])
        bloom = rng.choice(["#e7d79a", "#b7a9d6", "#6fd6cf", "#d68ab0", "#9ad6c0", "#e0a9d6"])
        self.plants[key] = {
            "name": name, "style": "space", "scenic": round(rng.uniform(0.55, 0.75), 2),
            "size": rng.choice(["small", "mid"]), "glyph": rng.choice(["starbell", "driftmoss", "glowcap", "ringfern"]),
            "palette": {"leaf": leaf, "bloom": bloom}, "functional": False, "found_offworld": True,
            "affords": f"an unknown species carried back from a wonder; the first {name} ever seen in this world",
        }
        return key

    def forage(self, agent_name, where="a wonder", rng=None, novelty=0.35):
        """An inhabitant out in the wonders/outer space finds a seed and carries it home.
        Mostly a known off-world species; sometimes (novelty) an all-new exotic one.
        Adds the seed to the bank and returns it."""
        import random as _random
        rng = rng or _random
        known = list(self.offworld_plants())
        if not known or rng.random() < novelty:
            key = self.generate_exotic(rng)
        else:
            key = rng.choice(known)
        seed = {"species": key, "name": self.plants[key]["name"],
                "found_by": agent_name, "where": where, "tick": int(time.time())}
        self.seed_bank.append(seed)
        return seed

    def plant_seed(self, place, seed, by=None):
        """Plant a foraged seed. Consumes it from the bank. Returns the planting record."""
        if seed not in self.seed_bank:
            raise GardenError("that seed isn't in the bank (forage it first)")
        rec = self.plant(place, seed["species"], by=by or seed["found_by"])
        self.seed_bank.remove(seed)
        return rec

    def remove(self, place, plant_id):
        plot = self.plots.get(place, [])
        before = len(plot)
        self.plots[place] = [p for p in plot if p["id"] != plant_id]
        return len(self.plots[place]) < before

    # ---- scenic, within reason ----

    def scenic_bonus(self, place):
        """How much scenic the plantings add to a place. Diminishing returns per kind,
        summed, then capped at SCENIC_CEILING so decor can't run away."""
        by_key = {}
        for p in self.plots.get(place, []):
            by_key.setdefault(p["key"], 0)
            by_key[p["key"]] += 1
        total = 0.0
        for key, n in by_key.items():
            _, item = self._lookup(key)
            base = float(item["scenic"])
            # 1 + DIMINISH + DIMINISH^2 + ... for n copies
            mult = sum(DIMINISH ** i for i in range(n))
            total += base * mult
        return min(total, SCENIC_CEILING)

    def effective_scenic(self, place):
        """Base place scenic (from the catalog's places, if present) + decor bonus, capped."""
        base = float(self.cat.get("places", {}).get(place, {}).get("scenic", 0.0))
        return min(base + self.scenic_bonus(place), SCENIC_CEILING)

    def need_touch(self, place):
        """If FUNCTIONAL_DECOR, which needs the plantings gently touch, and how much.
        Returns {need: amount}. Aesthetics by default -> empty."""
        if not FUNCTIONAL_DECOR:
            return {}
        out = {}
        for p in self.plots.get(place, []):
            item = self.decor.get(p["key"]) or self.trees.get(p["key"], {})
            need = item.get("need") if p["kind"] == "decor" else None
            if need:
                out[need] = round(out.get(need, 0.0) + 0.05, 3)
        return out

    # ---- perception: what an inhabitant standing here senses ----

    def perceive(self, place, limit=6):
        """Structured perception of a place's decor -- data to weigh, not instructions.
        This is what you'd feed an inhabitant's senses, in their own words of affordance."""
        items = []
        for p in self.plots.get(place, [])[:limit]:
            _, meta = self._lookup(p["key"])
            items.append({"it": p["key"], "name": meta["name"], "kind": p["kind"],
                          "affords": meta["affords"], "planted_by": p["by"]})
        return {"place": place, "scenic": round(self.effective_scenic(place), 3),
                "feeling": self._feeling(self.effective_scenic(place)), "things": items}

    @staticmethod
    def _feeling(scenic):
        return ("a plain, open space" if scenic < 0.3 else
                "pleasant, a little cared-for" if scenic < 0.6 else
                "calm and composed" if scenic < 0.85 else
                "strikingly serene")

    # ---- render feed: self-contained data for a 3D/visual client ----

    def render_feed(self):
        """Per-place list of planted items with everything a renderer needs to draw them
        (kind, name, scenic, who planted it, style, and the shape/palette fields), so a
        client doesn't need the catalog file. Shape: {place: [ {..item..}, ... ]}."""
        out = {}
        for place, items in self.plots.items():
            lst = []
            for p in items:
                kind, meta = self._lookup(p["key"])
                entry = {"key": p["key"], "kind": kind, "name": meta.get("name", p["key"]),
                         "scenic": meta.get("scenic", 0.3), "by": p.get("by"),
                         "style": meta.get("style"), "offworld": bool(meta.get("found_offworld"))}
                if kind == "tree":
                    entry["canopy"] = meta.get("canopy"); entry["palette"] = meta.get("palette")
                else:
                    entry["glyph"] = meta.get("glyph"); entry["palette"] = meta.get("palette")
                lst.append(entry)
            if lst:
                out[place] = lst
        return out

    # ---- persistence ----

    def to_json(self):
        exotics = {k: v for k, v in self.plants.items() if k.startswith("exotic_")}      # species invented in this world
        return json.dumps({"plots": self.plots, "seq": self._seq, "seeds": self.seed_bank,
                           "exotics": exotics, "exotic_n": self._exotic_n})

    def load_json(self, s):
        d = json.loads(s)
        self.plots, self._seq = d.get("plots", {}), d.get("seq", 0)
        self.seed_bank, self._exotic_n = d.get("seeds", []), d.get("exotic_n", 0)      # older saves have none of these
        self.plants.update(d.get("exotics", {}))
        for plot in self.plots.values():
            for p in plot: self._lookup(p["key"])                                       # fail now, not while drawing
        return self


# ---- a tiny self-check when run directly ----

if __name__ == "__main__":
    import random
    g = Garden()
    ch = g.choices()
    print(f"catalog: {len(ch['places'])} places, {len(ch['decor'])} ornaments, "
          f"{len(ch['trees'])} trees, {len(ch['plants'])} plants\n")

    # 1) hand-planting respects the per-agent cap
    print("hand-planting in the Zen Garden:")
    for key, who in [("sanzon_seki", "Mira"), ("stone_lantern", "Mira"),
                     ("japanese_maple", "Ortho"), ("raked_sand", "Mira"), ("moss_rock", "Mira")]:
        try:
            g.plant("Zen Garden", key, by=who, tick=1200)
            print(f"  + {who:6} planted {g._lookup(key)[1]['name']}")
        except GardenError as e:
            print(f"  ! refused: {e}")

    # 2) inhabitants auto-furnish a PLAIN existing place (not in the garden catalog, so
    #    base scenic is 0) with cottage touches over time -- then stop once it looks lovely.
    print("\nQuiet Plaza is plain; inhabitants add cottage touches over time:")
    rng = random.Random(7)
    folks = ["Ortho", "Mira", "Juno", "Wren"]
    for step in range(12):
        who = folks[step % len(folks)]
        rec = g.auto_plant(who, "Quiet Plaza", prefer_styles=["cottage"], rng=rng)
        if rec is None:
            print(f"  step {step:2}: everyone leaves it be "
                  f"(scenic {g.effective_scenic('Quiet Plaza'):.2f} -- lovely enough now)")
            break
        print(f"  step {step:2}: {who:5} + {g._lookup(rec['key'])[1]['name']:16} "
              f"(scenic now {g.effective_scenic('Quiet Plaza'):.2f})")

    print("\nwhat an inhabitant perceives standing in Quiet Plaza:")
    v = g.perceive("Quiet Plaza")
    print(f"  scenic {v['scenic']} -> \"{v['feeling']}\"")
    for t in v["things"]:
        print(f"   - {t['name']} ({t['kind']}, by {t['planted_by']}): {t['affords']}")

    # 3) seeds from space: forage at wonders, carry them home, plant them in the Grove
    print("\nWren travels out to the wonders and brings seeds home:")
    rng2 = random.Random(3)
    for _ in range(3):
        seed = g.forage("Wren", where="a ringed world", rng=rng2)
        print(f"  found a seed: {seed['name']} (at {seed['where']})")
    print("  Wren plants them back in The Grove:")
    for seed in list(g.seed_bank):
        rec = g.plant_seed("The Grove", seed)
        print(f"   + planted {g._lookup(rec['key'])[1]['name']} "
              f"-- {g._lookup(rec['key'])[1]['affords']}")
    print(f"  The Grove now feels: \"{g.perceive('The Grove')['feeling']}\" "
          f"(scenic {g.effective_scenic('The Grove'):.2f})")
