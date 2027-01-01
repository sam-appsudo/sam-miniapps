"""The 3D farm: camera, scenery, and the nodes that mirror the game state.

The world never changes the rules. It reads a `Farm`, shows it, and answers
"what is under this pixel".
"""
import math
import random

from components.extras.engine3d import Camera, InstancedMeshRenderer, Light, MeshRenderer, ProceduralSky
from components.extras.math3d import Quat, Vec3

from farm.meshkit import Builder
from farm.models import PEN_SIZE, TILE, Catalog

BACKGROUND = (0.49, 0.75, 0.30, 1.0)
CAMERA_DISTANCE = 34.0
PITCH = math.radians(40.0)
ZOOM_MIN, ZOOM_MAX = 6.5, 19.0
PAN_LIMIT = (-13.0, 12.0, -14.0, 11.0)

# Plots fill the 4 by 4 field from the middle outward, as (column, row).
FIELD = ((1, 1), (2, 1), (1, 2), (2, 2), (1, 3), (2, 3), (3, 3), (3, 2),
         (3, 1), (0, 3), (0, 2), (0, 1), (0, 0), (1, 0), (2, 0), (3, 0))
BARN = (-9.5, -2.0)
HOUSE = (-9.8, 5.4)
WINDMILL = (9.6, -2.8)
PENS = {"chicken": (-9.6, -10.0), "cow": (-3.2, -9.6), "sheep": (3.4, -9.6)}
HERDS = {"chicken": 4, "cow": 2, "sheep": 3}
ANIMAL_SCALE = {"chicken": 1.25, "cow": 1.0, "sheep": 1.05}
BAY_X = (0.0, 3.2, 6.4)
BAY_Z, ROAD_Z = 6.9, 10.4
TRACK_Z = -15.6
ENGINE_X = 4.6
WAGON_X = (2.0, -0.55, -3.1)
DRIVE_TIME = 2.6
TRAIN_TIME = 3.4

TREES = {
    "maple": ((-13.2, 1.6), (-5.6, 6.9), (-13.6, -6.4), (12.6, 4.6), (8.1, -6.4), (-14.2, 9.0), (15.0, -9.5), (-17.5, -2.0)),
    "tree": ((-6.4, -5.4), (-13.4, 5.2), (13.4, 1.0), (7.6, -13.0), (-17.4, 4.4), (12.4, -13.4), (3.2, 14.2)),
    "apple_tree": ((-14.4, -13.0), (17.0, 5.8), (-6.4, 14.4), (12.6, 14.6), (-12.9, 2.2)),
    "pine": ((-18.0, -9.6), (-16.2, -11.6), (-20.0, -5.6), (-12.8, -19.0), (-8.0, -20.0), (-3.0, -19.0), (2.0, -20.4), (7.2, -19.2),
             (12.2, -20.2), (17.6, -14.0), (19.4, -6.0), (20.4, 1.2), (-20.6, 1.8), (-20.0, 8.8), (17.4, 14.4), (-13.0, 15.0), (-1.4, 16.4), (8.2, 17.0)),
    "bush": ((-5.9, -1.0), (-12.8, -4.0), (6.6, -6.4), (10.6, 6.9), (12.2, -7.4), (-12.6, 8.2), (0.2, -12.8), (-6.4, -12.9)),
    "flowers": ((-5.4, .6), (-6.7, 5.0), (-7.4, 1.4), (5.6, 1.6), (6.0, -1.0), (-2.6, 5.6), (10.6, 1.8), (-7.0, -6.8), (.2, -6.6), (6.8, 3.4), (8.9, 13.0), (-3.4, 13.0)),
    "rock": ((8.6, 1.4), (14.8, -4.0), (-15.6, 2.8), (6.8, -11.8), (-12.0, 12.8), (15.2, 12.6)),
    "hay": ((-5.6, -4.4), (-6.5, -7.2), (11.6, 2.9)),
}


def plot_position(index):
    col, row = FIELD[index]
    return (col - 1.5) * TILE, (row - 1.5) * TILE


def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


class World:
    """Owns every node in the scene."""

    def __init__(self, engine, root, pack_index):
        self.e = engine
        self.catalog = Catalog(engine, root, pack_index)
        self.focus_x, self.focus_z, self.zoom = 0.0, 1.0, 12.5
        self.glide = None
        self.crop_nodes = {}
        self.soil = None
        self.soil_node = None
        self.locked_plot = None
        self.pops = []
        self.pen_nodes = {}
        self.animals = []
        self.rng = random.Random(7)
        self.trucks = []
        self.wagons = []
        self.train_phase = None
        self.boxes = []

    # Building

    def build(self):
        scene = self.e.scene
        scene.skybox = ProceduralSky(top="#7fb8f0", horizon="#dfeefa", bottom="#7d9a55", sun_dir=(0.35, 0.8, 0.45), env_size=16)
        scene.ambient_sky, scene.ambient_ground, scene.ambient_intensity = (0.75, 0.85, 1.0), (0.45, 0.48, 0.34), 0.75
        sun = scene.create("sun", None, (-14.0, 30.0, 10.0),
                           Light(kind="directional", color="#fff1d6", intensity=2.1, shadows=True, shadow_size=2048,
                                 shadow_distance=70.0, shadow_strength=0.6, normal_bias=0.05))
        sun.look_at(Vec3(0.0, 0.0, 0.0))
        self.camera = Camera(orthographic=True, ortho_size=self.zoom, near=1.0, far=90.0, clear="color",
                             background=BACKGROUND, hdr=False)
        self.camera_node = scene.create("camera", None, (0.0, 0.0, 0.0), self.camera)
        self._place_camera()
        self._build_ground()
        self._build_props()
        for slot, x in enumerate(BAY_X):
            node = self.catalog.place(f"truck_{slot}", None, (x, 0.0, BAY_Z), -90.0)
            load = self.catalog.place("truck_load", node)
            load.active = False
            self.trucks.append({"node": node, "load": load, "phase": "parked", "t": 0.0})
            self._box(("truck", slot), x, BAY_Z, 1.5, 3.0, 2.0)
        self.train = scene.create("train", None, (0.0, 0.0, TRACK_Z))
        self.catalog.place("engine", self.train, (ENGINE_X, 0.12, 0.0))
        for x in WAGON_X:
            node = self.catalog.place("wagon", self.train, (x, 0.12, 0.0))
            load = self.catalog.place("wagon_load", node)
            load.active = False
            self.wagons.append(load)
        self.train.active = False
        self._box(("train",), 0.8, TRACK_Z, 10.4, 2.0, 2.4)
        self._box(("barn",), BARN[0], BARN[1], 7.2, 4.8, 4.6)

    def _box(self, spot, x, z, w, d, h):
        self.boxes.append((spot, x - w / 2, 0.0, z - d / 2, x + w / 2, h, z + d / 2))

    def _build_ground(self):
        """All flat scenery is one mesh, so it costs one draw call."""
        b = Builder()
        b.flat(0, 0, 0, 150, 150, "grass")
        rng = random.Random(3)
        for _ in range(26):
            self._disc(b, rng.uniform(-22, 22), .008, rng.uniform(-22, 20), rng.uniform(.8, 2.4), rng.choice(("grass_light", "grass_dark")), .6)
        b.flat(0, .02, ROAD_Z, 150, 3.2, "path_dark").flat(0, .03, ROAD_Z, 150, 2.7, "path")
        for x in BAY_X:
            b.flat(x, .032, 7.5, 2.2, 4.4, "path")
        b.flat(0, .018, 0, 9.3, 9.3, "path_dark").flat(0, .026, 0, 8.9, 8.9, "grass_dark")
        b.flat(-5.75, .028, 7.3, 1.5, 4.4, "path").flat(-6.6, .029, 5.4, 3.0, 1.4, "path")
        b.flat(-9.5, .028, 2.4, 1.5, 3.4, "path").flat(-5.8, .027, -2.0, 2.6, 1.4, "path")
        b.flat(0, .02, TRACK_Z, 150, 2.6, "stone")
        for i in range(90):
            b.box(-54 + i * 1.2, .02, TRACK_Z, .3, .06, 2.0, "wood_dark")
        for z in (-.42, .42):
            b.box(0, .08, TRACK_Z + z, 150, .08, .1, "metal")
        b.box(1.0, 0, TRACK_Z + 2.35, 9.6, .3, 1.7, "stone", "wood_light")
        for x in (-3.3, 5.3):
            b.box(x, .3, TRACK_Z + 2.8, .16, 1.5, .16, "wood_dark")
        b.box(1.0, 1.45, TRACK_Z + 2.8, 9.0, .5, .1, "teal", taper=1.0)
        self._disc(b, 13.0, .02, -4.6, 3.5, "path", .8)
        self._disc(b, 13.0, .03, -4.6, 3.1, "water", .8)
        self._disc(b, 12.3, .036, -5.0, 1.3, "water_light", .5)
        self.e.scene.create("ground", None, (0.0, 0.0, 0.0), MeshRenderer(b.mesh("ground"), self.catalog.material, cast_shadows=False))

    @staticmethod
    def _disc(b, x, y, z, r, color, squash):
        b.face([(x + math.cos(-i * math.tau / 14) * r, y, z + math.sin(-i * math.tau / 14) * r * squash) for i in range(14)], color)

    def _build_props(self):
        rng = random.Random(11)
        place = self.catalog.place
        for key, spots in TREES.items():
            items = [((x, 0.0, z), rng.uniform(0, 360), rng.uniform(.85, 1.2)) for x, z in spots]
            group = InstancedMeshRenderer(self.catalog.mesh(key), self.catalog.material, cast_shadows=key != "flowers")
            group.set_transforms([(pos, Quat.from_euler(0.0, yaw, 0.0), scale) for pos, yaw, scale in items])
            self.e.scene.create(key, None, (0.0, 0.0, 0.0), group)
        place("yard")
        place("barn", None, (BARN[0], 0.0, BARN[1]), 90.0)
        place("house", None, (HOUSE[0], 0.0, HOUSE[1]), 90.0)
        mill = place("windmill", None, (WINDMILL[0], 0.0, WINDMILL[1]), 45.0)
        self.blades = place("windmill_blades", mill, (0.0, 3.5, 1.24))

    # Camera

    def _place_camera(self):
        x0, x1, z0, z1 = PAN_LIMIT
        self.focus_x = max(x0, min(x1, self.focus_x))
        self.focus_z = max(z0, min(z1, self.focus_z))
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, self.zoom))
        flat = math.cos(PITCH) * CAMERA_DISTANCE * math.sqrt(0.5)
        node = self.camera_node
        node.position = (self.focus_x + flat, math.sin(PITCH) * CAMERA_DISTANCE, self.focus_z + flat)
        node.look_at(Vec3(self.focus_x, 0.0, self.focus_z))
        self.camera.ortho_size = self.zoom

    def pan_pixels(self, dx, dy):
        """Moves the ground with a finger that moved by (dx, dy) pixels."""
        unit = 2.0 * self.zoom / max(1, self.e.height)
        right, up = dx * unit * math.sqrt(0.5), dy * unit / math.sin(PITCH) * math.sqrt(0.5)
        self.focus_x -= right + up
        self.focus_z += right - up
        self.glide = None
        self._place_camera()

    def zoom_by(self, factor):
        self.zoom *= factor
        self._place_camera()

    def look(self, x, z):
        """Starts a short glide to a ground point."""
        self.glide = (x, z)

    def ground_at(self, px, py):
        ray = self.camera.screen_point_to_ray(px, py, self.e.width, self.e.height)
        if ray.direction.y >= -1e-4:
            return None
        p = ray.at(-ray.origin.y / ray.direction.y)
        return p.x, p.z

    def screen(self, x, y, z):
        """Pixel position of a world point, or None when it is off screen."""
        p = self.camera.world_to_screen(Vec3(x, y, z), self.e.width, self.e.height)
        if p is None or not (-60 < p[0] < self.e.width + 60 and -60 < p[1] < self.e.height + 60):
            return None
        return p[0], p[1]

    # Picking

    def plot_at(self, px, py, count):
        """Index of the plot under a pixel. `count` is the next plot for sale."""
        g = self.ground_at(px, py)
        if g is None:
            return None
        col, row = math.floor(g[0] / TILE + 2.0), math.floor(g[1] / TILE + 2.0)
        if (col, row) not in FIELD:
            return None
        index = FIELD.index((col, row))
        return index if index <= count else None

    def spot_at(self, px, py, count):
        """What a tap means: ("plot", i), ("barn",), ("pen", kind), ("truck", slot), ("train",) or None."""
        ray = self.camera.screen_point_to_ray(px, py, self.e.width, self.e.height)
        o, d = ray.origin, ray.direction
        best, best_t = None, math.inf
        for spot, x0, y0, z0, x1, y1, z1 in self.boxes:
            near, far = 0.0, math.inf
            for start, step, low, high in ((o.x, d.x, x0, x1), (o.y, d.y, y0, y1), (o.z, d.z, z0, z1)):
                step = step or 1e-9
                a, b = (low - start) / step, (high - start) / step
                near, far = max(near, min(a, b)), min(far, max(a, b))
            if near <= far and near < best_t:
                best, best_t = spot, near
        if best is not None:
            return best
        index = self.plot_at(px, py, count)
        return None if index is None else ("plot", index)

    def spots(self, farm):
        """Every place a keyboard or controller cursor can stand on."""
        out = [("plot", i) for i in range(min(len(farm.plots) + 1, len(FIELD)))]
        out += [("barn",), ("train",)] + [("pen", k) for k in PENS] + [("truck", i) for i in range(len(BAY_X))]
        return out

    def anchor(self, spot):
        """World point just above a spot, for bubbles and the cursor."""
        kind = spot[0]
        if kind == "plot":
            x, z = plot_position(spot[1])
            return x, .9, z
        if kind == "barn":
            return BARN[0], 5.8, BARN[1]
        if kind == "pen":
            x, z = PENS[spot[1]]
            return x, 1.9, z
        if kind == "truck":
            return BAY_X[spot[1]], 1.9, BAY_Z
        return .8, 2.2, TRACK_Z

    def pixel(self, spot):
        """Where a spot's anchor falls on screen, even outside the view."""
        p = self.camera.world_to_screen(Vec3(*self.anchor(spot)), self.e.width, self.e.height)
        return (0.0, 0.0) if p is None else (p[0], p[1])

    # State

    def sync(self, farm, now):
        """Shows changes in the rules. Call after actions and a few times a second."""
        if self.soil != len(farm.plots):
            self._sync_field(len(farm.plots), farm.cfg["plots"]["max"])
        for i in range(len(farm.plots)):
            p = farm.progress(i, now)
            key = None
            if p is not None:
                crop = farm.plots[i]["crop"]
                key = "sprout" if p < .33 else crop + ("_ripe" if p >= 1.0 else "_mid")
            old = self.crop_nodes.get(i)
            if (old[0] if old else None) == key:
                continue
            if old:
                self.pops = [pop for pop in self.pops if pop[0] is not old[1]]
                old[1].destroy()
                del self.crop_nodes[i]
            if key:
                x, z = plot_position(i)
                node = self.catalog.place(key, None, (x, 0.0, z))
                self.crop_nodes[i] = (key, node)
                self.pops.append([node, 0.0])
        for kind in PENS:
            owned = kind in farm.pens
            if self.pen_nodes.get(kind, (None,))[0] != owned:
                self._sync_pen(kind, owned)
        for slot, truck in enumerate(self.trucks):
            home = farm.order_ready(slot, now)
            if truck["phase"] == "gone" and farm.orders[slot]["at"] - now < DRIVE_TIME:
                truck["phase"], truck["t"] = "arriving", 0.0
                truck["load"].active = False
            elif truck["phase"] == "parked" and not home:
                truck["phase"], truck["t"] = "leaving", 0.0
        self._sync_train(farm, now)

    def _sync_field(self, count, most):
        grow = self.soil is not None
        self.soil = count
        if self.soil_node:
            self.soil_node.destroy()
        soil = InstancedMeshRenderer(self.catalog.mesh("plot"), self.catalog.material, cast_shadows=False)
        soil.set_transforms([((x, 0.0, z), None, 1.0) for x, z in map(plot_position, range(count))])
        self.soil_node = self.e.scene.create("soil", None, (0.0, 0.0, 0.0), soil)
        if self.locked_plot:
            self.pops = [pop for pop in self.pops if pop[0] is not self.locked_plot]
            self.locked_plot.destroy()
            self.locked_plot = None
        if count < most:
            x, z = plot_position(count)
            self.locked_plot = self.catalog.place("plot_locked", None, (x, 0.0, z))
            if grow:
                self.pops.append([self.locked_plot, 0.0])

    def _sync_pen(self, kind, owned):
        old = self.pen_nodes.get(kind)
        if old:
            old[1].destroy()
        else:
            self._box(("pen", kind), *PENS[kind], *PEN_SIZE, 1.5)
        x, z = PENS[kind]
        node = self.catalog.place("pen_" + kind if owned else "pen_locked", None, (x, 0.0, z))
        self.pen_nodes[kind] = (owned, node)
        if not owned:
            for a in self.animals:
                if a["kind"] == kind:
                    a["node"].destroy()
            self.animals = [a for a in self.animals if a["kind"] != kind]
            return
        for i in range(HERDS[kind]):
            ax, az = self.rng.uniform(-1.9, 1.9), self.rng.uniform(-.1, 1.5)
            animal = self.catalog.place(kind, None, (x + ax, .05, z + az), self.rng.uniform(0, 360), ANIMAL_SCALE[kind])
            self.animals.append({"kind": kind, "node": animal, "home": (x, z), "x": x + ax, "z": z + az, "goal": None,
                                 "wait": self.rng.uniform(0, 4), "speed": .55 if kind == "chicken" else .4})

    def _sync_train(self, farm, now):
        state = farm.train_state(now)
        if self.train_phase is None:
            self.train_phase = "waiting" if state == "waiting" else "gone"
            self.train_t = 0.0
            self.train.active = state == "waiting"
        elif self.train_phase == "gone" and state == "waiting":
            self.train_phase, self.train_t = "arriving", 0.0
        elif self.train_phase == "waiting" and state != "waiting":
            self.train_phase, self.train_t = "leaving", 0.0
        if state == "waiting":
            for load, wagon in zip(self.wagons, farm.train["wagons"]):
                if load.active != wagon["done"]:
                    load.active = wagon["done"]

    def load_truck(self, slot):
        self.trucks[slot]["load"].active = True

    # Motion

    def update(self, dt):
        if self.glide:
            gx, gz = self.glide
            k = 1.0 - math.exp(-7.0 * dt)
            self.focus_x += (gx - self.focus_x) * k
            self.focus_z += (gz - self.focus_z) * k
            if abs(gx - self.focus_x) + abs(gz - self.focus_z) < .05:
                self.glide = None
            self._place_camera()
        self.blades.rotate(Vec3(0.0, 0.0, 1.0), -28.0 * dt)
        if self.pops:
            self._update_pops(dt)
        for animal in self.animals:
            self._walk(animal, dt)
        for slot, truck in enumerate(self.trucks):
            if truck["phase"] in ("leaving", "arriving"):
                self._drive(truck, BAY_X[slot], dt)
        if self.train_phase in ("leaving", "arriving"):
            self._roll(dt)

    def _update_pops(self, dt):
        """Quick squash and stretch when something appears."""
        keep = []
        for pop in self.pops:
            pop[1] += dt / .3
            t = min(1.0, pop[1])
            s = 1.0 + math.sin(t * math.pi) * .22 - (1.0 - t) * .5
            pop[0].scale = Vec3(1.0, s, 1.0)
            if t < 1.0:
                keep.append(pop)
        self.pops = keep

    def _walk(self, a, dt):
        if a["goal"] is None:
            a["wait"] -= dt
            if a["wait"] > 0:
                return
            hx, hz = a["home"]
            a["goal"] = (hx + self.rng.uniform(-2.0, 2.0), hz + self.rng.uniform(-.2, 1.6))
            dx, dz = a["goal"][0] - a["x"], a["goal"][1] - a["z"]
            a["node"].rotation = Quat.from_euler(0.0, math.degrees(math.atan2(-dx, -dz)), 0.0)
        dx, dz = a["goal"][0] - a["x"], a["goal"][1] - a["z"]
        left, step = math.hypot(dx, dz), a["speed"] * dt
        if left <= step or left < 1e-3:
            a["goal"], a["wait"] = None, self.rng.uniform(1.5, 6.0)
            return
        a["x"] += dx / left * step
        a["z"] += dz / left * step
        a["node"].position = (a["x"], .05 + abs(math.sin((a["x"] + a["z"]) * 9.0)) * .05, a["z"])

    def _drive(self, truck, bay, dt):
        """Out of the bay and right along the road, or in from the left and back into the bay."""
        truck["t"] = min(1.0, truck["t"] + dt / DRIVE_TIME)
        t = truck["t"]
        leaving = truck["phase"] == "leaving"
        if leaving:
            turn, run = _smooth(min(1.0, t / .4)), max(0.0, (t - .3) / .7)
            x, yaw = bay + run * run * 34.0, -90.0 * (1.0 - turn)
        else:
            turn, run = 1.0 - _smooth(max(0.0, (t - .6) / .4)), 1.0 - min(1.0, t / .65)
            x, yaw = bay - run * run * 34.0, -90.0 * (1.0 - turn)
        node = truck["node"]
        node.position = (x, 0.0, BAY_Z + (ROAD_Z - BAY_Z) * turn)
        node.rotation = Quat.from_euler(0.0, yaw, 0.0)
        if t >= 1.0:
            truck["phase"] = "gone" if leaving else "parked"

    def _roll(self, dt):
        self.train_t = min(1.0, self.train_t + dt / TRAIN_TIME)
        t = self.train_t
        leaving = self.train_phase == "leaving"
        self.train.active = not (leaving and t >= 1.0)
        self.train.position = (t * t * 46.0 if leaving else -(1.0 - t) ** 2 * 46.0, 0.0, TRACK_Z)
        if t >= 1.0:
            self.train_phase = "gone" if leaving else "waiting"
