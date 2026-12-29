"""Checks for the running garden and the 3D view. Run: python test_garden_live.py"""
import argparse, json, os, re, tempfile, unittest, urllib.error, urllib.request
import habitat, guests


def world(seed=4, garden=True, load=None):
    w = habitat.World.load(load) if load else habitat.World(seed, 12)
    if garden: guests.attach_garden(w, load)
    guests.install(w)
    return w


class GardenLive(unittest.TestCase):
    def test_beings_plant_and_caps_hold(self):
        w = world()
        for _ in range(4000): w.tick()
        feed = w.garden.render_feed()
        self.assertGreater(len(feed), 3)
        self.assertTrue(all(len(v) <= 8 for v in feed.values()))
        self.assertTrue(set(feed) <= set(habitat.PLACES))

    def test_offworld_plants_only_come_from_seeds(self):
        w = world()
        self.assertFalse(any(w.garden.plants.get(k, {}).get("found_offworld") for k in w.garden.candidates()))
        a = w.agents[0]
        class Trip: wonders = [[[0, 0, 0], "a singing canyon on Bopo I"]]
        a.expedition = Trip()
        raw = w.fly; w.fly = lambda x, gone: setattr(x, "expedition", None) if x is a else raw(x, gone)
        w.tick()
        found = [i for v in w.garden.render_feed().values() for i in v if i["offworld"]]
        self.assertEqual([i["by"] for i in found], [a.name])

    def test_world_lives_the_same_life_either_way(self):
        def life(garden):
            w = world(9, garden)
            for _ in range(6000): w.tick()
            return json.dumps(w.to_dict(), sort_keys=True, default=str)
        self.assertEqual(life(True), life(False))

    def test_save_and_load_keep_new_species(self):
        w = world()
        for _ in range(500): w.tick()
        g = w.garden; key = g.generate_exotic(); g.plant("The Grove", key, by="Wren")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.json"); w.save(p)
            self.assertEqual(world(load=p).garden.render_feed(), g.render_feed())

    def test_broken_garden_file_does_not_stop_the_world(self):
        w = world()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "w.json"); w.save(p); side = os.path.join(d, "w.garden.json")
            with open(side, "w") as f: f.write("{nope")
            world(load=p).tick()
            self.assertTrue(os.path.exists(side + ".broken"))


class View3D(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = habitat.World(4, 12); guests.attach_garden(cls.w); cls.srv = guests.serve(cls.w, 0)
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"
        for _ in range(500): cls.w.tick()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown(); cls.srv.server_close()
    def get(self, path):
        with urllib.request.urlopen(self.url + path) as r: return r.headers, r.read().decode()

    def test_every_script_the_page_needs_is_served_here(self):
        _, page = self.get("/3d")
        self.assertNotIn("cdn.jsdelivr.net", page)
        todo = [("/vendor/three/addons/" + m) for m in re.findall(r'from "three/addons/([^"]+)"', page)] + ["/vendor/three/three.module.min.js"]
        seen = set()
        while todo:
            p = todo.pop()
            if p in seen: continue
            seen.add(p); head, body = self.get(p)
            self.assertIn("javascript", head["Content-Type"])
            if "addons" in p: todo += [os.path.normpath(os.path.join(os.path.dirname(p), m)).replace(os.sep, "/") for m in re.findall(r"from '(\.[^']+)'", body)]
        self.assertGreater(len(seen), 12)

    def test_garden_feed_has_plants(self):
        self.assertTrue(json.loads(self.get("/garden")[1])["places"])

    def test_only_library_files_are_served(self):
        for p in ("/vendor/three/../../../habitat.py", "/vendor/three/%2e%2e/habitat.py", "/vendor/three/LICENSE"):
            with self.assertRaises(urllib.error.HTTPError): self.get(p)


if __name__ == "__main__": unittest.main()
