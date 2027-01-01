"""The game window: input, player actions, saving, and graphics quality."""
import json
import time
import traceback

from components.extras.engine3d import BitmapFont, Component, EngineWindow, QualitySettings
from runtime.DataLoader import DataLoader
from runtime.DataStore import DataStore

from farm.hud import Hud
from farm.rules import Farm
from farm.sounds import Sounds
from farm.world import World, plot_position

SAVE_KEY = "maplehollow_farm"
SETTINGS_KEY = "maplehollow_settings"
SAVE_EVERY = 3.0
SYNC_EVERY = 0.2
LOAD_PATIENCE = 4.0
READY_PATIENCE = 8.0
SAVE_PATIENCE = 20.0
DRAG_START = 10.0
SLOW_FPS = 45
QUALITIES = ("auto", "low", "medium", "high")


class Loop(Component):
    """Runs the game before each frame is drawn."""

    def __init__(self, game):
        super().__init__()
        self.game = game

    def update(self, dt):
        self.game.guard(self.game.tick, self.engine.time.unscaled_delta_time)


class FarmWindow(EngineWindow):
    def __init__(self, canvas, root):
        self.app_root = root
        self.app_canvas = canvas
        self.farm = None
        self.sounds = None
        self.hud = None
        self.error = ""
        super().__init__(canvas, root=root)

    # Start

    def setup(self, e):
        self.e = e
        self.error = ""
        self.playing = False
        self.guard(self._build, e)

    def guard(self, step, *args):
        """Runs one step. A failure is printed and shown, never left as a frozen screen."""
        if self.error:
            return
        try:
            step(*args)
        except Exception as problem:
            traceback.print_exc()
            calls = traceback.extract_tb(problem.__traceback__)
            place = ([c for c in calls if "/farm/" in c.filename] or calls)[-1]
            self.error = f"{type(problem).__name__}: {problem}\n{place.filename.split('/')[-1]} line {place.lineno}"

    def _build(self, e):
        self.now = self.load_start = time.time()
        self.balance = DataLoader.load_json(self.app_root, "balance")
        pack_index = DataLoader.load_json(self.app_root, "pack")
        if self.farm is None:
            self.farm = Farm(self.balance, self.now)
            self.settings = {"sound": True, "vibrate": True, "quality": "auto"}
            self.answers = {}
            self.saved_revision = self.farm.revision
            DataStore.get(SAVE_KEY, lambda value: self.answers.__setitem__(SAVE_KEY, value))
            DataStore.get(SETTINGS_KEY, lambda value: self.answers.__setitem__(SETTINGS_KEY, value))
            self.may_save = False
        self.seed, self.seed_drag = "wheat", None
        self.nav, self.focus, self.cursor = False, None, ("plot", 0)
        self.nav_last, self.nav_wait = (0, 0), 0.0
        self.touches, self.pinch = {}, None
        self.sync_wait = self.save_wait = self.slow = 0.0
        self.world = World(e, self.app_root, pack_index)
        self.world.build()
        self.world.sync(self.farm, self.now)
        self.sounds = Sounds(e, self.app_canvas)
        self.hud = Hud(e, self)
        self._apply_settings()
        keys = e.actions.create_map("farm")
        keys.add("act", "button", ["key:space", "gamepad:a"])
        keys.add("act2", "button", ["key:enter"])
        keys.add("back", "button", ["key:escape", "gamepad:b"])
        keys.add("prev", "button", ["key:q", "gamepad:l1"])
        keys.add("next", "button", ["key:e", "gamepad:r1"])
        keys.add("orders", "button", ["key:o", "gamepad:y"])
        keys.add("barn", "button", ["key:b", "gamepad:x"])
        keys.add("settings", "button", ["key:p", "gamepad:start"])
        keys.add("closer", "button", ["key:z", "gamepad:r2"])
        keys.add("farther", "button", ["key:x", "gamepad:l2"])
        e.scene.create("loop", None, (0.0, 0.0, 0.0), Loop(self))

    def _load_answers(self):
        """Applies saved data once it arrives, whatever order it comes in."""
        if SETTINGS_KEY in self.answers:
            try:
                saved = json.loads(self.answers.pop(SETTINGS_KEY) or "{}")
            except (TypeError, ValueError):
                saved = {}
            if isinstance(saved, dict):
                for key in ("sound", "vibrate"):
                    self.settings[key] = saved.get(key, True) is not False
                if saved.get("quality") in QUALITIES:
                    self.settings["quality"] = saved["quality"]
                self._apply_settings()
        if SAVE_KEY in self.answers:
            text = self.answers.pop(SAVE_KEY)
            if isinstance(text, str) and text and self.farm.loads(text, self.now):
                self.saved_revision = self.farm.revision
                self.world.sync(self.farm, self.now)
            self.may_save = True

    # Frame

    def tick(self, dt):
        self.now = time.time()
        if self.answers:
            self._load_answers()
        if not self.may_save:
            self.may_save = self.now - self.load_start > SAVE_PATIENCE
        if not self.playing:
            return
        self._touch()
        self._keys(dt)
        self.sync_wait -= dt
        if self.farm.events or self.sync_wait <= 0:
            self._events()
            self.world.sync(self.farm, self.now)
            self.sync_wait = SYNC_EVERY
        self.world.update(dt)
        self.save_wait -= dt
        if self.save_wait <= 0:
            self.save()
            self.save_wait = SAVE_EVERY
        self._watch_speed(dt)

    def on_gui(self, e):
        self.guard(self._draw, e)
        if self.error:
            e.ui.batch.rect(0, 0, e.width, e.height, (.42, .68, .30, 1.0))
            e.ui.label("Maple Hollow stopped", 16, 60, 24)
            e.ui.label(BitmapFont.default().wrap(self.error, 15.0, e.width - 32), 16, 100, 15.0)

    def _draw(self, e):
        if self.playing:
            self.hud.draw(e.time.unscaled_delta_time, self.now)
            return
        waited = time.time() - self.load_start
        made = self.sounds.prepare()
        drawn = e.assets.ready(e.renderer) or waited > READY_PATIENCE
        known = self.may_save or waited > LOAD_PATIENCE
        self.playing = made and drawn and known
        missing = [name for name, done in (("sounds", made), ("graphics", drawn), ("saved farm", known)) if not done]
        self.hud.loading(e.assets.progress(e.renderer), "Loading " + ", ".join(missing) if missing and waited > 2.0 else "")

    def _watch_speed(self, dt):
        if self.settings["quality"] != "auto":
            return
        self.slow = self.slow + dt if self.e.time.fps < SLOW_FPS else 0.0
        if self.slow > 3.0:
            self.quality.step(-1).apply(self.e)
            self.slow = 0.0

    # Saving

    def save(self):
        if self.farm and self.may_save and self.farm.revision != self.saved_revision:
            self.saved_revision = self.farm.revision
            DataStore.set(SAVE_KEY, self.farm.dumps(), lambda result: None)

    def on_pause(self):
        super().on_pause()
        self.save()

    def on_destroy(self, gfx):
        super().on_destroy(gfx)
        self.save()
        if self.sounds:
            self.sounds.close()
            self.sounds = None

    # Settings

    def _apply_settings(self):
        e, level = self.e, self.settings["quality"]
        self.quality = QualitySettings.auto(e, mobile=True) if level == "auto" else QualitySettings(level)
        self.quality.apply(e)
        e.haptics.enabled = self.settings["vibrate"]
        e.audio.set_muted(not self.settings["sound"])

    def _keep_settings(self):
        self._apply_settings()
        DataStore.set(SETTINGS_KEY, json.dumps(self.settings), lambda result: None)

    def toggle(self, key):
        self.settings[key] = not self.settings[key]
        self._keep_settings()

    def set_quality(self, level):
        self.settings["quality"] = level
        self.slow = 0.0
        self._keep_settings()

    def new_farm(self):
        revision = self.farm.revision
        self.farm = Farm(self.balance, self.now)
        self.farm.revision = revision + 1
        self.seed = "wheat"
        self.world.sync(self.farm, self.now)
        self.hud.close()

    # Touch

    def _touch(self):
        inp = self.e.input
        for p in inp.pressed_pointers():
            if p.id not in inp.claimed:
                self.nav, self.focus = False, None
                self._press(p)
        for pid in list(self.touches):
            touch, p = self.touches[pid], inp.pointers.get(pid)
            if p is None:
                del self.touches[pid]
                self._release(touch)
            else:
                self._drag(touch, p.x, p.y)
        self._pinch()

    def _press(self, p):
        touch = {"x": p.x, "y": p.y, "x0": p.x, "y0": p.y, "mode": "ground", "moved": False, "zone": None}
        others = [t for t in self.touches.values() if not t["moved"] or t["mode"] == "ground"]
        self.touches[p.id] = touch
        if others and not self.hud.panel:
            # A second finger always means pinch, wherever the fingers landed.
            for other in others:
                other["mode"] = "ground"
            return
        for zone in reversed(self.hud.zones):
            if zone[0] <= p.x <= zone[0] + zone[2] and zone[1] <= p.y <= zone[1] + zone[3]:
                touch["mode"], touch["zone"] = "ui", zone
                if zone[4] == self.pick_seed and self.pick_seed(zone[5][0]):
                    touch["mode"] = "seed"
                return
        index = self.world.plot_at(p.x, p.y, len(self.farm.plots) - 1)
        if index is None:
            return
        progress = self.farm.progress(index, self.now)
        if progress is not None and progress >= 1.0:
            touch["mode"] = "harvest"
        elif progress is None and self.hud.tray:
            touch["mode"] = "sow"

    def _drag(self, touch, x, y):
        dx, dy = x - touch["x"], y - touch["y"]
        if not touch["moved"]:
            limit = DRAG_START * self.hud.s
            touch["moved"] = abs(x - touch["x0"]) + abs(y - touch["y0"]) > limit
            if not touch["moved"]:
                return
        mode = touch["mode"]
        if mode == "ground":
            if len(self.touches) == 1:
                self.world.pan_pixels(dx, dy)
        elif mode in ("harvest", "sow", "seed"):
            steps = 1 + int(max(abs(dx), abs(dy)) / (18 * self.hud.s))
            for i in range(1, steps + 1):
                self._sweep(mode, touch["x"] + dx * i / steps, touch["y"] + dy * i / steps)
            self.seed_drag = (x, y) if mode == "seed" else None
        touch["x"], touch["y"] = x, y

    def _sweep(self, mode, x, y):
        index = self.world.plot_at(x, y, len(self.farm.plots) - 1)
        if index is None:
            return
        progress = self.farm.progress(index, self.now)
        if mode == "harvest":
            if progress is not None and progress >= 1.0:
                self.harvest(index)
        elif progress is None:
            self.plant(index)

    def _release(self, touch):
        self.seed_drag = None
        if touch["mode"] == "ui":
            zone = touch["zone"]
            if zone[4] and zone[4] != self.pick_seed and zone[0] <= touch["x"] <= zone[0] + zone[2] and zone[1] <= touch["y"] <= zone[1] + zone[3]:
                self._run(zone)
        elif touch["mode"] in ("harvest", "sow"):
            self._sweep(touch["mode"], touch["x0"], touch["y0"])
        elif touch["mode"] == "ground" and not touch["moved"]:
            spot = self.world.spot_at(touch["x"], touch["y"], len(self.farm.plots))
            if spot:
                self.tap_spot(spot)
            else:
                self.close_tray()

    def _pinch(self):
        fingers = [t for t in self.touches.values() if t["mode"] == "ground"]
        if len(fingers) != 2:
            self.pinch = None
            return
        a, b = fingers
        a["moved"] = b["moved"] = True
        gap = max(20.0, ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** .5)
        mid = ((a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2)
        if self.pinch:
            old_gap, old_mid = self.pinch
            self.world.zoom_by(old_gap / gap)
            self.world.pan_pixels(mid[0] - old_mid[0], mid[1] - old_mid[1])
        self.pinch = (gap, mid)

    def _run(self, zone):
        self.sounds.play("tap")
        self.e.haptics.selection()
        zone[4](*zone[5])

    # Keyboard and controller

    def _step(self, dt):
        """One direction step per press, repeating while held."""
        x, y = self.e.input.get_axis("horizontal"), self.e.input.get_axis("vertical")
        step = ((x > .5) - (x < -.5), (y < -.5) - (y > .5))
        if step != self.nav_last:
            self.nav_last, self.nav_wait = step, .35
            return step
        self.nav_wait -= dt
        if step == (0, 0) or self.nav_wait > 0:
            return 0, 0
        self.nav_wait = .14
        return step

    @staticmethod
    def _toward(here, step, places):
        """Key of the closest place in a direction. `places` is [(key, x, y)]."""
        best, best_cost = None, float("inf")
        for key, x, y in places:
            dx, dy = x - here[0], y - here[1]
            ahead = dx * step[0] + dy * step[1]
            aside = abs(dx * step[1] - dy * step[0])
            if ahead > 4 and ahead + aside * 2 < best_cost:
                best, best_cost = key, ahead + aside * 2
        return best

    def _keys(self, dt):
        a, hud, farm = self.e.actions, self.hud, self.farm
        step = self._step(dt)
        act = a.pressed("act") or a.pressed("act2")
        if step != (0, 0) or act:
            self.nav = True
        if a.pressed("back"):
            if hud.panel:
                hud.close()
            else:
                self.close_tray()
        for name in ("orders", "barn", "settings"):
            if a.pressed(name):
                self.nav = True
                hud.close() if hud.panel == name else hud.open(name)
        if a.pressed("closer"):
            self.world.zoom_by(.85)
        if a.pressed("farther"):
            self.world.zoom_by(1.18)
        if a.pressed("prev") or a.pressed("next"):
            crops = farm.unlocked_crops()
            at = crops.index(self.seed) if self.seed in crops else 0
            self.seed = crops[(at + (1 if a.pressed("next") else -1)) % len(crops)]
            if not hud.panel:
                hud.tray = True
        if hud.panel:
            self._panel_keys(step, act)
        elif step != (0, 0):
            places = [(spot, *self.world.pixel(spot)) for spot in self.world.spots(farm) if spot != self.cursor]
            spot = self._toward(self.world.pixel(self.cursor), step, places)
            if spot:
                self.cursor = spot
                x, _, z = self.world.anchor(spot)
                self.world.look(x, z)
        elif act:
            self.tap_spot(self.cursor)

    def _panel_keys(self, step, act):
        zones = self.hud.zones
        places = [(i, z[0] + z[2] / 2, z[1] + z[3] / 2) for i, z in enumerate(zones) if z[6]]
        if not self.nav or not places:
            return
        if self.focus not in [p[0] for p in places]:
            self.focus = places[min(1, len(places) - 1)][0]
        elif step != (0, 0):
            z = zones[self.focus]
            found = self._toward((z[0] + z[2] / 2, z[1] + z[3] / 2), step, places)
            self.focus = self.focus if found is None else found
        elif act:
            self._run(zones[self.focus])

    # Player actions

    def _no(self, text):
        self.hud.say(text, True)
        self.sounds.play("error")
        self.e.haptics.warning()

    def _short_of_coins(self):
        self._no("Not enough coins")

    def tap_spot(self, spot):
        farm, hud, kind = self.farm, self.hud, spot[0]
        if kind == "plot":
            i = spot[1]
            if i >= len(farm.plots):
                hud.open("plot")
            elif farm.plots[i] is None:
                if hud.tray:
                    self.plant(i)
                else:
                    hud.tray = True
                    self.sounds.play("tap")
                    if not hud.tall:
                        self.world.look(3.4, 3.4)
            elif farm.progress(i, self.now) >= 1.0:
                self.harvest(i)
            else:
                hud.info, hud.info_time = i, 3.0
        elif kind == "barn":
            hud.open("barn")
        elif kind == "truck":
            hud.open("orders", spot[1])
        elif kind == "train":
            state = farm.train_state(self.now)
            if state == "waiting":
                hud.open("train")
                self.world.look(.8, -13.0)
            elif state == "away":
                hud.say("The train returns soon")
            else:
                hud.say(f"The train opens at level {farm.cfg['train']['level']}")
        else:
            self._tap_pen(spot[1])

    def _tap_pen(self, kind):
        farm, a = self.farm, self.farm.animals[kind]
        state = farm.pen_state(kind, self.now)
        if state == "locked":
            self.hud.say(f"{a['label']} open at level {a['level']}")
        elif state == "buy":
            self.hud.open("pen", kind)
        elif state == "working":
            left = int(farm.pen_seconds_left(kind, self.now)) + 1
            self.hud.say(f"{farm.label(a['good'])} ready in {left // 60}m {left % 60:02d}s" if left >= 60 else f"{farm.label(a['good'])} ready in {left}s")
        elif state == "hungry":
            if farm.feed(kind, self.now) == "feed":
                self._no(f"Needs {a['feed_qty']} {farm.label(a['feed']).lower()} to feed them")
        elif farm.collect(kind, self.now) == "full":
            self._no("The barn is full. Sell or add space")

    def pick_seed(self, name):
        """Selects a crop. Returns False when it is still locked."""
        crop = self.farm.crops[name]
        if crop["level"] > self.farm.level:
            self._no(f"{crop['label']} opens at level {crop['level']}")
            return False
        self.seed = name
        self.e.haptics.selection()
        return True

    def close_tray(self):
        self.hud.tray = False
        self.seed_drag = None

    def plant(self, index):
        result = self.farm.plant(index, self.seed, self.now)
        if result == "ok":
            self.sounds.play("plant")
            self.e.haptics.light()
            self.sync_wait = 0.0
        elif result == "coins" and self.hud.toast_time <= 0:
            self._short_of_coins()

    def harvest(self, index):
        if self.farm.harvest(index, self.now) == "full" and self.hud.toast_time <= 0:
            self._no("The barn is full. Sell or add space")

    def deliver(self, slot):
        if self.farm.deliver(slot, self.now) == "goods":
            self._no("You need more goods for this order")

    def dismiss(self, slot):
        self.farm.dismiss(slot, self.now)

    def sell(self, good, qty):
        self.farm.sell(good, qty)

    def upgrade_barn(self):
        if self.farm.upgrade_barn() == "coins":
            self._short_of_coins()

    def buy_plot(self):
        if self.farm.buy_plot() == "coins":
            self._short_of_coins()
        else:
            self.hud.close()

    def buy_pen(self, kind):
        if self.farm.buy_pen(kind) == "coins":
            self._short_of_coins()
        else:
            self.hud.close()

    def load_wagon(self, index):
        if self.farm.load_wagon(index, self.now) == "goods":
            self._no("You need more goods for this wagon")

    def skip_train(self):
        self.farm.send_train_away(self.now)
        self.hud.close()

    def _events(self):
        """Turns rule events into sound, vibration and motion."""
        world, hud, sounds, haptics = self.world, self.hud, self.sounds, self.e.haptics
        for event in self.farm.take_events():
            kind = event[0]
            if kind == "harvest":
                x, z = plot_position(event[1])
                hud.fly(event[2], world.screen(x, .6, z), min(3, event[3]))
                sounds.play("harvest")
                haptics.light()
            elif kind == "collect":
                hud.fly(event[2], world.screen(*world.anchor(("pen", event[1]))), 3)
                sounds.play("harvest")
                haptics.light()
            elif kind == "level":
                hud.open("level", (event[1], event[2]))
                sounds.play("level")
                haptics.success()
            elif kind == "delivered":
                world.load_truck(event[1])
                hud.close()
                hud.say(f"Order sent! +{event[2]} coins")
                sounds.play("coins")
                haptics.success()
            elif kind == "train":
                hud.close()
                hud.say(f"Train full! +{event[1]} coins")
                sounds.play("train")
                haptics.success()
            elif kind in ("sold", "train_skipped"):
                sounds.play("coins")
            elif kind in ("fed", "wagon"):
                sounds.play("feed")
                haptics.light()
            elif kind in ("plot", "pen", "barn"):
                sounds.play("coins")
                haptics.medium()
