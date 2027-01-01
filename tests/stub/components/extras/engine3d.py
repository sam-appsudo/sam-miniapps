"""Strict stand-in for the documented engine calls the game uses. See README.md."""
import functools
import os
from array import array

from components.extras.math3d import Quat, Vec3

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def strict(*names):
    """Allows only the listed public attributes to be set."""
    def wrap(cls):
        def setter(self, name, value):
            if not name.startswith("_") and name not in names and not hasattr(type(self), name):
                raise AttributeError(f"{cls.__name__}.{name} is not documented")
            object.__setattr__(self, name, value)
        cls.__setattr__ = setter
        return cls
    return wrap


class TextureSettings:
    def __init__(self, mipmaps=True, filter="linear", wrap="repeat"):
        assert filter in ("linear", "nearest") and wrap in ("repeat", "clamp", "mirror")


class TextureAsset:
    def __init__(self, name="texture", settings=None):
        self.name = name

    @staticmethod
    def from_pixels(width, height, data, fmt="rgba8", settings=None, name="pixels"):
        assert isinstance(data, (bytes, bytearray, array)) and len(data) == width * height * 4
        t = TextureAsset(name, settings)
        t.pixels = (width, height, bytes(data))
        return t


class Material:
    made = 0
    NAMES = ("color", "base_map", "metallic", "roughness", "emissive")

    def __init__(self, props):
        self.props = props
        Material.made += 1

    @staticmethod
    def pbr(color, metallic, roughness):
        return Material({"color": color, "metallic": metallic, "roughness": roughness})

    def set(self, name, value):
        assert name in Material.NAMES, name
        self.props[name] = value
        return self


class MeshData:
    def __init__(self):
        self.position, self.normal, self.uv, self.indices = array("f"), array("f"), array("f"), array("H")

    @property
    def vertex_count(self):
        return len(self.position) // 3

    def validate(self):
        n = self.vertex_count
        assert all(isinstance(a, array) for a in (self.position, self.normal, self.uv, self.indices))
        assert len(self.normal) == n * 3 and len(self.uv) == n * 2 and len(self.indices) % 3 == 0 and n
        assert max(self.indices) < n
        assert self.indices.typecode == "I" or n <= 65536


class Mesh:
    def __init__(self, data, name="mesh", dynamic=False):
        data.validate()
        self.data, self.name = data, name


class Component:
    execution_order = 0

    def __init__(self):
        self.node, self._started = None, False

    @property
    def scene(self): return self.node._scene
    @property
    def engine(self): return self.node._scene._engine
    def start(self): pass
    def update(self, dt): pass
    def on_destroy(self): pass


class MeshRenderer(Component):
    def __init__(self, mesh=None, material=None, materials=None, cast_shadows=True, receive_shadows=True, cull=True):
        super().__init__()
        self.mesh, self.material, self.cast_shadows = mesh, material, cast_shadows


class InstancedMeshRenderer(MeshRenderer):
    def __init__(self, mesh=None, material=None, matrices=None, **kw):
        assert set(kw) <= {"cast_shadows", "receive_shadows", "cull"}
        super().__init__(mesh, material, **kw)
        self.items = []

    def set_transforms(self, items):
        self.items = [(p, r, s) for p, r, s in items]
        assert all(r is None or isinstance(r, Quat) for _, r, _ in self.items)


@strict("node", "kind", "color", "intensity", "shadows", "shadow_distance")
class Light(Component):
    def __init__(self, kind="directional", color="#ffffff", intensity=1.0, range=15.0, spot_angle=45.0, spot_inner=0.0, shadows=False,
                 shadow_size=1024, shadow_bias=.0015, normal_bias=.04, shadow_distance=40.0, shadow_strength=1.0, shadow_softness=1.0,
                 culling_mask=-1, radius=0.0, cascades=1, cascade_lambda=.65, shadow_caster_range=40.0):
        super().__init__()


class Camera(Component):
    def __init__(self, fov=60.0, near=.1, far=500.0, orthographic=False, ortho_size=5.0, clear="skybox", background=(0, 0, 0, 1),
                 culling_mask=-1, depth=0, viewport=(0, 0, 1, 1), target=None, post=None, hdr=True, exposure=1.0, aspect=None, msaa_hint=False):
        super().__init__()
        self.ortho_size = ortho_size

    def _basis(self):
        q = self.node.rotation
        return q.turn(Vec3(1, 0, 0)), q.turn(Vec3(0, 1, 0)), q.turn(Vec3(0, 0, -1))

    def world_to_screen(self, p, width, height):
        right, up, ahead = self._basis()
        d = p - self.node.position
        k = height / (2 * self.ortho_size)
        return width / 2 + d.dot(right) * k, height / 2 - d.dot(up) * k, d.dot(ahead)

    def screen_point_to_ray(self, x, y, width, height):
        right, up, ahead = self._basis()
        k = 2 * self.ortho_size / height
        return Ray(self.node.position + right * ((x - width / 2) * k) + up * ((height / 2 - y) * k), ahead)


class Ray:
    def __init__(self, origin, direction):
        self.origin, self.direction = origin, direction

    def at(self, t):
        return self.origin + self.direction * t


class ProceduralSky:
    def __init__(self, top="", horizon="", bottom="", sun_dir=(0, 1, 0), sun_color="", sun_intensity=1.0, intensity=1.0, env_size=32):
        pass


def vec(v):
    return v if isinstance(v, Vec3) else Vec3(*v) if isinstance(v, tuple) else Vec3(v, v, v)


@strict("name", "parent", "active", "layer", "position", "rotation", "scale")
class Node:
    def __init__(self, name, scene, parent):
        self._scene, self._parts, self._dead, self._kids = scene, [], False, []
        self.name, self.parent, self.active = name, parent, True
        self._p, self._r, self._s = Vec3(), Quat(), Vec3(1, 1, 1)
        if parent:
            parent._kids.append(self)

    def _alive(self):
        assert not self._dead, f"{self.name} was used after destroy()"

    position = property(lambda s: s._p, lambda s, v: (s._alive(), object.__setattr__(s, "_p", vec(v))))
    rotation = property(lambda s: s._r, lambda s, v: (s._alive(), object.__setattr__(s, "_r", v)))
    scale = property(lambda s: s._s, lambda s, v: (s._alive(), object.__setattr__(s, "_s", vec(v))))

    def get_component(self, kind):
        return next((c for c in self._parts if isinstance(c, kind)), None)

    def rotate(self, axis, degrees):
        assert isinstance(axis, Vec3)
        self.rotation = self.rotation * Quat.from_axis_angle(axis, degrees)

    def look_at(self, target):
        import math
        d = (target - self.position).normalized()
        self.rotation = Quat.from_euler(math.degrees(math.asin(d.y)), math.degrees(math.atan2(-d.x, -d.z)), 0)

    def destroy(self):
        self._alive()
        self._dead = True
        for k in self._kids:
            if not k._dead:
                k.destroy()


@strict("skybox", "ambient_sky", "ambient_ground", "ambient_intensity")
class Scene:
    def __init__(self, engine):
        self._engine, self._nodes = engine, []

    def create(self, name="Node", parent=None, position=(0.0, 0.0, 0.0), *components):
        node = Node(name, self, parent)
        node.position = position
        for c in components:
            assert c.node is None, "a component belongs to one node"
            c.node = node
            node._parts.append(c)
        self._nodes.append(node)
        return node

    def _update(self, dt):
        parts = [c for n in list(self._nodes) if n.active and not n._dead for c in n._parts]
        for c in sorted(parts, key=lambda c: c.execution_order):
            if not c._started:
                c._started = True
                c.start()
            c.update(dt)
        self._nodes[:] = [n for n in self._nodes if not n._dead]


class Pointer:
    __slots__ = ("id", "x", "y")

    def __init__(self, i, x, y):
        self.id, self.x, self.y = i, x, y


class Input:
    PADS = {"a": 0, "b": 1, "x": 2, "y": 3, "l1": 4, "r1": 5, "l2": 6, "r2": 7, "start": 9}

    def __init__(self):
        self.pointers, self.claimed, self.keys, self.keys_pressed, self.taps = {}, set(), set(), set(), []
        self._queue, self._pressed, self._buttons, self._down, self._stick = [], [], set(), set(), [0.0, 0.0]

    def feed_touch(self, action, pointer_id, x, y): self._queue.append(("touch", action, pointer_id, x, y))
    def feed_key(self, key, down): self._queue.append(("key", key, down))
    def feed_gamepad_button(self, pad, button, value): self._queue.append(("pad", button, value))
    def feed_gamepad_axis(self, pad, axis, value): self._queue.append(("axis", axis, value))
    def pressed_pointers(self): return list(self._pressed)
    def get_button_down(self, button, pad=None): return self.PADS[button] in self._down

    def get_axis(self, name):
        plus, minus, i = {"horizontal": (("d", "arrowright"), ("a", "arrowleft"), 0), "vertical": (("w", "arrowup"), ("s", "arrowdown"), 1)}[name]
        keys = any(k in self.keys for k in plus) - any(k in self.keys for k in minus)
        return max((float(keys), self._stick[i]), key=abs)

    def begin_frame(self):
        self._pressed, self.keys_pressed, self._down = [], set(), set()
        queue, self._queue = self._queue, []
        for item in queue:
            if item[0] == "touch":
                _, action, i, x, y = item
                if action == 0:
                    self.pointers[i] = Pointer(i, x, y)
                    self._pressed.append(self.pointers[i])
                elif action == 1 and i in self.pointers:
                    self.pointers[i].x, self.pointers[i].y = x, y
                else:
                    self.pointers.pop(i, None)
            elif item[0] == "key":
                if item[2]:
                    self.keys.add(item[1])
                    self.keys_pressed.add(item[1])
                else:
                    self.keys.discard(item[1])
            elif item[0] == "pad":
                if item[2] > .5:
                    self._buttons.add(item[1])
                    self._down.add(item[1])
                else:
                    self._buttons.discard(item[1])
            else:
                self._stick[item[1]] = item[2]


class Actions:
    def __init__(self, input_):
        self._input, self._maps = input_, {}

    def create_map(self, name):
        self._maps[name] = ActionMap()
        return self._maps[name]

    def pressed(self, name):
        for spec in next(m._items[name] for m in self._maps.values() if name in m._items):
            source, key = spec.split(":")
            if key in self._input.keys_pressed:
                return True
        return False


class ActionMap:
    def __init__(self):
        self._items = {}

    def add(self, name, type="button", bindings=(), threshold=.5):
        for b in bindings:
            # The docs show "gamepad:a", but the real engine raises GfxError for it.
            assert b.split(":")[0] == "key", f"unknown binding kind in {b!r}"
        self._items[name] = bindings


class BitmapFont:
    _default = None

    @classmethod
    def default(cls):
        cls._default = cls._default or cls()
        return cls._default

    @functools.lru_cache(None)
    def measure(self, text, size):
        from PIL import ImageFont
        return ImageFont.truetype(FONT, 100).getlength(text) * size / 100, size * 1.2

    def wrap(self, text, size, max_width): return text


@strict("default_font", "pixel_snap")
class SpriteBatch:
    def __init__(self):
        self.default_font, self.pixel_snap, self._ops = None, True, []

    @staticmethod
    def _check(*values):
        assert all(isinstance(v, (int, float)) and v == v for v in values), values

    def draw(self, tex, x, y, w, h, color=(1.0, 1.0, 1.0, 1.0), uv=(0.0, 0.0, 1.0, 1.0), rotation=0.0, pivot=(.5, .5)):
        self._check(x, y, w, h, *color, *uv)
        assert w >= 0 and h >= 0 and len(color) == 4
        self._ops.append(("d", x, y, w, h, color, uv))

    def rect(self, x, y, w, h, color=(1.0, 1.0, 1.0, 1.0)):
        self._check(x, y, w, h, *color)
        self._ops.append(("r", x, y, w, h, color))

    def border(self, x, y, w, h, thickness, color):
        self._check(x, y, w, h, thickness, *color)
        self._ops.append(("b", x, y, w, h, thickness, color))

    def text(self, font, text, x, y, size=18.0, color=(1.0, 1.0, 1.0, 1.0), align="left", shadow=None, rotation=0.0, pivot=None):
        assert isinstance(text, str) and align in ("left", "center", "right")
        self._check(x, y, size, *color)
        self._ops.append(("t", text, x, y, size, color, align, shadow))


class UI:
    def __init__(self):
        self.batch, self.scale = SpriteBatch(), 1.0

    def label(self, text, x, y, size=18.0, color=None, align="left", shadow=True):
        self.batch.text(None, text, x, y, size, align=align)


class Assets:
    def __init__(self, root):
        self._root, self._paths = root, []

    def texture(self, path, mipmaps=True, filter="linear", wrap="repeat"):
        assert os.path.exists(os.path.join(self._root, path)), f"missing file {path}"
        t = TextureAsset(path)
        self._paths.append(path)
        return t

    def ready(self, renderer=None): return True
    def progress(self, renderer=None): return 1.0


class Audio:
    def __init__(self):
        self.attached, self.muted = None, False

    def attach(self, device): self.attached = device
    def set_muted(self, muted): self.muted = muted


class AudioClip:
    @staticmethod
    def from_samples(samples, rate=22050, channels=1, name="clip", stream=False):
        assert max(map(abs, samples)) <= 1.0, name
        clip = AudioClip()
        clip.name = name
        return clip


class AudioSource(Component):
    played = []

    def play_one_shot(self, clip, volume=1.0):
        AudioSource.played.append(clip.name)


class Haptics:
    __slots__ = ("enabled", "log")

    def __init__(self):
        self.enabled, self.log = True, []

    def _buzz(self, name):
        self.log.append(name)
        return True

    def light(self): return self._buzz("light")
    def medium(self): return self._buzz("medium")
    def selection(self): return self._buzz("selection")
    def success(self): return self._buzz("success")
    def warning(self): return self._buzz("warning")


class QualitySettings:
    LEVELS = ("low", "medium", "high", "ultra")

    def __init__(self, level="high"):
        assert level in self.LEVELS
        self.level = level

    @staticmethod
    def auto(engine=None, mobile=True): return QualitySettings("medium")

    def step(self, delta):
        i = self.LEVELS.index(self.level) + delta
        self.level = self.LEVELS[max(0, min(3, i))]
        return self

    def apply(self, engine): engine._quality = self.level


class Time:
    def __init__(self):
        self.fps, self.delta_time, self.unscaled_delta_time, self.time, self.frame_count = 60.0, 0.0, 0.0, 0.0, 0


class Engine:
    def __init__(self, root):
        self.input, self.time, self.ui, self.haptics, self.audio = Input(), Time(), UI(), Haptics(), Audio()
        self.actions, self.assets, self.scene, self.renderer = Actions(self.input), Assets(root), Scene(self), object()
        self.width = self.height = 0


class EngineWindow:
    def __init__(self, canvas, setup=None, root="", **engine_kwargs):
        self._engine, canvas.window = Engine(root), self

    def on_pause(self): pass
    def on_destroy(self, gfx): pass

    def boot(self, width, height):
        self._engine.width, self._engine.height = width, height
        self.setup(self._engine)

    def frame(self, dt=1 / 60):
        e = self._engine
        e.time.delta_time, e.time.unscaled_delta_time = min(dt, .1), dt
        e.time.time += dt
        e.input.begin_frame()
        e.scene._update(min(dt, .1))
        e.ui.batch._ops.clear()
        self.on_gui(e)
