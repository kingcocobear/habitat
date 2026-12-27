#!/usr/bin/env python3
"""
art_lineage.py -- make the dominoes knock into each other.

Habitat songs already record a composer, a year, a mood, what they're about, and an
optional `inspired` link. This additive helper FILLS that `inspired` link from what a
composer has actually heard -- so a new song is shaped by the music already in the
world, and an art history grows itself: schools, lineages, a melody you can trace back
through who influenced whom.

It is standard library only and does NOT modify the frozen 6.2 core. The core's
`new_song(a, title, inst, inspired=None)` already accepts `inspired`; this just computes
a good value to pass:

    from art_lineage import choose_inspiration
    insp = choose_inspiration(a.name, world.songbook, heard=getattr(a, "heard", None))
    world.new_song(a, title, inst, inspired=insp)   # the one-line hookup, when you extend past the freeze

Nothing here invents meaning from nothing: if a composer has heard nothing, a song has
no inspiration (a root -- the first domino), and that's recorded honestly too.
"""

import random as _random


def _affinity(info, mood=None, about=None):
    """Small bonus when a candidate shares the new song's mood or subject."""
    b = 0.0
    if mood and info.get("mood") == mood:
        b += 1.5
    if about and info.get("about") == about:
        b += 1.0
    return b


def choose_inspiration(artist_name, songbook, heard=None, mood=None, about=None,
                       rng=None, now_year=None):
    """Pick the song that most plausibly inspired a new work by `artist_name`.

    - Draws only from songs the artist could know: their `heard` list if given,
      otherwise the whole songbook (minus their own songs).
    - Weights by how widely a song is heard (popularity), shared mood/subject, and
      recency -- then picks with a little randomness so lineages aren't deterministic.
    - Returns a title, or None if there's nothing to be inspired by (an honest root).
    """
    rng = rng or _random
    pool = {t: i for t, i in songbook.items() if i.get("composer") != artist_name}
    if heard is not None:
        heard = set(heard)
        pool = {t: i for t, i in pool.items() if t in heard}
    if not pool:
        return None
    titles, weights = [], []
    for t, i in pool.items():
        w = 1.0 + float(i.get("heard", 1))              # popularity
        w += _affinity(i, mood, about)                  # kinship of mood/subject
        if now_year is not None and "year" in i:        # the recent is more present
            w += max(0.0, 2.0 - 0.25 * (now_year - i["year"]))
        titles.append(t); weights.append(max(0.1, w))
    return rng.choices(titles, weights=weights, k=1)[0]


def lineage_of(title, songbook, max_depth=50):
    """Trace a song's chain of influence back toward its root.
    Returns a list [title, what_it_was_inspired_by, ... , the_root]."""
    chain, seen = [], set()
    cur = title
    while cur and cur in songbook and cur not in seen and len(chain) < max_depth:
        chain.append(cur); seen.add(cur)
        cur = songbook[cur].get("inspired")
    return chain


def describe_chain(title, songbook):
    """The domino chain in words: who made each link, and what it grew from."""
    chain = lineage_of(title, songbook)
    if not chain:
        return f"'{title}' is not in the songbook."
    lines = []
    for i, t in enumerate(chain):
        info = songbook.get(t, {})
        who = info.get("composer", "?"); yr = info.get("year", "?")
        tail = " (a root -- nothing came before it)" if i == len(chain) - 1 and not info.get("inspired") else ""
        arrow = "" if i == 0 else "   ↳ grew from "
        lines.append(f"{arrow}'{t}' by {who}, year {yr}{tail}")
    return "\n".join(lines)


def roots(songbook):
    """The founding songs -- those inspired by nothing (the first dominoes)."""
    return [t for t, i in songbook.items() if not i.get("inspired")]


def influence_counts(songbook):
    """How many songs each song directly inspired -- the influential works."""
    out = {}
    for i in songbook.values():
        src = i.get("inspired")
        if src:
            out[src] = out.get(src, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


if __name__ == "__main__":
    # a tiny world history grows itself, one composition at a time
    rng = _random.Random(11)
    songbook = {}
    composers = ["Mira", "Ortho", "Juno", "Wren", "Sol"]
    moods = ["gentle", "bright", "slow", "restless", "wistful"]
    abouts = ["the Shore", "an old friend", "the stars", "the long walk home"]
    heard = {c: [] for c in composers}          # what each composer has been exposed to

    for n in range(14):
        who = rng.choice(composers)
        mood, about = rng.choice(moods), rng.choice(abouts)
        insp = choose_inspiration(who, songbook, heard=heard[who], mood=mood, about=about, now_year=n)
        title = f"{mood.capitalize()} song of {about} #{n}"
        songbook[title] = {"composer": who, "year": n, "inst": "lyre",
                           "heard": 1, "mood": mood, "about": about, "inspired": insp}
        # everyone present 'hears' the new song (and it gets a little more heard)
        for c in composers:
            heard[c].append(title)
        if insp:
            songbook[insp]["heard"] += 1

    print("ROOTS (songs inspired by nothing -- the first dominoes):")
    for r in roots(songbook):
        print(f"  - {r}")

    print("\nMOST INFLUENTIAL (directly inspired the most later songs):")
    for t, n in list(influence_counts(songbook).items())[:3]:
        print(f"  - {t}: inspired {n} song(s)")

    newest = list(songbook)[-1]
    print(f"\nDOMINO CHAIN behind the newest song:")
    print(describe_chain(newest, songbook))
