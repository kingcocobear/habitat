"""
live.py - switches the garden on in a running habitat.  Standard library only.

habitat.py stays frozen: this file wraps the world from outside, the same way guests.install() does.
guests.setup() calls attach() when the habitat starts with --serve or --ai, and then:

  - now and then a being plants something where it is standing, until the place looks lovely (garden.py's caps apply)
  - a being that comes home from a trip where it saw a wonder brings a seed back and plants it
  - the garden is saved beside the world: my_world.json gets my_world.garden.json, and --load brings both back

It uses its own random numbers, so a seeded world lives exactly the same life with or without the garden. That is
also why planting isn't written into a being's memories: memories steer its later choices.
"""
import importlib.util, os, random

PLANT_EVERY = 40                 # ticks between chances to plant
STYLES = {                       # what suits each of the habitat's own places
    "The Hearth": ["cottage", "night"], "Glass Gardens": ["cottage", "meadow"], "Observatory": ["night", "zen"],
    "The Shore": ["zen"], "Quiet Plaza": ["zen", "cottage"], "The Grove": ["zen", "meadow"], "The Stage": ["night"],
    "Workshop": ["cottage"], "The Archive": ["zen"], "The Nursery": ["meadow", "cottage"],
    "The Gallery": ["zen", "night"], "The Wilds": ["desert", "meadow"],
}


def _garden_module():
    spec = importlib.util.spec_from_file_location("habitat_garden", os.path.join(os.path.dirname(os.path.abspath(__file__)), "garden.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def sidecar(path):
    """world.json -> world.garden.json"""
    root, ext = os.path.splitext(path)
    return root + ".garden" + (ext or ".json")


def attach(world, load_path=None):
    """Give this world a living garden. Returns a line to print. Safe to call twice."""
    if getattr(world, "garden", None) is not None: return "the garden is already growing"
    G = _garden_module()
    g, note = G.Garden(), "the garden is growing"
    side = sidecar(load_path) if load_path else None
    if side and os.path.exists(side):
        try:
            with open(side, encoding="utf-8") as f: g.load_json(f.read())
            note = f"the garden is back from {side}"
        except (OSError, ValueError, KeyError, TypeError, AttributeError, G.GardenError) as e:
            g = G.Garden()                       # never let a bad garden file stop the world, and never overwrite it either
            try: os.replace(side, side + ".broken"); note = f"could not read {side} ({e}); kept it as {side}.broken and started a new garden"
            except OSError: note = f"could not read {side} ({e}); started a new garden"
    rng = random.Random(f"garden {world.cosmos_seed} {world.t}")
    raw_tick, raw_save = world.tick, world.save

    def tick():
        away = [(a, a.expedition) for a in world.agents if a.expedition]
        raw_tick()
        for a, trip in away:                     # home again, alive, and it saw something out there
            if a.expedition or a not in world.agents or not getattr(trip, "wonders", None): continue
            if len(g.plots.get(a.place, [])) >= G.DECOR_CAP_PER_PLACE: continue
            if sum(p["by"] == a.name for p in g.plots.get(a.place, [])) >= G.PER_AGENT_PLANTS: continue
            seed = g.forage(a.name, where=str(trip.wonders[-1][-1]), rng=rng)
            g.plant_seed(a.place, seed)["tick"] = world.t
        if world.t % PLANT_EVERY == 0:
            home = [a for a in world.agents if not a.expedition]
            if home:
                a = rng.choice(home)
                rec = g.auto_plant(a.name, a.place, prefer_styles=STYLES.get(a.place, ["cottage"]), rng=rng)
                if rec: rec["tick"] = world.t

    def save(path):
        raw_save(path)
        tmp = sidecar(path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f: f.write(g.to_json())
        os.replace(tmp, sidecar(path))

    world.garden, world.tick, world.save = g, tick, save
    return note
