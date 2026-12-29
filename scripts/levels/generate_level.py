#!/usr/bin/env python3
"""Generate OpenDungeonsPlus levels that do not all look alike.

A map is not one noise recipe with other numbers. It starts from a layout,
which decides how the whole space is organised (a maze, an archipelago, a
volcano, a ruined city...), and draws everything else on top: where the keepers
start, the shape of their bases, how the gold lies, who guards it.

    generate_level.py --list                       what can be asked for
    generate_level.py -o out                       one map, everything random
    generate_level.py --count 12 --preview -o out  a batch, layouts all different
    generate_level.py --layout labyrinth --players 3 --size 90x120 --seed 7
    generate_level.py --layout caverns+river       two layouts sharing a map

The same options and seed always give the same map. Only the Python 3 standard
library is needed. Every map is checked before it is written: keepers can reach
each other and every portal by digging, but nothing can walk into a start or to
a keeper's portal before someone digs; nothing stands in rock, water or lava,
and each keeper has a comparable amount of gold nearby.
"""
import argparse
import heapq
import math
import random
import struct
import sys
import zlib
from collections import deque
from pathlib import Path

DIRT, GOLD, ROCK, WATER, LAVA, GEM = 1, 2, 3, 4, 5, 6
SOLID_GROUND = (DIRT, GOLD)      # what workers can dig and creatures can walk on
TEMPLE, PORTAL, PORTAL_WAVE = 1, 4, 10
BORDER = 2                       # tiles of rock around the map
BASE_MARGIN = 13                 # closest a temple gets to the edge
GOLD_RADIUS = 18                 # what counts as "near" a keeper
STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class GenerationError(Exception):
    """The dice gave a map that cannot be played; another seed may do."""


# --------------------------------------------------------------------------
# Canvas
# --------------------------------------------------------------------------

def symmetry_operations(name, w, h):
    """The transforms that map the grid onto itself, identity first."""
    same = lambda x, y: (x, y)
    turn = lambda x, y: (w - 1 - x, h - 1 - y)
    flip_x = lambda x, y: (w - 1 - x, y)
    flip_y = lambda x, y: (x, h - 1 - y)
    return {
        'none': [same],
        'half-turn': [same, turn],
        'mirror-x': [same, flip_x],
        'mirror-y': [same, flip_y],
        'both-mirrors': [same, flip_x, flip_y, turn],
        'quarter-turn': [same, lambda x, y: (h - 1 - y, x), turn,
                         lambda x, y: (y, w - 1 - x)],
    }[name]


SYMMETRY_ORDER = {'none': 1, 'half-turn': 2, 'mirror-x': 2, 'mirror-y': 2,
                  'both-mirrors': 4, 'quarter-turn': 4}


class Canvas:
    """Tiles plus drawing tools. Every tool draws all symmetric copies."""

    def __init__(self, w, h, symmetry, rng):
        self.w, self.h, self.rng = w, h, rng
        self.ops = symmetry_operations(symmetry, w, h)
        self.cx, self.cy = (w - 1) / 2, (h - 1) / 2
        self.kind = [[DIRT] * w for _ in range(h)]
        self.dug = [[False] * w for _ in range(h)]

    def cells(self):
        return ((x, y) for y in range(self.h) for x in range(self.w))

    def inside(self, x, y, margin=0):
        return margin <= x < self.w - margin and margin <= y < self.h - margin

    def orbit(self, x, y):
        return [op(x, y) for op in self.ops]

    def put(self, x, y, kind, dug=False):
        if self.inside(x, y):
            self.kind[y][x] = kind
            self.dug[y][x] = dug

    def put_all(self, x, y, kind, dug=False):
        for px, py in self.orbit(x, y):
            self.put(px, py, kind, dug)

    def fill(self, kind, dug=False):
        for x, y in self.cells():
            self.put(x, y, kind, dug)

    def passable(self, x, y):
        return self.kind[y][x] in SOLID_GROUND

    # Noise ---------------------------------------------------------------

    def _value_noise(self, scale, stretch, angle):
        rng = self.rng
        lattice = {}
        ca, sa = math.cos(angle), math.sin(angle)
        ox, oy = rng.uniform(0, 99), rng.uniform(0, 99)
        field = []
        for y in range(self.h):
            row = []
            for x in range(self.w):
                u = (x * ca + y * sa) / (scale * stretch) + ox
                v = (y * ca - x * sa) / scale + oy
                iu, iv = math.floor(u), math.floor(v)
                fu, fv = u - iu, v - iv
                fu, fv = fu * fu * (3 - 2 * fu), fv * fv * (3 - 2 * fv)
                corner = []
                for key in ((iu, iv), (iu + 1, iv), (iu, iv + 1), (iu + 1, iv + 1)):
                    if key not in lattice:
                        lattice[key] = rng.random()
                    corner.append(lattice[key])
                top = corner[0] + (corner[1] - corner[0]) * fu
                low = corner[2] + (corner[3] - corner[2]) * fu
                row.append(top + (low - top) * fv)
            field.append(row)
        return field

    def noise(self, scale, octaves=3, stretch=1.0, angle=0.0):
        """Smooth symmetric noise as ranks: 'field < 0.3' covers 30% of the map."""
        total = [[0.0] * self.w for _ in range(self.h)]
        gain = 1.0
        for _ in range(octaves):
            layer = self._value_noise(scale, stretch, angle)
            for y in range(self.h):
                for x in range(self.w):
                    total[y][x] += gain * layer[y][x]
            gain *= 0.5
            scale = max(1.5, scale / 2)
        return self.ranked(total)

    def ranked(self, field):
        """Make a field symmetric, then replace values by their rank in 0..1."""
        value = {}
        for x, y in self.cells():
            value[x, y] = sum(field[py][px] for px, py in self.orbit(x, y))
        order = sorted(value, key=value.get)
        out = [[0.0] * self.w for _ in range(self.h)]
        for i, (x, y) in enumerate(order):
            out[y][x] = i / len(order)
        return out

    # Shapes --------------------------------------------------------------

    def blob(self, cx, cy, radius, kind, dug=False, rough=0.3, only=None):
        """A lumpy disc: its outline is a few random sine waves."""
        rng = self.rng
        waves = [(n, rng.uniform(0, 2 * math.pi), rng.uniform(0, rough) / n ** 0.5)
                 for n in (2, 3, 5)]
        reach = int(radius * (1 + rough * 2)) + 1
        for y in range(int(cy) - reach, int(cy) + reach + 1):
            for x in range(int(cx) - reach, int(cx) + reach + 1):
                a = math.atan2(y - cy, x - cx)
                edge = radius * (1 + sum(k * math.sin(n * a + p) for n, p, k in waves))
                if math.hypot(x - cx, y - cy) <= edge and self.inside(x, y):
                    if only is None or self.kind[y][x] in only:
                        self.put_all(x, y, kind, dug)

    def winding(self, a, b, curl):
        """Points from a to b, bent by repeated midpoint displacement."""
        points = [a, b]
        while max(math.dist(p, q) for p, q in zip(points, points[1:])) > 1.0:
            longer = [points[0]]
            for p, q in zip(points, points[1:]):
                gap = math.dist(p, q)
                off = self.rng.gauss(0, curl) * gap if gap > 3 else 0
                nx, ny = ((p[1] - q[1]) / gap, (q[0] - p[0]) / gap) if gap else (0, 0)
                longer += [((p[0] + q[0]) / 2 + nx * off, (p[1] + q[1]) / 2 + ny * off), q]
            points = longer
            if len(points) > 5000:
                break
        return points

    def stroke(self, points, width, kind, dug=False, wobble=0.0, only=None):
        phase = self.rng.uniform(0, 6.28)
        for i, (px, py) in enumerate(points):
            r = width / 2 * (1 + wobble * math.sin(i / 5 + phase))
            reach = int(r) + 1
            for y in range(round(py) - reach, round(py) + reach + 1):
                for x in range(round(px) - reach, round(px) + reach + 1):
                    if math.hypot(x - px, y - py) <= max(r, 0.71) and self.inside(x, y):
                        if only is None or self.kind[y][x] in only:
                            self.put_all(x, y, kind, dug)

    def box(self, x0, y0, x1, y1, kind, dug=False):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put_all(x, y, kind, dug)

    # Whole map -----------------------------------------------------------

    def symmetrise(self):
        """Copy one tile of every orbit over the others."""
        for x, y in self.cells():
            sx, sy = min(self.orbit(x, y))
            self.kind[y][x], self.dug[y][x] = self.kind[sy][sx], self.dug[sy][sx]

    def frame(self):
        for x, y in self.cells():
            if not self.inside(x, y, BORDER):
                self.put(x, y, ROCK)

    def despeckle(self):
        """Turn lone tiles into whatever surrounds them."""
        before = [[(self.kind[y][x], self.dug[y][x]) for x in range(self.w)]
                  for y in range(self.h)]
        for y in range(1, self.h - 1):
            for x in range(1, self.w - 1):
                around = [before[y + dy][x + dx] for dx, dy in STEPS]
                if before[y][x] not in around:
                    best = max(sorted(set(around)), key=around.count)
                    if around.count(best) >= 3:
                        self.put(x, y, *best)

    def flood(self, start):
        seen = {start}
        todo = deque([start])
        while todo:
            x, y = todo.popleft()
            for dx, dy in STEPS:
                p = (x + dx, y + dy)
                if p not in seen and self.inside(*p) and self.passable(*p):
                    seen.add(p)
                    todo.append(p)
        return seen


# --------------------------------------------------------------------------
# Layouts: how the space of a map is organised
# --------------------------------------------------------------------------

LAYOUTS = {}


def layout(creatures, names, tidy=True):
    """Register a layout with the wild creatures and names that suit it."""
    def register(function):
        LAYOUTS[function.__name__] = function
        function.creatures, function.names, function.tidy = creatures, names, tidy
        return function
    return register


@layout(('Spider', 'CaveHornet', 'Roach', 'Troll'), ('Caverns', 'Hollows', 'Grottoes'))
def caverns(c, bases):
    """One sprawling network of natural caves; hardly any digging needed."""
    rng = c.rng
    fill = rng.uniform(0.45, 0.49)
    noise = c.noise(rng.uniform(9, 16), 2)
    wall = [[rng.random() < fill + (noise[y][x] - 0.5) * 0.22 for x in range(c.w)]
            for y in range(c.h)]
    for _ in range(5):
        wall = [[sum(wall[ny][nx] if c.inside(nx, ny) else 1
                     for ny in range(y - 1, y + 2) for nx in range(x - 1, x + 2)) >= 5
                 for x in range(c.w)] for y in range(c.h)]
    hard, wet = c.noise(12), c.noise(10)
    liquid = rng.choice((WATER, LAVA))
    for x, y in c.cells():
        if not wall[y][x]:
            c.put(x, y, *((liquid, False) if wet[y][x] < 0.1 else (DIRT, True)))
        else:
            c.put(x, y, ROCK if hard[y][x] < 0.55 else DIRT)


@layout(('TentacleGreen', 'TentacleAlbine', 'LizardMan', 'Slime'),
        ('Archipelago', 'Isles', 'Drowned Lands'))
def archipelago(c, bases):
    """Islands in a sea. Narrow fords are the only ways across."""
    rng = c.rng
    sea = LAVA if rng.random() < 0.2 else WATER
    land = c.noise(rng.uniform(13, 24), 3)
    level = rng.uniform(0.5, 0.62)
    core = c.noise(6, 2)
    for x, y in c.cells():
        near = min(math.dist((x, y), b) for b in bases)
        height = land[y][x] + max(0.0, 0.5 - near / 26)
        if height < level:
            c.put(x, y, sea)
        elif height < level + 0.05:
            c.put(x, y, DIRT, True)
        else:
            c.put(x, y, ROCK if core[y][x] < 0.16 else DIRT)


@layout(('Skeleton', 'Rat', 'Lich', 'Spider'), ('Labyrinth', 'Maze', 'Lost Halls'),
        tidy=False)
def labyrinth(c, bases):
    """A rock-walled maze, with a few loops and chambers at dead ends."""
    rng = c.rng
    pitch = rng.choice((6, 7, 8, 9))
    lane = rng.randint(3, pitch - 3)
    nx, ny = (c.w - 6) // pitch, (c.h - 6) // pitch
    ox, oy = c.cx - (nx - 1) * pitch / 2, c.cy - (ny - 1) * pitch / 2
    spot = lambda n: (ox + n[0] * pitch, oy + n[1] * pitch)
    c.fill(ROCK)
    links = []
    seen = {(rng.randrange(nx), rng.randrange(ny))}
    trail = list(seen)
    straight = rng.uniform(0, 0.8)
    last = None
    while trail:
        x, y = trail[-1]
        free = [(dx, dy) for dx, dy in STEPS if 0 <= x + dx < nx and 0 <= y + dy < ny
                and (x + dx, y + dy) not in seen]
        if not free:
            trail.pop()
            last = None
            continue
        step = last if last in free and rng.random() < straight else rng.choice(free)
        last = step
        to = (x + step[0], y + step[1])
        seen.add(to)
        trail.append(to)
        links.append(((x, y), to))
    for _ in range(nx * ny // 9):
        x, y = rng.randrange(nx - 1), rng.randrange(ny - 1)
        links.append(((x, y), rng.choice(((x + 1, y), (x, y + 1)))))
    def cell(n, half, kind, dug):
        x, y = spot(n)
        c.box(math.ceil(x - half), math.ceil(y - half),
              math.floor(x + half), math.floor(y + half), kind, dug)
    half = lane / 2
    dug_share = rng.uniform(0.35, 0.85)
    for a, b in links:
        dug = rng.random() < dug_share
        (ax, ay), (bx, by) = spot(a), spot(b)
        c.box(math.ceil(min(ax, bx) - half), math.ceil(min(ay, by) - half),
              math.floor(max(ax, bx) + half), math.floor(max(ay, by) + half), DIRT, dug)
    for n in sorted(seen):
        ends = sum(n in link for link in links)
        roll = rng.random()
        if ends == 1 and roll < 0.75:
            cell(n, half + 0.5, *rng.choice(((GOLD, False), (DIRT, True), (GOLD, False))))
        elif ends > 2 and roll < 0.12:
            cell(n, 0.5, rng.choice((WATER, LAVA, ROCK)), False)


@layout(('LizardMan', 'Slime', 'TentacleGreen', 'Gnome'),
        ('Valley', 'Crossing', 'Confluence'))
def river(c, bases):
    """One great river with side streams, muddy banks and a handful of fords."""
    rng = c.rng
    hills = c.noise(rng.uniform(16, 26), 4)
    for x, y in c.cells():
        c.put(x, y, ROCK if hills[y][x] > 0.8 else DIRT)
    def rim():
        a = rng.uniform(0, 2 * math.pi)
        r = max(c.w, c.h)
        return (min(max(c.cx + r * math.cos(a), 0), c.w - 1),
                min(max(c.cy + r * math.sin(a), 0), c.h - 1))
    heart = (c.cx, c.cy)
    if len(c.ops) == 1:
        heart = (c.cx + rng.uniform(-.2, .2) * c.w, c.cy + rng.uniform(-.2, .2) * c.h)
    start = rim()
    course = c.winding(start, heart, 0.2)
    if len(c.ops) == 1:
        far = max((rim() for _ in range(8)), key=lambda p: math.dist(p, start))
        course += c.winding(heart, far, 0.2)
    streams = [c.winding(rim(), rng.choice(course), 0.2) for _ in range(rng.randint(1, 3))]
    wide = rng.uniform(4, 8)
    banks = rng.uniform(4, 9)
    for s in streams:
        c.stroke(s, 5.5, DIRT, True, 0.3)
    c.stroke(course, wide + banks, DIRT, True, 0.35)
    for s in streams:
        c.stroke(s, 2.8, WATER, False, 0.3)
    c.stroke(course, wide, WATER, False, 0.3)
    for _ in range(max(2, 4 // len(c.ops))):
        x, y = rng.choice(course)
        c.blob(x, y, wide * 0.75, DIRT, True, 0.2, only=(WATER,))


@layout(('LavaSpawn', 'PitDemon', 'Dragon', 'Wyvern'),
        ('Caldera', 'Ashfall', 'Mountain of Fire'))
def volcano(c, bases):
    """A cone with a burning crater; lava runs from it to the edges."""
    rng = c.rng
    mx, my = c.cx, c.cy
    if len(c.ops) == 1:
        mx, my = max(((rng.uniform(.25, .75) * c.w, rng.uniform(.25, .75) * c.h)
                      for _ in range(12)), key=lambda p: min(math.dist(p, b) for b in bases))
    size = min(c.w, c.h) / 2
    rough, ash = c.noise(9, 3), c.noise(11, 3)
    crater, cone = rng.uniform(0.1, 0.2), rng.uniform(0.36, 0.5)
    for x, y in c.cells():
        r = math.hypot(x - mx, y - my) / size + (rough[y][x] - 0.5) * 0.22
        if r < crater:
            c.put(x, y, LAVA)
        elif r < crater + 0.09:
            c.put(x, y, DIRT, True)
        elif r < cone:
            c.put(x, y, GOLD if ash[y][x] > 0.9 else ROCK)
        else:
            c.put(x, y, DIRT, ash[y][x] < 0.24)
    count = rng.randint(2, 5) if len(c.ops) == 1 else rng.randint(1, 2)
    turn = rng.uniform(0, 6.28)
    for i in range(count):
        a = turn + i * 2 * math.pi / count / len(c.ops) + rng.uniform(-.3, .3)
        end = (mx + math.cos(a) * size * 2.2, my + math.sin(a) * size * 2.2)
        c.stroke(c.winding((mx, my), end, 0.16), rng.uniform(2, 4), LAVA, False, 0.4)


@layout(('Orc', 'Goblin', 'Troll', 'Wyvern'), ('Canyons', 'Gorges', 'Rift'))
def canyons(c, bases):
    """Solid rock cut by a web of narrow gorges. Whoever holds a gorge holds the way."""
    rng = c.rng
    c.fill(ROCK)
    joints = list(bases)
    for _ in range(400):
        p = (rng.uniform(8, c.w - 9), rng.uniform(8, c.h - 9))
        if min(math.dist(p, q) for q in joints) > rng.uniform(15, 24):
            joints.append(p)
    edges = []
    linked = [joints[0]]
    rest = joints[1:]
    while rest:
        a, b = min(((a, b) for a in linked for b in rest), key=lambda e: math.dist(*e))
        edges.append((a, b))
        linked.append(b)
        rest.remove(b)
    near = sorted(((a, b) for i, a in enumerate(joints) for b in joints[:i]
                   if (a, b) not in edges and (b, a) not in edges),
                  key=lambda e: math.dist(*e))
    edges += near[:len(joints) // 3]
    paths = [c.winding(a, b, rng.uniform(0.1, 0.25)) for a, b in edges]
    for p in paths:
        c.stroke(p, rng.uniform(7, 12), DIRT, False, 0.4)
    for p in paths:
        c.stroke(p, rng.uniform(2, 5), DIRT, True, 0.4)
    for p in joints[len(bases):]:
        roll = rng.random()
        if roll < 0.35:
            c.blob(*p, rng.uniform(3, 6), DIRT, True)
        elif roll < 0.6:
            c.blob(*p, rng.uniform(2, 4), rng.choice((WATER, LAVA)))


@layout(('Skeleton', 'Cultist', 'Rat', 'Knight'),
        ('Ruins', 'Fallen City', 'Old Town'), tidy=False)
def city(c, bases):
    """The streets, houses and squares of a buried town."""
    rng = c.rng
    decay = c.noise(rng.uniform(10, 18), 3)
    c.fill(DIRT)
    street = rng.randint(2, 3)
    lots = []

    def split(x0, y0, x1, y1):
        w, h = x1 - x0 + 1, y1 - y0 + 1
        if max(w, h) < 2 * 8 + street or (max(w, h) < 26 and rng.random() < 0.25):
            lots.append((x0, y0, x1, y1))
            return
        if w > h or (w == h and rng.random() < 0.5):
            cut = rng.randint(x0 + 8, x1 - 8 - street + 1)
            c.box(cut, y0, cut + street - 1, y1, DIRT, True)
            split(x0, y0, cut - 1, y1)
            split(cut + street, y0, x1, y1)
        else:
            cut = rng.randint(y0 + 8, y1 - 8 - street + 1)
            c.box(x0, cut, x1, cut + street - 1, DIRT, True)
            split(x0, y0, x1, cut - 1)
            split(x0, cut + street, x1, y1)

    split(4, 4, c.w - 5, c.h - 5)
    for x0, y0, x1, y1 in lots:
        roll = rng.random()
        if roll < 0.55:
            c.box(x0, y0, x1, y1, ROCK)
            c.box(x0 + 1, y0 + 1, x1 - 1, y1 - 1, DIRT, rng.random() < 0.8)
            if x1 - x0 > 10:
                wall = rng.randint(x0 + 4, x1 - 4)
                c.box(wall, y0, wall, y1, ROCK)
                door = rng.randint(y0 + 2, y1 - 2)
                c.box(wall, door, wall, door, DIRT, True)
            mx, my = rng.randint(x0 + 2, x1 - 2), rng.randint(y0 + 2, y1 - 2)
            for dx, dy in rng.choice((((x0, my),), ((mx, y0), (x1, my)), ((mx, y1),))):
                c.put_all(dx, dy, DIRT, True)
        elif roll < 0.68:
            c.box(x0, y0, x1, y1, DIRT, True)
            c.box(x0 + 3, y0 + 3, x1 - 3, y1 - 3, rng.choice((WATER, WATER, LAVA, GOLD)))
        elif roll < 0.78:
            c.box(x0, y0, x1, y1, ROCK)
    wild = rng.uniform(0.15, 0.35)
    for x, y in c.cells():
        if decay[y][x] < wild:
            c.put(x, y, ROCK if decay[y][x] < wild * 0.35 else DIRT)


@layout(('Dragon', 'Cultist', 'DarkElf', 'NatureMonster'),
        ('Shattered Realm', 'Broken Lands', 'Patchwork'))
def shattered(c, bases):
    """Plates of very different country, pulled apart by chasms."""
    rng = c.rng
    seeds = []
    for x, y in bases:
        seeds.append((x, y, 'dirt'))
    fills = ['dirt', 'rock', 'cave', 'lake', 'gold', 'pillars', 'dirt', 'open']
    spacing = rng.uniform(15, 26)
    for _ in range(300):
        p = (rng.uniform(0, c.w), rng.uniform(0, c.h))
        if min(math.dist(p, s[:2]) for s in seeds) > spacing:
            fill = rng.choice(fills)
            seeds += [(*q, fill) for q in dict.fromkeys(c.orbit(*p))]
    bend_x, bend_y, grain = c.noise(10, 2), c.noise(10, 2), c.noise(5, 2)
    chasm = rng.choice((LAVA, WATER, ROCK))
    width = rng.uniform(1.5, 3.5)
    for x, y in c.cells():
        px, py = x + (bend_x[y][x] - .5) * 9, y + (bend_y[y][x] - .5) * 9
        order = sorted((math.dist((px, py), s[:2]), s[2]) for s in seeds)
        g = grain[y][x]
        if order[1][0] - order[0][0] < width:
            c.put(x, y, chasm)
            continue
        c.put(x, y, *{
            'dirt': (DIRT, False),
            'rock': (ROCK if g < 0.7 else DIRT, False),
            'cave': (DIRT, g < 0.55),
            'lake': (WATER, False) if g < 0.6 else (DIRT, True),
            'gold': (GOLD if g < 0.3 else DIRT, False),
            'pillars': (ROCK, False) if x % 4 < 2 and y % 4 < 2 else (DIRT, True),
            'open': (DIRT, True),
        }[order[0][1]])


@layout(('PitDemon', 'Cultist', 'Lich', 'DarkElf'), ('Spiral', 'Maelstrom', 'Coil'))
def spiral(c, bases):
    """Long arms winding in towards a treasure at the centre."""
    rng = c.rng
    arms = rng.choice((1, 2, 3)) if len(c.ops) == 1 else len(c.ops)
    pitch = rng.uniform(15, 22)
    hand = rng.choice((-1, 1))
    wall = rng.choice((ROCK, ROCK, WATER, LAVA))
    rough = c.noise(8, 2)
    lane_dug = rng.random() < 0.6
    for x, y in c.cells():
        dx, dy = x - c.cx, y - c.cy
        r = math.hypot(dx, dy) + (rough[y][x] - 0.5) * 5
        turn = hand * math.atan2(dy, dx) / (2 * math.pi)
        phase = (r / pitch + turn * arms) % 1.0
        if r < 5:
            c.put(x, y, GOLD)
        elif r < 9:
            c.put(x, y, DIRT, True)
        elif phase < 0.24:
            c.put(x, y, wall)
        elif 0.45 < phase < 0.75 and lane_dug:
            c.put(x, y, DIRT, True)
        else:
            c.put(x, y, DIRT)


@layout(('Orc', 'Troll', 'Defender', 'Dragon'), ('Arena', 'Colosseum', 'Rings'))
def rings(c, bases):
    """Broken concentric rings around an open fighting ground."""
    rng = c.rng
    rough = c.noise(14, 2)
    aspect = c.w / c.h
    order = [rng.choice((ROCK, WATER, LAVA)), None, rng.choice((ROCK, WATER, GOLD)),
             'dug', ROCK, None, rng.choice((WATER, ROCK, LAVA)), None]
    widths = [rng.uniform(2, 4) if o in (ROCK, WATER, LAVA, GOLD) else rng.uniform(5, 10)
              for o in order]
    ground = min(c.w, c.h) * rng.uniform(0.11, 0.18)
    gates = [(rng.uniform(0, 6.28), rng.uniform(0.15, 0.3)) for _ in range(len(order) * 2)]
    for x, y in c.cells():
        dx, dy = (x - c.cx) / max(1, aspect), (y - c.cy) * min(1, aspect)
        r = math.hypot(dx, dy) + (rough[y][x] - .5) * 5
        c.put(x, y, DIRT, r < ground)
        edge = ground
        for i, (what, width) in enumerate(zip(order, widths)):
            if edge <= r < edge + width:
                a = math.atan2(dy, dx) % (2 * math.pi)
                gate = any(abs((a - g + math.pi) % (2 * math.pi) - math.pi) < s
                           for g, s in gates[i * 2:i * 2 + 2])
                if what == 'dug' or (what is not None and gate):
                    c.put(x, y, DIRT, True)
                elif what is not None:
                    c.put(x, y, what)
            edge += width


@layout(('Orc', 'Wyvern', 'NatureMonster', 'Scarab'), ('Plains', 'Barrens', 'Expanse'))
def plains(c, bases):
    """Wide open ground with standing stones. Nothing to hide behind."""
    rng = c.rng
    broad = c.noise(rng.uniform(20, 32), 3)
    share = rng.uniform(0.5, 0.68)
    for x, y in c.cells():
        c.put(x, y, DIRT, broad[y][x] < share)
        if broad[y][x] > 0.93:
            c.put(x, y, ROCK)
    for _ in range(c.w * c.h // 260 // len(c.ops)):
        x, y = rng.randrange(c.w), rng.randrange(c.h)
        if c.dug[y][x]:
            c.blob(x, y, rng.choice((0.8, 1.3, 1.3, 2.2)), ROCK)
    for _ in range(rng.randint(1, 3)):
        a, b = [(rng.uniform(0, c.w), rng.uniform(0, c.h)) for _ in range(2)]
        line = c.winding(a, b, 0.08)
        gap = rng.randint(12, 22)
        for i in range(0, len(line), gap):
            c.stroke(line[i:i + gap - 5], 1.6, ROCK)


@layout(('Dwarf1', 'Dwarf2', 'Gnome', 'Scarab'), ('Strata', 'Faults', 'Layers'))
def strata(c, bases):
    """Tilted beds of rock, earth, gold and water, folded like marble."""
    rng = c.rng
    angle = rng.uniform(0, math.pi)
    fold = c.noise(rng.uniform(18, 30), 2)
    grain = c.noise(6, 2)
    beds = [ROCK, DIRT, 'dug', DIRT, GOLD, DIRT, rng.choice((WATER, LAVA)), DIRT, ROCK,
            'dug', DIRT]
    rng.shuffle(beds)
    thick = [rng.uniform(1.5, 3.5) if b in (ROCK, GOLD, WATER, LAVA) else rng.uniform(4, 8)
             for b in beds]
    period = sum(thick)
    amount = rng.uniform(18, 45)
    for x, y in c.cells():
        u = (x - c.cx) * math.cos(angle) + (y - c.cy) * math.sin(angle)
        u = (abs(u) if len(c.ops) > 1 else u) + fold[y][x] * amount
        u %= period
        i = 0
        while i < len(beds) - 1 and u >= thick[i]:
            u -= thick[i]
            i += 1
        bed = beds[i]
        if bed == 'dug':
            c.put(x, y, DIRT, grain[y][x] < 0.75)
        else:
            c.put(x, y, DIRT if bed != DIRT and grain[y][x] > 0.82 else bed)


# --------------------------------------------------------------------------
# What every map gets, whatever its layout
# --------------------------------------------------------------------------

def place_bases(c, players):
    """Pick start positions far apart, but not always in the corners."""
    rng = c.rng
    order = len(c.ops)
    best, best_gap = None, 0
    want = 0.72 * math.sqrt((c.w - 2 * BASE_MARGIN) * (c.h - 2 * BASE_MARGIN) / players)
    want = max(26, want * rng.uniform(0.8, 1.1))
    for _ in range(1500):
        spots = []
        for _ in range(players // order):
            x = rng.randint(BASE_MARGIN, c.w - 1 - BASE_MARGIN)
            y = rng.randint(BASE_MARGIN, c.h - 1 - BASE_MARGIN)
            spots += c.orbit(x, y)
        gap = min(math.dist(a, b) for i, a in enumerate(spots) for b in spots[:i])
        if gap > best_gap:
            best, best_gap = spots, gap
        if gap >= want:
            break
    if best_gap < 24:
        raise GenerationError('the map is too small for %d players' % players)
    return best


def square(x, y, half):
    return [(px, py) for px in range(x - half, x + half + 1)
            for py in range(y - half, y + half + 1)]


def carve_start(c, x, y, style):
    """The open tiles a keeper starts with, for one keeper: a set around the temple."""
    rng = c.rng
    room = set(square(x, y, 3))
    if style == 'snug':
        corners = [(x + dx * 3, y + dy * 3) for dx in (-1, 1) for dy in (-1, 1)]
        room -= set(rng.sample(corners, rng.randint(0, 4)))
    elif style == 'chamber':
        dx, dy = rng.choice(STEPS)
        wide, deep = rng.randint(1, 3), rng.randint(2, 4)
        slide = rng.randint(-2, 2)
        for far in range(3, 6 + deep):
            for side in range(-wide, wide + 1):
                if far > 5 or side == 0:
                    side += slide
                    room.add((x + dx * far + dy * side, y + dy * far + dx * side))
    elif style == 'tunnels':
        for dx, dy in rng.sample(STEPS, rng.randint(1, 3)):
            px, py = x + dx * 3, y + dy * 3
            for _ in range(rng.randint(3, 6)):
                turn = rng.choice(((dx, dy), (dx, dy), (dy, dx), (-dy, -dx)))
                px, py = px + turn[0], py + turn[1]
                room.add((px, py))
    elif style in ('cave', 'clearing'):
        size = rng.uniform(4, 5) if style == 'cave' else rng.uniform(6.5, 8)
        waves = [(n, rng.uniform(0, 6.28), rng.uniform(0.05, 0.25) / n ** 0.5) for n in (2, 3, 5)]
        for px, py in square(x, y, 11):
            a = math.atan2(py - y, px - x)
            if math.dist((px, py), (x, y)) <= size * (
                    1 + sum(k * math.sin(n * a + p) for n, p, k in waves)):
                room.add((px, py))
    elif style == 'keep':
        room |= set(square(x, y, 5))
    return room


def build_bases(c, bases, style, linked):
    """Give every keeper a start and a portal. Returns portal centres and open tiles.

    Starts are closed: nothing gets in or out before somebody digs.
    """
    rng = c.rng
    portals, starts = [], []
    for x, y in bases[::len(c.ops)]:
        c.blob(x, y, 9, DIRT, False, 0.15, only=(ROCK, WATER, LAVA, GEM))
        room = carve_start(c, x, y, style)
        options = [(x + dx, y + dy) for dx in range(-13, 14) for dy in range(-13, 14)
                   if (7 if linked else 10) <= math.hypot(dx, dy) <= (10 if linked else 13)
                   and max(abs(dx), abs(dy)) >= 6
                   and c.inside(x + dx, y + dy, BORDER + 3)
                   and (linked or not room & set(square(x + dx, y + dy, 4)))]
        if not options:
            raise GenerationError('no room for a portal')
        px, py = rng.choice(options)
        if linked:
            # Part of the start: the keeper owns it and has a way to it
            room |= set(square(px, py, 1))
            for wx, wy in c.winding((x, y), (px, py), 0.1):
                room |= {(round(wx), round(wy)), (round(wx) + 1, round(wy))}
        else:
            # Lies buried nearby, for whoever digs it out first
            c.box(px - 2, py - 2, px + 2, py + 2, DIRT)
            c.box(px - 1, py - 1, px + 1, py + 1, DIRT, True)
        room = {p for p in room if c.inside(*p, BORDER)}
        for op in c.ops:
            starts.append({op(*p) for p in room})
        portals += c.orbit(px, py)
    seal_starts(c, starts, style)
    return portals, starts


def seal_starts(c, starts, style=None):
    """Open up the starts (or portals) and close everything around them with earth."""
    for room in starts:
        for x, y in room:
            c.put(x, y, DIRT, True)
    for room in starts:
        near = {(x + dx, y + dy) for x, y in room for dx in range(-1, 2) for dy in range(-1, 2)}
        far = {(x + dx, y + dy) for x, y in near for dx in range(-1, 2) for dy in range(-1, 2)}
        for x, y in far - room:
            if not c.inside(x, y, BORDER):
                continue
            if c.dug[y][x] or c.kind[y][x] in (WATER, LAVA, GEM):
                c.put(x, y, DIRT)
        if style == 'keep':
            # Masonry, broken often enough to always find a way to dig
            for x, y in near - room:
                if c.inside(x, y, BORDER) and (x + y) % 5 > 1 and c.kind[y][x] == DIRT:
                    c.put(x, y, ROCK)


def walk_from(c, start):
    """What can be reached without digging. Some creatures swim, so liquids count."""
    seen, todo = {start}, deque([start])
    while todo:
        x, y = todo.popleft()
        for p in square(x, y, 1):
            if p not in seen and c.inside(*p) and (
                    c.dug[p[1]][p[0]] or c.kind[p[1]][p[0]] in (WATER, LAVA)):
                seen.add(p)
                todo.append(p)
    return seen


def connect(c, start, targets):
    """Cut a way to every target the terrain has closed off."""
    toll = {DIRT: 1, GOLD: 1, ROCK: 5, WATER: 6, LAVA: 8, GEM: 60}
    jitter = c.noise(5, 1)
    reached = c.flood(start)
    for target in targets:
        if target in reached:
            continue
        cost, back, queue = {}, {}, []
        for p in reached:
            cost[p] = 0
            queue.append((0, p))
        heapq.heapify(queue)
        while queue:
            d, p = heapq.heappop(queue)
            if p == target:
                break
            if d > cost[p]:
                continue
            for dx, dy in STEPS:
                q = (p[0] + dx, p[1] + dy)
                if not c.inside(*q, BORDER):
                    continue
                e = d + toll[c.kind[q[1]][q[0]]] * (0.5 + jitter[q[1]][q[0]])
                if e < cost.get(q, 1e9):
                    cost[q], back[q] = e, p
                    heapq.heappush(queue, (e, q))
        p = target
        while p in back:
            for q in (p, (p[0] + 1, p[1]), (p[0], p[1] + 1)):
                if c.inside(*q, BORDER) and not c.passable(*q):
                    c.put_all(*q, DIRT, True)
            p = back[p]
        reached = c.flood(start)


def scatter_gold(c, style, share):
    """Lay gold in solid ground. How it lies matters as much as how much there is."""
    rng = c.rng
    host = lambda x, y: c.kind[y][x] in (DIRT, ROCK) and not c.dug[y][x]
    if style == 'seams':
        line, broken = c.noise(rng.uniform(12, 20), 2), c.noise(7, 2)
        for x, y in c.cells():
            if abs(line[y][x] - 0.5) < share * 0.9 and broken[y][x] < 0.6 and host(x, y):
                c.put(x, y, GOLD)
    elif style == 'nuggets':
        for _ in range(int(c.w * c.h * share / 5 / len(c.ops))):
            x, y = rng.randrange(c.w), rng.randrange(c.h)
            if host(x, y):
                c.blob(x, y, rng.uniform(1, 2.2), GOLD, rough=0.6, only=(DIRT, ROCK))
    elif style == 'crust':
        patch = c.noise(9, 2)
        crust = [(x, y) for x, y in c.cells() if c.inside(x, y, 1) and host(x, y)
                 and patch[y][x] < share * 9 and c.kind[y][x] == DIRT
                 and any(c.kind[y + dy][x + dx] in (ROCK, WATER, LAVA) for dx, dy in STEPS)]
        for x, y in crust:
            c.put(x, y, GOLD)
    elif style == 'motherlode':
        for _ in range(max(1, rng.randint(2, 5) // len(c.ops))):
            c.blob(rng.uniform(12, c.w - 12), rng.uniform(12, c.h - 12),
                   math.sqrt(c.w * c.h * share / 14), GOLD, False, 0.4, only=(DIRT, ROCK))


def gold_near(c, base):
    x0, y0 = base
    return [(x, y) for y in range(max(0, y0 - GOLD_RADIUS), min(c.h, y0 + GOLD_RADIUS + 1))
            for x in range(max(0, x0 - GOLD_RADIUS), min(c.w, x0 + GOLD_RADIUS + 1))
            if c.kind[y][x] == GOLD and math.dist((x, y), base) <= GOLD_RADIUS]


def balance_gold(c, bases):
    """Give every keeper about the same gold within reach."""
    rng = c.rng
    counts = sorted(len(gold_near(c, b)) for b in bases)
    goal = min(max(counts[len(counts) // 2], 90), 190)
    for _ in range(6):
        for base in bases[::len(c.ops)]:
            near = gold_near(c, base)
            for x, y in rng.sample(near, max(0, min(len(near), len(near) - int(goal * 1.15)))):
                c.put_all(x, y, DIRT)
        for base in bases[::len(c.ops)]:
            for _ in range(300):
                if len(gold_near(c, base)) >= goal * 0.95:
                    break
                a, r = rng.uniform(0, 6.28), rng.uniform(7, GOLD_RADIUS - 2)
                x, y = round(base[0] + r * math.cos(a)), round(base[1] + r * math.sin(a))
                vein(c, x, y, rng.randint(4, 14))


def vein(c, x, y, length):
    """A crooked vein of gold, starting from ground that can be dug."""
    rng = c.rng
    if not c.inside(x, y, BORDER) or c.dug[y][x] or c.kind[y][x] != DIRT:
        return
    heading = rng.choice(STEPS)
    for _ in range(length):
        c.put_all(x, y, GOLD)
        if rng.random() < 0.4:
            heading = rng.choice(STEPS)
        x, y = x + heading[0], y + heading[1]
        if not c.inside(x, y, BORDER) or c.dug[y][x] or c.kind[y][x] not in (DIRT, ROCK, GOLD):
            return


def drop_sealed_gold(c, start):
    """Gold walled in by rock can never be mined, so it is only a tease."""
    reached = c.flood(start)
    for x, y in c.cells():
        if c.kind[y][x] == GOLD and (x, y) not in reached:
            c.put(x, y, ROCK)


def find_sites(c, taken, count, clearance, half):
    """Spots as far as possible from everything taken, as whole orbits."""
    rng = c.rng
    sites = []
    taken = list(taken)
    margin = BORDER + half + 2
    while len(sites) < count:
        best, best_gap = None, clearance
        for _ in range(150):
            p = (rng.randint(margin, c.w - 1 - margin), rng.randint(margin, c.h - 1 - margin))
            orbit = c.orbit(*p)
            gap = min(math.dist(p, t) for t in taken)
            own = [math.dist(p, q) for q in orbit[1:]]
            if own:
                gap = min(gap, min(own) * 1.3)
            gap *= rng.uniform(0.6, 1)
            if gap > best_gap:
                best, best_gap = orbit, gap
        if best is None:
            break
        sites += best
        taken += best
    return sites


# --------------------------------------------------------------------------
# Levels
# --------------------------------------------------------------------------

WAVES = (
    (600, 1800, (('DwarfWorker', 4), ('Adventurer', 5), ('Monk', 3))),
    (1500, 3500, (('DwarfWorker', 6), ('Knight', 5), ('Wizard', 4), ('Dwarf2', 4))),
    (3000, -1, (('DwarfWorker', 8), ('Knight', 7), ('Wizard', 7), ('Elf', 6))),
    (4500, -1, (('DwarfWorker', 10), ('Knight', 9), ('NatureMonster', 8), ('Defender', 8))),
)
MESHES = {'Skeleton': 'skeleton.mesh', 'Lich': 'lich.mesh', 'LizardMan': 'Lizardman.mesh'}
GOLD_STYLES = ('seams', 'nuggets', 'crust', 'motherlode')
BASE_STYLES = ('snug', 'chamber', 'tunnels', 'cave', 'keep', 'clearing')
ADJECTIVES = ('Silent', 'Forgotten', 'Crimson', 'Howling', 'Pale', 'Hungry', 'Sunless',
              'Bitter', 'Gilded', 'Whispering', 'Cursed', 'Restless', 'Iron', 'Hollow',
              'Weeping', 'Nameless')


class Level:
    """One finished map with everything that stands on it."""

    def __init__(self, options, seed):
        self.seed, self.mode = seed, options.mode
        rng = self.rng = random.Random(seed)
        self.layouts = pick_layouts(options.layout, rng)
        self.players = options.players or rng.choice((2, 2, 3, 4, 4))
        self.w, self.h = options.size or pick_size(self.players, rng)
        self.symmetry = options.symmetry or pick_symmetry(self, rng)
        order = SYMMETRY_ORDER[self.symmetry]
        if self.players % order:
            raise ValueError('%s symmetry needs a multiple of %d players' % (self.symmetry, order))
        if self.symmetry == 'quarter-turn' and self.w != self.h:
            raise ValueError('quarter-turn symmetry needs a square map')
        self.gold_style = options.gold or rng.choice(GOLD_STYLES)
        self.base_style = options.base or rng.choice(BASE_STYLES)
        c = self.canvas = Canvas(self.w, self.h, self.symmetry, rng)
        self.temples = place_bases(c, self.players)
        self.draw_terrain()
        scatter_gold(c, self.gold_style, rng.uniform(0.03, 0.07))
        c.symmetrise()
        self.portals_linked = rng.random() < 0.5
        self.portals, self.starts = build_bases(c, self.temples, self.base_style,
                                                self.portals_linked)

        fixed = self.temples + self.portals
        self.hero_gates = find_sites(c, fixed, self.site_count(options.hero_portals, (0, 0, 1)),
                                     19, 1)
        self.wild_portals = find_sites(c, fixed + self.hero_gates,
                                       self.site_count(options.wild_portals, (0, 1)), 17, 1)
        self.vaults = find_sites(c, fixed + self.hero_gates + self.wild_portals,
                                 self.site_count(options.camps, (1, 2, 3)), 13, 2)
        for x, y in self.hero_gates + self.wild_portals:
            c.blob(x, y, 3.6, DIRT, True, 0.2)
            c.box(x - 1, y - 1, x + 1, y + 1, DIRT, True)
        for x, y in self.vaults[::len(c.ops)]:
            c.blob(x, y, rng.uniform(3, 4.5), DIRT, True, 0.3)
            c.box(x - 2, y - 2, x + 2, y + 2, DIRT, True)
            c.box(x, y, x, y, rng.choice((GEM, GOLD, GEM)))
        c.frame()
        rooms = fixed + self.hero_gates + self.wild_portals
        lairs = [(x + 1, y) for x, y in self.vaults]
        connect(c, self.temples[0], rooms + lairs)
        drop_sealed_gold(c, self.temples[0])
        balance_gold(c, self.temples)
        connect(c, self.temples[0], rooms + lairs)
        seal_starts(c, self.starts, self.base_style)
        if not self.portals_linked:
            seal_starts(c, [set(square(*p, 1)) for p in self.portals])
        connect(c, self.temples[0], rooms + lairs)
        self.creatures = self.place_guards()
        self.name = options.name or self.make_name()
        self.check()

    def site_count(self, wanted, choices):
        """Hero gates and the like come in whole orbits so that a map stays fair."""
        if wanted is not None:
            return wanted
        return self.rng.choice(choices) * max(2, len(self.canvas.ops))

    def draw_terrain(self):
        c = self.canvas
        LAYOUTS[self.layouts[0]](c, self.temples)
        if len(self.layouts) == 2:
            other = Canvas(self.w, self.h, self.symmetry, self.rng)
            LAYOUTS[self.layouts[1]](other, self.temples)
            split = c.noise(max(self.w, self.h) / 2, 3)
            for x, y in c.cells():
                if split[y][x] < 0.5:
                    c.put(x, y, other.kind[y][x], other.dug[y][x])
        if all(LAYOUTS[name].tidy for name in self.layouts):
            c.despeckle()
        c.symmetrise()

    def place_guards(self):
        c, rng = self.canvas, self.rng
        guards = []
        for i in range(0, len(self.vaults), len(c.ops)):
            x, y = self.vaults[i]
            race = rng.choice(LAYOUTS[rng.choice(self.layouts)].creatures)
            level = rng.randint(3, 10)
            spots = [p for p in square(x, y, 2) if p != (x, y)]
            for px, py in rng.sample(spots, rng.randint(2, 4)):
                strength = max(1, level + rng.randint(-1, 2))
                guards += [(race, strength, q) for q in c.orbit(px, py)]
        return guards

    def make_name(self):
        rng = self.rng
        noun = rng.choice(LAYOUTS[self.layouts[0]].names)
        return 'The %s %s' % (rng.choice(ADJECTIVES), noun)

    def check(self):
        """Refuse anything a player could not play."""
        c = self.canvas
        reached = c.flood(self.temples[0])
        room_tiles = [p for t in self.temples for p in square(*t, 2)]
        for spot in self.portals + self.hero_gates + self.wild_portals:
            room_tiles += square(*spot, 1)
        if len(set(room_tiles)) != len(room_tiles):
            raise GenerationError('two rooms overlap')
        for x, y in room_tiles + [g[2] for g in self.creatures]:
            if not (c.inside(x, y, BORDER) and c.dug[y][x] and c.kind[y][x] == DIRT):
                raise GenerationError('a room or creature is not on open ground')
            if (x, y) not in reached:
                raise GenerationError('part of the map cannot be reached')
        intruders = {g[2] for g in self.creatures} | set(self.hero_gates)
        for temple in self.temples:
            if walk_from(c, temple) & (intruders | set(self.temples) - {temple}):
                raise GenerationError('a start is open to intruders')
        for portal in self.portals:
            if walk_from(c, portal) & intruders:
                raise GenerationError('a portal is open to intruders')
        for x, y in c.cells():
            if any((c.kind[y][x], c.dug[y][x]) != (c.kind[q][p], c.dug[q][p])
                   for p, q in c.orbit(x, y)):
                raise GenerationError('the map is not symmetric')
        gold = [len(gold_near(c, b)) for b in self.temples]
        if min(gold) < 75 or min(gold) < 0.7 * max(gold):
            raise GenerationError('the gold is unevenly spread: %s' % gold)

    def describe(self):
        return '%s: %s, %dx%d, %d players, %s, %s gold, %s bases, seed %d' % (
            self.name, '+'.join(self.layouts), self.w, self.h, self.players,
            self.symmetry, self.gold_style, self.base_style, self.seed)

    # Output --------------------------------------------------------------

    def seat(self, number, spot, hero=False):
        if hero:
            player, faction = 'Inactive', 'Hero'
        elif self.mode == 'multiplayer':
            player, faction = 'Human' if number == 1 else 'Choice', 'Choice'
        else:
            player, faction = 'Human' if number == 1 else 'AI', 'Keeper'
        out = ['[Seat]', 'seatId\t%d' % number, 'teamId\t%d' % number, 'player\t' + player,
               'faction\t' + faction, 'startingX\t%d' % spot[0], 'startingY\t%d' % spot[1],
               'colorId\t%d' % (0 if number > 8 else number),
               'gold\t%d' % (0 if hero else 1000), 'goldMined\t0',
               'mana\t%d' % (0 if hero else 500), '[SkillDone]']
        if not hero:
            out += ['roomTreasury', 'roomDormitory', 'roomHatchery', 'roomLibrary',
                    'trapCannon', 'spellSummonWorker']
        return out + ['[/SkillDone]', '[SkillNotAllowed]', '[/SkillNotAllowed]',
                      '[SkillPending]', '[/SkillPending]', '[/Seat]']

    def text(self):
        c = self.canvas
        hero_seat = self.players + 1
        out = ['OpenDungeons_Version:0.7.1  # The version of OpenDungeons which created this file '
               '(for compatibility reasons).', '', '[Info]', 'Name\t' + self.name]
        what = ' '.join(LAYOUTS[n].__doc__ for n in self.layouts)
        foes = '%d keepers.' % self.players
        if self.hero_gates:
            foes += ' Heroes will come.'
        out += ['Description\t%s %s' % (what, foes), 'Music\tSearching_yd.ogg',
                'FightMusic\tTheDarkAmulet_MP.ogg', '[/Info]', '', '[Seats]']
        for i, spot in enumerate(self.temples):
            out += self.seat(i + 1, spot)
        if self.hero_gates:
            out += self.seat(hero_seat, self.hero_gates[0], hero=True)
        out += ['[/Seats]', '', '[Goals]', '# goalName\targuments', 'KillAllEnemies\tNULL',
                'ProtectDungeonTemple\tNULL', '[/Goals]', '', '[Tiles]', '# Map Size',
                '%d # MapSizeX' % self.w, '%d # MapSizeY' % self.h,
                '# posX\tposY\ttype\tfullness\tseatId(optional)']
        claimed = {p: i + 1 for i, t in enumerate(self.temples) for p in square(*t, 3)}
        if self.portals_linked:
            for i, portal in enumerate(self.portals):
                claimed.update({p: i + 1 for p in square(*portal, 1)})
        for x in range(self.w):
            for y in range(self.h):
                line = '%d\t%d\t%d\t%d' % (x, y, c.kind[y][x], 0 if c.dug[y][x]
                                           or c.kind[y][x] in (WATER, LAVA) else 100)
                if (x, y) in claimed and c.dug[y][x]:
                    line += '\t%d' % claimed[x, y]
                out.append(line)
        out += ['[/Tiles]', '', '[Rooms]',
                '# typeRoom\tname\tseatId\tnumTiles\t\tSubsequent Lines: tileX\ttileY']

        def room(kind, name, seat, tiles, extra=()):
            return (['[Room]', '%d\t%s\t%d\t%d' % (kind, name, seat, len(tiles))]
                    + ['%d\t%d' % p for p in tiles] + list(extra) + ['[/Room]'])

        for i, spot in enumerate(self.temples):
            out += room(TEMPLE, 'DungeonTemple%d' % (i + 1), i + 1, square(*spot, 2))
        for i, spot in enumerate(self.portals):
            out += room(PORTAL, 'Portal%d' % (i + 1), i + 1 if self.portals_linked else 0,
                        square(*spot, 1), ['9\t5'])
        for i, spot in enumerate(self.wild_portals):
            out += room(PORTAL, 'WildPortal%d' % (i + 1), 0, square(*spot, 1), ['9\t5'])
        for i, spot in enumerate(self.hero_gates):
            waves = ['9\t300\t0\t0\t-', '[Waves]']
            for first, last, party in WAVES:
                waves += ['[Wave]', 'SpawnTurnMin\t%d' % first, 'SpawnTurnMax\t%d' % last,
                          '[Creatures]'] + ['%s\t%d' % member for member in party]
                waves += ['[/Creatures]', '[/Wave]']
            out += room(PORTAL_WAVE, 'HeroGate%d' % (i + 1), hero_seat, square(*spot, 1),
                        waves + ['[/Waves]'])
        out += ['[/Rooms]', '']
        for section in ('Traps', 'Lights', 'CreatureDefinitions', 'EquipmentDefinitions'):
            out += ['[%s]' % section, '[/%s]' % section, '']
        out += ['[Creatures]']
        for i, (race, level, (x, y)) in enumerate(self.creatures):
            out.append('0\t%sWild%d\t%s\t%d\t%d\t0\t%s\t%d\t0\tmax\t100\t0\t0\tnone\tnone\t'
                       'nullSkillType\tnone\t0' % (race, i + 1, MESHES.get(race, race + '.mesh'),
                                                   x, y, race, level))
        out += ['[/Creatures]', '']
        for section in ('Spells', 'CraftedTraps', 'SkillEntity', 'GiftBoxEntity', 'Missiles',
                        'TreasuryObject', 'Chickens'):
            out += ['[%s]' % section, '[/%s]' % section, '']
        return '\n'.join(out)

    def png(self, scale=5):
        """A picture of the map, y up as in the game."""
        c = self.canvas
        colour = {DIRT: (110, 80, 50), GOLD: (240, 200, 40), ROCK: (60, 60, 65),
                  WATER: (50, 100, 220), LAVA: (230, 70, 20), GEM: (200, 60, 230)}
        marks = {g[2]: (0, 0, 0) for g in self.creatures}
        for spots, half, paint in ((self.temples, 2, (255, 255, 255)),
                                   (self.portals, 1, (120, 255, 120)),
                                   (self.wild_portals, 1, (0, 160, 90)),
                                   (self.hero_gates, 1, (255, 120, 200))):
            marks.update({p: paint for s in spots for p in square(*s, half)})
        raw = b''
        for y in reversed(range(self.h)):
            row = b''.join(bytes(marks.get((x, y), (190, 170, 140) if c.dug[y][x]
                                           else colour[c.kind[y][x]])) * scale
                           for x in range(self.w))
            raw += (b'\0' + row) * scale

        def chunk(tag, data):
            return (struct.pack('>I', len(data)) + tag + data
                    + struct.pack('>I', zlib.crc32(tag + data)))

        head = struct.pack('>IIBBBBB', self.w * scale, self.h * scale, 8, 2, 0, 0, 0)
        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head)
                + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def pick_layouts(wanted, rng):
    if wanted:
        return wanted
    names = sorted(LAYOUTS)
    return rng.sample(names, 2) if rng.random() < 0.3 else [rng.choice(names)]


def pick_size(players, rng):
    """Any proportions from square to twice as long as wide."""
    area = players * rng.uniform(2100, 3600)
    aspect = rng.choice((1.0, rng.uniform(1.0, 1.4), rng.uniform(1.4, 2.0)))
    short = max(52, round(math.sqrt(area / aspect)))
    long = max(short, round(area / short))
    return (long, short) if rng.random() < 0.5 else (short, long)


def pick_symmetry(level, rng):
    """Skirmish maps are mostly irregular, multiplayer ones mostly fair by design."""
    fits = [s for s, order in SYMMETRY_ORDER.items() if s != 'none'
            and level.players % order == 0
            and (s != 'quarter-turn' or level.w == level.h)]
    irregular = 0.7 if level.mode == 'skirmish' else 0.25
    return 'none' if not fits or rng.random() < irregular else rng.choice(fits)


def make_level(options, seed):
    """Try seeds derived from the one given until a map passes its checks."""
    problem = None
    for attempt in range(25):
        try:
            return Level(options, seed + attempt * 1000003)
        except GenerationError as error:
            problem = error
    raise SystemExit('No playable map with these options (%s). '
                     'Try a larger --size or fewer players.' % problem)


def parse_size(text):
    try:
        w, h = (int(n) for n in text.lower().split('x'))
    except ValueError:
        raise argparse.ArgumentTypeError('expected WIDTHxHEIGHT, e.g. 96x72')
    if not (40 <= w <= 250 and 40 <= h <= 250):
        raise argparse.ArgumentTypeError('each side must be between 40 and 250')
    return w, h


def parse_layout(text):
    names = text.split('+')
    unknown = [n for n in names if n not in LAYOUTS]
    if unknown or len(names) > 2:
        raise argparse.ArgumentTypeError('expected one of %s, or two joined by +'
                                         % ', '.join(LAYOUTS))
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--list', action='store_true', help='list the layouts and stop')
    parser.add_argument('--layout', type=parse_layout, help='one layout, or two joined by +')
    parser.add_argument('--mode', choices=('skirmish', 'multiplayer'), default='skirmish')
    parser.add_argument('--players', type=int, choices=range(2, 9), metavar='2-8')
    parser.add_argument('--size', type=parse_size, metavar='WxH')
    parser.add_argument('--symmetry', choices=sorted(SYMMETRY_ORDER))
    parser.add_argument('--gold', choices=GOLD_STYLES, help='how the gold lies')
    parser.add_argument('--base', choices=BASE_STYLES, help='shape of the starting bases')
    parser.add_argument('--hero-portals', type=int, metavar='N', help='portals sending hero waves')
    parser.add_argument('--wild-portals', type=int, metavar='N', help='portals nobody owns yet')
    parser.add_argument('--camps', type=int, metavar='N', help='guarded treasures')
    parser.add_argument('--name', help='level name (default: made up)')
    parser.add_argument('--seed', type=int)
    parser.add_argument('--count', type=int, default=1, help='how many maps to make')
    parser.add_argument('--preview', action='store_true', help='also write a PNG of each map')
    parser.add_argument('-o', '--output', type=Path, default=Path('.'), help='folder to write to')
    options = parser.parse_args()
    if options.list:
        for name, function in LAYOUTS.items():
            print('%-12s %s' % (name, function.__doc__))
        return
    seed = options.seed if options.seed is not None else random.SystemRandom().randrange(10 ** 6)
    deck = list(LAYOUTS)
    random.Random(seed).shuffle(deck)
    options.output.mkdir(parents=True, exist_ok=True)
    fixed_layout = options.layout
    for i in range(options.count):
        if options.count > 1 and not fixed_layout:
            # Go through all the layouts before any comes back, then pair them up.
            first = deck[i % len(deck)]
            lap = i // len(deck)
            options.layout = [first] + ([deck[(i + lap) % len(deck)]] if lap % len(deck) else [])
        try:
            level = make_level(options, seed + i)
        except ValueError as error:
            parser.error(str(error))
        stem = ''.join(ch for ch in level.name.title() if ch.isalnum()) or 'Level'
        path = options.output / (stem + '.level')
        n = 2
        while path.exists():
            path = options.output / ('%s%d.level' % (stem, n))
            n += 1
        path.write_text(level.text())
        if options.preview:
            path.with_suffix('.png').write_bytes(level.png())
        print('%s  (%s)' % (path, level.describe()))


if __name__ == '__main__':
    sys.exit(main())
