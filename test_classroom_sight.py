"""Checks for classroom_sight.py. Run: python test_classroom_sight.py   (no model, camera or installs needed)"""
import base64, json, threading, unittest, zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import classroom_sight as cs

def room():
    r = cs.Room(10, 8, walls=[((6, 0), (6, 3))])
    me = r.add(cs.Thing("T", "being", 5, 1.5, facing=90))
    r.add(cs.Thing("Board", "board", 5, 7.5)); r.add(cs.Thing("Desk", "desk", 3, 4))
    r.add(cs.Thing("Hidden", "desk", 8, 1.5)); r.add(cs.Thing("Behind", "being", 5, 0.5))
    return r, me

class Sight(unittest.TestCase):
    def test_cone_wall_and_range(self):
        r, me = room()
        names = [t.name for t, _, _ in cs.WorldSight(r, fov=200, reach=9).look(me)]
        self.assertIn("Board", names); self.assertIn("Desk", names)
        self.assertNotIn("Hidden", names)                       # behind the wall
        self.assertNotIn("Behind", names)                       # behind the teacher
        self.assertNotIn("Board", [t.name for t, _, _ in cs.WorldSight(r, reach=3).look(me)])   # too far
    def test_nearest_first_and_directions(self):
        r, me = room()
        seen = cs.WorldSight(r, fov=200, reach=9).look(me)
        self.assertEqual([t.name for t, _, _ in seen], ["Desk", "Board"])
        self.assertEqual(dict((t.name, w) for t, _, w in seen), {"Desk": "ahead-left", "Board": "ahead"})
    def test_words_and_grid(self):
        r, me = room(); s = cs.WorldSight(r, fov=200, reach=9)
        self.assertTrue(s.words(me).startswith("You can see: Desk"))
        g = s.grid(me); self.assertIn("A", g); self.assertIn("B", g); self.assertIn("D", g)
        self.assertEqual(len(g.splitlines()), 8)
        self.assertIn("don't see", cs.WorldSight(r, fov=10, reach=1).words(me))

class Fake(BaseHTTPRequestHandler):
    got = []
    def log_message(self, *a): pass
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.got.append(d)
        body = json.dumps({"message": {"content": "A straight line going up to the right."}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

class BoardTest(unittest.TestCase):
    def test_png_is_valid(self):
        b = cs.Board(40, 20); b.draw([(0, 0), (1, 1)]); p = b.snapshot()
        self.assertTrue(p.startswith(b"\x89PNG"))
        raw = zlib.decompress(p[p.index(b"IDAT") + 4:p.index(b"IEND") - 8])
        self.assertEqual(len(raw), 20 * (1 + 40 * 3))
        self.assertIn(bytes((235, 235, 225)), raw)               # chalk got drawn
    def test_only_looks_on_change_and_respects_gap(self):
        b = cs.Board(); e = cs.BoardEyes(b, gap=5)
        self.assertIsNone(e.look(now=100))                       # nothing changed
        b.draw([(0, 0), (1, 1)], who="Pip")
        self.assertIn("Pip", e.look(now=100))
        b.draw([(0, 1), (1, 0)])
        self.assertIsNone(e.look(now=102))                       # too soon
        self.assertIn("2 marks", e.look(now=106))
        b.wipe(); self.assertEqual(e.look(now=112), "The board is empty.")
    def test_vision_model_call(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            b = cs.Board(); b.draw([(.2, .2), (.8, .8)])
            e = cs.BoardEyes(b, model="moondream", url=f"http://127.0.0.1:{srv.server_port}/api/chat", gap=0)
            self.assertEqual(e.look(), "A straight line going up to the right.")
            msg = Fake.got[-1]["messages"][0]
            self.assertEqual(Fake.got[-1]["model"], "moondream")
            self.assertTrue(base64.b64decode(msg["images"][0]).startswith(b"\x89PNG"))
        finally:
            srv.shutdown()
    def test_missing_model_never_breaks(self):
        b = cs.Board(); b.draw([(0, 0), (1, 1)])
        e = cs.BoardEyes(b, model="x", url="http://127.0.0.1:9/api/chat", gap=0, timeout=2)
        self.assertIn("couldn't read", e.look()); self.assertEqual(e.errors, 1)

class WatcherTest(unittest.TestCase):
    def test_priority_order_and_low_waits(self):
        w = cs.Watcher()
        w.notice(w.LOW, "nod", "nodding"); w.notice(w.NORMAL, "board", "new drawing"); w.notice(w.URGENT, "hand", "hand up")
        self.assertEqual(w.interrupt()["kind"], "hand"); self.assertEqual(w.interrupt()["kind"], "board")
        self.assertIsNone(w.interrupt())                         # small stuff doesn't interrupt
        self.assertEqual([n["kind"] for n in w.pause_notes()], ["nod"])
    def test_camera_rules_without_a_camera(self):
        w = cs.Watcher(); c = cs.CameraCues(w)
        c.judge((.5, .4), [(.4, .2), None], now=10)              # wrist above nose
        self.assertEqual(w.interrupt()["kind"], "hand")
        c.judge((.5, .4), [(.4, .2), None], now=11)              # same hand a second later: not repeated
        self.assertIsNone(w.interrupt())
        for i, y in enumerate([.40, .44, .40, .44, .40, .44, .40, .44]):
            c.judge((.5, y), [None, None], now=20 + i)
        self.assertEqual(w.pause_notes()[0]["kind"], "nod")
        c.judge(None, [], now=40); self.assertEqual(w.pause_notes()[0]["kind"], "away")
    def test_demo_reacts_to_hand_board_and_arrival(self):
        out = []; cs.demo(beat=0, say=out.append)
        text = "\n".join(out)
        self.assertIn("I see your hand up", text)
        self.assertIn("glances at the board", text)
        self.assertIn("Pip came into view", text)
        self.assertLess(text.index("I see your hand up"), text.index("rise and dividing"))   # stopped mid-lesson

if __name__ == "__main__":
    unittest.main(verbosity=2)
