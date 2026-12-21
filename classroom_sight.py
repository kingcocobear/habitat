"""
classroom_sight.py - Nora-style seeing for the habitat's digital classroom.  Standard library only.

Nora (Nuance Labs) watches and listens nonstop while she talks, so she can react mid-sentence. A small computer
can't run one giant model like hers, so this file stacks three cheap senses and one loop that ties them together:

  1. WorldSight   - what a being can see inside the classroom: a cone in front of it, blocked by walls.
                    Pure math on positions, no pictures, works with any text model (or no model at all).
  2. BoardEyes    - real eyes for the board. When something new is drawn, a snapshot goes to a small local
                    vision model in Ollama (moondream, llava, gemma3, qwen2.5vl). Only on change, and not too often.
  3. CameraCues   - OPTIONAL webcam watcher for the human: raised hand, nodding, looking away. Needs
                    `pip install mediapipe opencv-python`. Frames stay in memory and are never saved or sent anywhere.
                    It is off unless you turn it on with --camera. It can't tell WHO someone is, only what they do.
  4. Watcher      - runs beside the teacher's talking. The senses drop "notices" into it, and between sentences the
                    teacher asks "anything I should stop for?" A raised hand beats a new drawing, which beats small stuff.

Try it with no model, no camera, nothing installed:
    python classroom_sight.py --demo                    a short lesson with a pretend student who raises a hand
    python classroom_sight.py --demo --model moondream  same, but the board is read by a real vision model
    python classroom_sight.py --demo --camera           same, but watching your real webcam for a raised hand
    python test_classroom_sight.py                      the checks
"""
import argparse, base64, heapq, itertools, json, math, struct, threading, time, urllib.request, zlib

# ================================================================== 1. world sight
class Thing:
    """Anything in the room: a being, a desk, the board. x/y in meters, facing in degrees (0 = east, 90 = north)."""
    def __init__(s, name, kind, x, y, facing=0.0, note=""):
        s.name, s.kind, s.x, s.y, s.facing, s.note = name, kind, float(x), float(y), float(facing), note

class Room:
    """A flat classroom. Walls are line segments ((x1, y1), (x2, y2)) that block sight."""
    def __init__(s, w=10, h=8, walls=None):
        s.w, s.h = w, h
        s.walls = list(walls or [])
        s.things = {}
    def add(s, t): s.things[t.name] = t; return t
    def blocked(s, a, b):
        return any(_cross(a, b, w[0], w[1]) for w in s.walls)

def _cross(p, q, r, t):
    """True if segment p-q crosses segment r-t."""
    def side(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = side(r, t, p), side(r, t, q), side(p, q, r), side(p, q, t)
    return (d1 * d2 < 0) and (d3 * d4 < 0)

DIRS = ["ahead", "ahead-left", "left", "behind-left", "behind", "behind-right", "right", "ahead-right"]

class WorldSight:
    """A being's eyes inside the room. Field of view and range differ per being, like real eyes do."""
    def __init__(s, room, fov=120.0, reach=8.0):
        s.room, s.fov, s.reach = room, fov, reach

    def look(s, me):
        """Everything `me` can see right now, nearest first: [(thing, meters, direction word)]."""
        seen = []
        for t in s.room.things.values():
            if t is me: continue
            dx, dy = t.x - me.x, t.y - me.y
            d = math.hypot(dx, dy)
            if d > s.reach: continue
            off = (math.degrees(math.atan2(dy, dx)) - me.facing + 180) % 360 - 180   # -180..180, + is to the left
            if abs(off) > s.fov / 2: continue
            if s.room.blocked((me.x, me.y), (t.x, t.y)): continue
            seen.append((t, round(d, 1), DIRS[int(((off % 360) + 22.5) // 45) % 8]))
        return sorted(seen, key=lambda x: x[1])

    def words(s, me, limit=6):
        """The short sentence a text model gets, like guests.py's scene text but limited to what's in view."""
        seen = s.look(me)[:limit]
        if not seen: return "You don't see anything in front of you."
        parts = [f"{t.name} ({t.kind}{', ' + t.note if t.note else ''}) {d} m {w}" for t, d, w in seen]
        return "You can see: " + "; ".join(parts) + "."

    def grid(s, me, cell=1.0):
        """A tiny text map of only what's visible. A = you, B board, D desk, @ being, # wall, . open, ' ' unseen."""
        W, H = int(s.room.w / cell), int(s.room.h / cell)
        g = [[" "] * W for _ in range(H)]
        mark = {"board": "B", "desk": "D"}
        probe = Thing("_", "_", 0, 0)
        for j in range(H):
            for i in range(W):
                probe.x, probe.y = (i + .5) * cell, (j + .5) * cell
                d = math.hypot(probe.x - me.x, probe.y - me.y)
                off = (math.degrees(math.atan2(probe.y - me.y, probe.x - me.x)) - me.facing + 180) % 360 - 180
                if d <= s.reach and abs(off) <= s.fov / 2:
                    g[j][i] = "#" if s.room.blocked((me.x, me.y), (probe.x, probe.y)) else "."
        for t, _, _ in s.look(me):
            i, j = int(t.x / cell), int(t.y / cell)
            if 0 <= i < W and 0 <= j < H: g[j][i] = mark.get(t.kind, "@")
        i, j = int(me.x / cell), int(me.y / cell)
        if 0 <= i < W and 0 <= j < H: g[j][i] = "A"
        return "\n".join("".join(r) for r in reversed(g))    # north at the top

# ================================================================== 2. board eyes
def png(px):
    """px: list of rows of (r, g, b). Returns PNG bytes. Same tiny writer as perception_test.py."""
    h, w = len(px), len(px[0])
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

class Board:
    """The classroom board. Strokes are lists of (x, y) points from 0..1, drawn by a human or a being."""
    def __init__(s, w=320, h=200):
        s.w, s.h, s.strokes, s.version = w, h, [], 0
        s.lock = threading.Lock()
    def draw(s, points, who="someone"):
        with s.lock: s.strokes.append((who, [(float(x), float(y)) for x, y in points])); s.version += 1
    def wipe(s):
        with s.lock: s.strokes.clear(); s.version += 1
    def snapshot(s):
        """The board as a PNG: dark board, chalk-white lines."""
        px = [[(28, 44, 36)] * s.w for _ in range(s.h)]
        with s.lock: strokes = [p for _, p in s.strokes]
        for pts in strokes:
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] or pts):
                n = max(1, int(max(abs(x2 - x1) * s.w, abs(y2 - y1) * s.h)))
                for k in range(n + 1):
                    x = int((x1 + (x2 - x1) * k / n) * (s.w - 1)); y = int((1 - (y1 + (y2 - y1) * k / n)) * (s.h - 1))
                    for ox in (0, 1):
                        for oy in (0, 1):
                            if 0 <= x + ox < s.w and 0 <= y + oy < s.h:
                                px[y + oy] = px[y + oy][:]; px[y + oy][x + ox] = (235, 235, 225)
        return png(px)

BOARD_PROMPT = ("This is a picture of a classroom chalkboard. Describe what is written or drawn on it in one or two "
                "short sentences, as a teacher would read it. If you can't tell, say so. Don't guess at things that aren't there.")

class BoardEyes:
    """Looks at the board only when it changed, and at most once every `gap` seconds. Remembers the last reading."""
    def __init__(s, board, model=None, url="http://localhost:11434/api/chat", gap=5.0, timeout=90):
        s.board, s.model, s.url, s.gap, s.timeout = board, model, url, gap, timeout
        s.seen_version, s.last_look, s.reading, s.looks, s.errors = 0, 0.0, "The board is empty.", 0, 0
    def changed(s): return s.board.version != s.seen_version
    def look(s, now=None):
        """Returns a new reading if it looked, else None. Never raises: a missing model must not break the class."""
        now = time.time() if now is None else now
        if not s.changed() or now - s.last_look < s.gap: return None
        s.seen_version, s.last_look = s.board.version, now
        if not s.board.strokes:
            s.reading = "The board is empty."; return s.reading
        if not s.model:                                   # no vision model: say what we know for sure, nothing more
            who = sorted({w for w, _ in s.board.strokes})
            n = len(s.board.strokes)
            s.reading = f"Something new is on the board ({n} mark{'s' if n != 1 else ''}, by {', '.join(who)})."
            return s.reading
        try:
            img = base64.b64encode(s.board.snapshot()).decode()
            body = json.dumps({"model": s.model, "stream": False,
                               "messages": [{"role": "user", "content": BOARD_PROMPT, "images": [img]}]}).encode()
            req = urllib.request.Request(s.url, body, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=s.timeout) as r: txt = json.load(r)["message"]["content"]
            s.reading = " ".join(txt.split())[:300] or s.reading; s.looks += 1
        except Exception:
            s.errors += 1
            s.reading = "Something new is on the board, but I couldn't read it."
        return s.reading

# ================================================================== 3. camera cues (optional)
class CameraCues:
    """Watches a webcam for what a student DOES: raises a hand, nods, looks away. Needs mediapipe + opencv.
    Nothing is recorded: each frame is looked at, turned into a few numbers, and thrown away."""
    def __init__(s, watcher, camera=0, fps=8):
        s.watcher, s.camera, s.fps, s.running = watcher, camera, fps, False
        s.nose_y, s.last = [], {}
    @staticmethod
    def available():
        try:
            import cv2, mediapipe  # noqa: F401
            return True
        except Exception:
            return False
    def start(s):
        if not s.available(): return False
        s.running = True
        threading.Thread(target=s._run, daemon=True).start()
        return True
    def stop(s): s.running = False
    def _cue(s, kind, text, prio, now, wait=4.0):
        if now - s.last.get(kind, 0) >= wait:              # don't shout the same thing every frame
            s.last[kind] = now; s.watcher.notice(prio, kind, text)
    def judge(s, nose, wrists, now):
        """The rules, kept apart from the camera so they can be tested. Points are (x, y) with y going DOWN, 0..1."""
        if nose is None:
            s._cue("away", "The student stepped away or looked away.", Watcher.LOW, now, wait=10); return
        if any(w and w[1] < nose[1] - 0.05 for w in wrists):
            s._cue("hand", "The student raised their hand.", Watcher.URGENT, now)
        s.nose_y = (s.nose_y + [nose[1]])[-12:]
        if len(s.nose_y) >= 8:
            ys, swing = s.nose_y, max(s.nose_y) - min(s.nose_y)
            flips = sum(1 for a, b, c in zip(ys, ys[1:], ys[2:]) if (b - a) * (c - b) < 0)
            if 0.02 < swing < 0.12 and flips >= 2:
                s._cue("nod", "The student is nodding along.", Watcher.LOW, now, wait=8); s.nose_y = []
    def _run(s):
        import cv2, mediapipe as mp
        pose = mp.solutions.pose.Pose(model_complexity=0)
        cap = cv2.VideoCapture(s.camera)
        try:
            while s.running:
                ok, frame = cap.read()
                if not ok: time.sleep(.5); continue
                res = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)); del frame   # numbers only from here on
                nose, wrists = None, []
                if res.pose_landmarks:
                    L = res.pose_landmarks.landmark
                    if L[0].visibility > .5: nose = (L[0].x, L[0].y)
                    wrists = [(L[i].x, L[i].y) if L[i].visibility > .5 else None for i in (15, 16)]
                s.judge(nose, wrists, time.time())
                time.sleep(1 / s.fps)
        finally:
            cap.release(); pose.close()

# ================================================================== 4. the watcher loop
class Watcher:
    """The part that makes it feel like Nora: senses keep noticing things while the teacher talks.
    Between sentences the teacher calls interrupt(); it gets back the most important notice, or None."""
    URGENT, NORMAL, LOW = 0, 1, 2
    def __init__(s, keep=20):
        s.q, s.lock, s.n, s.keep, s.log = [], threading.Lock(), itertools.count(), keep, []
    def notice(s, prio, kind, text):
        with s.lock:
            heapq.heappush(s.q, (prio, next(s.n), kind, text))
            s.q = heapq.nsmallest(s.keep, s.q); heapq.heapify(s.q)
            s.log = (s.log + [(time.time(), kind, text)])[-50:]
    def interrupt(s, at_most=NORMAL):
        """The most important notice worth stopping for (URGENT or NORMAL by default). Low ones wait for a pause."""
        with s.lock:
            if s.q and s.q[0][0] <= at_most:
                p, _, kind, text = heapq.heappop(s.q); return {"prio": p, "kind": kind, "text": text}
        return None
    def pause_notes(s):
        """Everything left, including the small stuff, for when the teacher reaches a natural pause."""
        with s.lock:
            out = [{"prio": p, "kind": k, "text": t} for p, _, k, t in sorted(s.q)]; s.q = []
        return out

class SightLoop:
    """Runs the in-world senses in the background: the being's view and the board, a few times a second."""
    def __init__(s, watcher, sight, me, eyes=None, hz=4):
        s.watcher, s.sight, s.me, s.eyes, s.hz, s.running = watcher, sight, me, eyes, hz, False
        s.last_view = set()
    def tick(s, now=None):
        view = {t.name for t, _, _ in s.sight.look(s.me)}
        for name in sorted(view - s.last_view):
            t = s.sight.room.things[name]
            if t.kind == "being": s.watcher.notice(Watcher.LOW, "arrive", f"{name} came into view.")
        s.last_view = view
        if s.eyes and s.eyes.changed():
            reading = s.eyes.look(now)
            if reading: s.watcher.notice(Watcher.NORMAL, "board", reading)
    def start(s):
        s.running = True
        def run():
            while s.running: s.tick(); time.sleep(1 / s.hz)
        threading.Thread(target=run, daemon=True).start()
    def stop(s): s.running = False

# ================================================================== demo
LESSON = ["Today we're looking at slope.", "Slope tells you how steep a line is.",
          "You find it by taking the rise and dividing it by the run.", "So a line that goes up 2 for every 1 across has a slope of 2.",
          "A flat line has a slope of zero.", "That's the core idea for today."]

def teach(watcher, say=print, lesson=LESSON, beat=0.6, student=None):
    """Talk through a lesson, checking the watcher between sentences, like Nora reacting mid-conversation."""
    for i, line in enumerate(lesson):
        if student: student(i)
        n = watcher.interrupt()
        while n:
            if n["kind"] == "hand": say("  (stops) Yes? I see your hand up. Go ahead.")
            elif n["kind"] == "board": say(f"  (glances at the board) {n['text']}")
            else: say(f"  ({n['text']})")
            n = watcher.interrupt()
        say(line); time.sleep(beat)
    for n in watcher.pause_notes(): say(f"  (at the pause) {n['text']}")

def demo(model=None, camera=False, beat=0.6, say=print):
    room = Room(10, 8, walls=[((6, 0), (6, 3))])
    teacher = room.add(Thing("Ms. Vale", "being", 5, 1.5, facing=90))
    room.add(Thing("Board", "board", 5, 7.5, note="the class board"))
    room.add(Thing("Desk 1", "desk", 3, 4)); room.add(Thing("Behind the wall", "desk", 8, 1.5))
    board, watcher = Board(), Watcher()
    sight = WorldSight(room, fov=200, reach=9)
    eyes = BoardEyes(board, model=model, gap=1.0)
    loop = SightLoop(watcher, sight, teacher, eyes, hz=10)
    say("What the teacher can see: " + sight.words(teacher))
    say(sight.grid(teacher)); say("")
    cam = None
    if camera:
        cam = CameraCues(watcher)
        say("Watching your webcam for a raised hand (nothing is saved)." if cam.start() else
            "Camera cues need: pip install mediapipe opencv-python. Using the pretend student instead.")
    def pretend(i):                                  # stands in for a real student when no camera is on
        if cam and cam.running: return
        if i == 2: watcher.notice(Watcher.URGENT, "hand", "The student raised their hand.")
        if i == 3:
            board.draw([(.2, .2), (.8, .8)], who="the student")    # a sloped line
            loop.tick(); room.add(Thing("Pip", "being", 4, 5)); loop.tick()
    loop.tick(); loop.start()
    teach(watcher, say=say, beat=beat, student=pretend)
    loop.stop()
    if cam: cam.stop()
    return watcher

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="run the short lesson")
    ap.add_argument("--model", help="an Ollama vision model for reading the board, e.g. moondream or llava")
    ap.add_argument("--camera", action="store_true", help="watch the webcam for a raised hand (needs mediapipe + opencv)")
    ap.add_argument("--save-board", help="write the demo board picture to this PNG file")
    a = ap.parse_args()
    if a.save_board:
        b = Board(); b.draw([(.2, .2), (.8, .8)]); open(a.save_board, "wb").write(b.snapshot()); print("saved", a.save_board)
    elif a.demo: demo(model=a.model, camera=a.camera)
    else: ap.print_help()
