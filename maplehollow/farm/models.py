"""Every model in the game, built from farm pack shapes and a few simple parts.

`BUILDERS` lists every model key. Models stand on y = 0, centred on x and z.
Vehicles face +x. Animals face -z, the engine's forward direction. The pack has
no train, windmill, wheat, carrot, strawberry or pumpkin, so those are drawn here.
"""
import math
import random

from components.extras.engine3d import MeshRenderer
from components.extras.math3d import Quat, Vec3

from farm.meshkit import Builder, Pack, palette_material

TILE = 2.1
PEN_SIZE = (5.4, 4.4)
SUNFLOWERS = ((-7.2, 8.0), (-7.0, 3.4), (7.4, -1.4), (-12.4, 7.8), (9.2, 4.6))
ROWS = ((-.56, -.6), (0, -.25), (.56, -.6), (-.56, .35), (0, .68), (.56, .35))
CROP_SPOTS = [(x * .56, z * .56) for x in (-1, 0, 1) for z in (-1, 0, 1)]


def plot(b):
    b.box(0, 0, 0, 1.96, .14, 1.96, "soil_dark", "soil")
    for x in (-.56, 0, .56):
        b.box(x, .14, 0, .34, .07, 1.8, "soil_wet", taper=.7)


def plot_locked(b):
    b.box(0, 0, 0, 1.96, .06, 1.96, "grass_dark", "grass_light")
    b.box(0, 0, 0, .1, .75, .1, "wood_dark").box(0, .5, .04, .85, .5, .1, "wood_light")
    for x, z in ((-.7, .6), (.65, -.6), (.7, .55)):
        b.ball(x, .1, z, .16, "leaf_light", 5)


def _patch(draw):
    """Repeats one plant over a plot with small, stable variations."""
    def build(b):
        rng = random.Random(4)
        for x, z in CROP_SPOTS:
            b.at(x + rng.uniform(-.05, .05), .18, z + rng.uniform(-.05, .05), rng.uniform(0, 360), rng.uniform(.9, 1.1))
            draw(b)
    return build


def _leaves(b, count, length, height, color, width=.09, y=0.0):
    for i in range(count):
        a = i * math.tau / count
        c, s = math.cos(a), math.sin(a)
        tip, l, r = (c * length, y + height, s * length), (-s * width, y, c * width), (s * width, y, -c * width)
        mid = (c * length * .5, y + height * .8, s * length * .5)
        b.face((l, mid, r), color).face((r, mid, l), color)
        ml, mr = (mid[0] - s * width, mid[1], mid[2] + c * width), (mid[0] + s * width, mid[1], mid[2] - c * width)
        b.face((ml, tip, mr), color).face((mr, tip, ml), color)


def _sprout(b):
    _leaves(b, 3, .16, .16, "leaf_light")


def _wheat(ripe):
    stalk, ear, h = ("wheat_dark", "wheat", .62) if ripe else ("leaf_light", "leaf", .42)

    def draw(b):
        for x, z in ((0, 0), (.15, .08), (-.13, .11), (.05, -.16), (-.1, -.09)):
            b.box(x, 0, z, .045, h, .045, stalk)
            b.lathe(x, h - .06, z, [(0, 0), (.075, .1), (.05, .26), (0, .34)], ear, 4)
    return draw


def _corn(ripe):
    young = {"#fdd835": "#49ae4c", "#795548": "#49ae4c"}

    def build(b):
        for i, (x, z) in enumerate(ROWS):
            b.part("plant_001", x, .18, z, i * 77, .5 if ripe else .3, None if ripe else young)
    return build


def _carrot(ripe):
    def draw(b):
        if ripe:
            b.lathe(0, -.12, 0, [(.05, 0), (.15, .2), (.13, .28), (0, .3)], "orange", 7)
        _leaves(b, 6, .24, .36 if ripe else .28, "leaf", .05, .14 if ripe else 0)
    return draw


def _berry(ripe):
    def draw(b):
        b.ball(0, .13, 0, .22, "leaf", 6, .75)
        _leaves(b, 5, .3, .1, "leaf_light", .11, .16)
        spots = ((.2, .1, .1), (-.17, .13, .13), (.03, .11, -.24), (-.2, .1, -.1), (.1, .26, .12))
        for x, y, z in spots:
            if ripe:
                b.lathe(x, y - .08, z, [(0, 0), (.09, .11), (0, .17)], "red", 5)
            else:
                b.ball(x, y + .06, z, .045, "cream", 4)
    return draw


def _tomato(ripe):
    def build(b):
        for i, (x, z) in enumerate(ROWS):
            b.at(x, .18, z, i * 101).part("plant_006", scale=.56 if ripe else .36)
            if ripe:
                for tx, ty, tz in ((.17, .3, .1), (-.16, .5, .12), (.1, .72, -.16), (-.12, .28, -.15), (.13, .92, .1)):
                    b.lathe(tx, ty - .1, tz, [(0, 0), (.1, .07), (.08, .16), (0, .19)], "red", 5)
    return build


def _pumpkin(ripe):
    def build(b):
        rng = random.Random(9)
        for x, z in ((-.45, -.42), (.46, -.4), (-.42, .45), (.45, .46), (0, .02)):
            b.at(x, .2, z, rng.uniform(0, 360), rng.uniform(.88, 1.1))
            _leaves(b, 5, .4, .16, "leaf", .15)
            if ripe:
                b.lathe(0, 0, 0, [(0, 0), (.2, .02), (.31, .17), (.23, .34), (.05, .35)], "orange", 9)
                b.box(0, .33, 0, .07, .13, .07, "leaf_dark")
            else:
                b.ball(0, .12, 0, .13, "leaf_light", 6)
    return build


def barn(b):
    b.part("hangar_002", 0, 0, -.3, 0, .4)


def house(b):
    b.part("house_008", 0, 0, 0, 0, .62)


def windmill(b):
    b.lathe(0, 0, 0, [(1.35, 0), (.85, 3.6)], "cream", 8).lathe(0, 3.6, 0, [(1.1, 0), (0, 1.1)], "red", 8)
    b.box(0, 0, 1.16, .7, 1.2, .2, "wood").box(0, 3.35, .95, .22, .22, .5, "wood_dark")


def windmill_blades(b):
    for i in range(4):
        c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][i]
        for lo, hi, w, z, color in ((0, 2.3, .06, 0, "wood_dark"), (.5, 2.2, .3, .03, "white")):
            p = [(-w, lo, z), (w, lo, z), (w, hi, z), (-w, hi, z)]
            quad = [(x * c - y * s, x * s + y * c, zz) for x, y, zz in p]
            b.face(quad, color).face(quad[::-1], color)


def _fence(b, piece, w, d):
    """Two fence pieces on each long side and two on each short side."""
    length = {"fence_001": 2.38, "fence_015": 2.56}[piece]
    for side in (-1, 1):
        for half in (-1, 1):
            b.at(half * w / 4, .03, side * d / 2, 0, w / 2 / length).part(piece)
            b.at(side * w / 2, .03, half * d / 4, 90, d / 2 / length).part(piece)
    b.at()


def _pen(kind):
    def build(b):
        w, d = PEN_SIZE
        b.box(0, 0, 0, w, .05, d, "path", "straw" if kind == "chicken" else "grass_light")
        _fence(b, "fence_015" if kind == "chicken" else "fence_001", w, d)
        if kind == "chicken":
            b.part("coop_002", -1.45, .05, -1.05, 0, .95)
        elif kind == "cow":
            b.part("stall_001", -1.1, .05, -1.35, 0, .62).part("hay_002", -1.1, .05, -1.4, 0, .5)
        else:
            b.part("hangar_011", -1.7, .05, -1.05, 0, .36)
        b.box(1.5, .05, -1.6, 1.5, .3, .5, "wood_dark", "straw")
    return build


def pen_locked(b):
    w, d = PEN_SIZE
    b.box(0, 0, 0, w, .05, d, "grass_dark", "grass_light")
    b.box(0, 0, 0, .14, 1.1, .14, "wood_dark").box(0, .75, .08, 1.6, .75, .12, "wood_light")
    for x, z in ((-2, 1.4), (1.9, -1.3), (-1.7, -1.2), (2, 1.5)):
        b.ball(x, .15, z, .32, "leaf", 6, .8).box(x + .5, 0, z + .1, .35, .25, .3, "stone", taper=.7)


def chicken(b):
    b.part("chicken_003", yaw=180)


def cow(b):
    b.part("cow_001", yaw=180, scale=.62)


def sheep(b):
    b.part("sheep_001", yaw=180, scale=.85)


def _truck(body, side):
    def build(b):
        b.part("car_015", yaw=90, scale=.64, recolor={"#00bcd4": body, "#0097a7": side})
    return build


def truck_load(b):
    for z, c in ((-.3, "orange"), (.3, "red")):
        b.at(-.72, .58, z, 90, .8).part("case_001", 0, 0, .51)
        for dx, dz in ((-.15, -.25), (.15, -.2), (-.12, .1), (.14, .15), (0, .33)):
            b.ball(dx, .4, dz, .15, c, 6)
    b.at()


def engine(b):
    b.box(0, .4, 0, 3.0, .22, 1.2, "black")
    b.box(-.95, .6, 0, 1.0, 1.35, 1.25, "engine").box(-.95, 1.95, 0, 1.3, .12, 1.5, "red")
    for z in (-.64, .64):
        b.box(-.95, 1.3, z, .6, .45, .03, "glass")
    b.box(.5, .62, 0, 1.9, .85, .9, "engine_dark", taper=.8)
    for x in (.0, .6, 1.2):
        b.box(x, .6, 0, .1, .92, .96, "yellow", taper=.8)
    b.lathe(1.0, 1.4, 0, [(.14, 0), (.14, .45), (.25, .6), (.2, .68)], "black", 8).lathe(.3, 1.4, 0, [(.2, 0), (.18, .2), (0, .32)], "yellow", 8)
    b.box(1.62, .2, 0, .35, .35, 1.0, "red", taper=.5).ball(1.48, 1.1, 0, .15, "yellow", 6)
    for x in (-1.0, 0, .9):
        for z in (-.55, .55):
            b.wheel(x, .34, z, .34, .14, "black", "red")


def wagon(b):
    b.box(0, .4, 0, 2.0, .16, 1.15, "black").box(0, .56, 0, 1.9, .1, 1.1, "wood_dark")
    for z in (-.55, .55):
        b.box(0, .56, z, 1.95, .65, .09, "red").box(0, 1.17, z, 2.0, .08, .13, "cream")
    for x in (-.94, .94):
        b.box(x, .56, 0, .09, .65, 1.1, "red").box(x, 1.17, 0, .13, .08, 1.2, "cream")
        for z in (-.5, .5):
            b.wheel(x * .65, .28, z, .28, .14)
    b.box(1.2, .42, 0, .5, .1, .14, "metal")


def wagon_load(b):
    b.box(0, .6, 0, 1.75, .45, .95, "straw")
    for i in range(12):
        b.ball(-.68 + (i % 4) * .45, 1.1, -.3 + (i // 4) * .3, .19, ("orange", "wheat", "red")[i % 3], 6)


def tree(b):
    b.part("tree_003", scale=.55)


def apple_tree(b):
    b.part("tree_010", scale=.52)


def maple(b):
    b.part("tree_003", scale=.55, recolor={"#49ae4c": "maple", "#65bb6a": "orange"})


def pine(b):
    b.part("fir_tree_001", scale=.52)


def bush(b):
    b.part("bush_001", scale=.5)


def flowers(b):
    for x, z, c in ((0, 0, "white"), (.3, .15, "yellow"), (-.25, .2, "red"), (.1, -.3, "white"), (-.3, -.15, "yellow")):
        b.box(x, 0, z, .03, .17, .03, "leaf").ball(x, .2, z, .075, c, 5, .6)


def rock(b):
    b.lathe(0, 0, 0, [(.45, 0), (.38, .25), (.14, .42), (0, .43)], "stone", 6).lathe(.42, 0, .15, [(.22, 0), (.15, .17), (0, .2)], "stone_dark", 5)


def hay(b):
    b.part("hay_001", -.35, 0, 0, 20, .5).part("hay_002", .75, 0, .25, 70, .5)


def yard(b):
    """Farm things that never move, merged into one mesh. Placed in world positions."""
    b.part("tower_002", -12.9, 0, -4.9, 0, .5)
    b.part("tractor_001", -5.9, 0, 3.1, 25, .55)
    b.part("cart_001", -7.0, 0, -4.6, 130, .8)
    b.part("case_001", -6.0, 0, .9, 20, .9).part("case_001", -6.4, 0, 1.2, 75, .9)
    b.part("pointer_002", -4.3, 1.0, 7.9, 45, .7)
    for x, z in SUNFLOWERS:
        for dx, dz, k in ((0, 0, .75), (.5, .1, .6), (-.3, .45, .66)):
            b.part("plant_007", x + dx, 0, z + dz, 45 + dx * 40, k)


BUILDERS = {
    "plot": plot, "plot_locked": plot_locked, "sprout": _patch(_sprout),
    "wheat_mid": _patch(_wheat(False)), "wheat_ripe": _patch(_wheat(True)),
    "corn_mid": _corn(False), "corn_ripe": _corn(True),
    "carrot_mid": _patch(_carrot(False)), "carrot_ripe": _patch(_carrot(True)),
    "strawberry_mid": _patch(_berry(False)), "strawberry_ripe": _patch(_berry(True)),
    "tomato_mid": _tomato(False), "tomato_ripe": _tomato(True),
    "pumpkin_mid": _pumpkin(False), "pumpkin_ripe": _pumpkin(True),
    "barn": barn, "house": house, "windmill": windmill, "windmill_blades": windmill_blades,
    "pen_chicken": _pen("chicken"), "pen_cow": _pen("cow"), "pen_sheep": _pen("sheep"), "pen_locked": pen_locked,
    "chicken": chicken, "cow": cow, "sheep": sheep,
    "truck_0": _truck("teal", "teal_dark"), "truck_1": _truck("orange", "orange_dark"), "truck_2": _truck("blue", "blue_dark"),
    "truck_load": truck_load, "engine": engine, "wagon": wagon, "wagon_load": wagon_load,
    "tree": tree, "apple_tree": apple_tree, "maple": maple, "pine": pine, "bush": bush, "flowers": flowers, "rock": rock, "hay": hay, "yard": yard,
}


class Catalog:
    """Creates nodes for model keys. Every mesh is built once and shares one material."""

    def __init__(self, engine, root, pack_index):
        Pack.load(root, pack_index)
        self.engine = engine
        self.material = palette_material()
        self.meshes = {}

    def mesh(self, key):
        if key not in self.meshes:
            b = Builder()
            BUILDERS[key](b)
            self.meshes[key] = b.mesh(key)
        return self.meshes[key]

    def place(self, key, parent=None, position=(0.0, 0.0, 0.0), yaw=0.0, scale=1.0, shadows=True):
        node = self.engine.scene.create(key, parent, position, MeshRenderer(self.mesh(key), self.material, cast_shadows=shadows))
        node.rotation = Quat.from_euler(0.0, yaw, 0.0)
        node.scale = Vec3(scale, scale, scale)
        return node
