"""Everything drawn on top of the farm.

The HUD is redrawn every frame from one texture atlas. While drawing, it records
tappable zones. The game tests touches against the zones of the last frame.
"""
import math

from components.extras.engine3d import BitmapFont

ATLAS = "res/ui/icons.png"
GRID = 5
CELLS = ("wheat", "corn", "carrot", "strawberry", "tomato", "pumpkin", "egg", "milk", "wool", "coin", "star", "truck",
         "train", "sickle", "barn", "shovel", "round", "circle", "gear", "lock", "clock", "check", "ring", "tail")
UV = {n: ((i % GRID + .02) / GRID, (i // GRID + .02) / GRID, (i % GRID + .98) / GRID, (i // GRID + .98) / GRID)
      for i, n in enumerate(CELLS)}

CREAM, WHITE = (1.0, .965, .88, 1.0), (1.0, 1.0, 1.0, 1.0)
EDGE, INK, SOFT = (.72, .50, .30, 1.0), (.30, .19, .11, 1.0), (.49, .36, .24, 1.0)
GREEN, GREEN_EDGE = (.27, .60, .19, 1.0), (.18, .43, .12, 1.0)
AMBER, AMBER_EDGE = (.98, .76, .27, 1.0), (.78, .52, .12, 1.0)
GREY, GREY_EDGE = (.88, .83, .74, 1.0), (.73, .65, .54, 1.0)
RED, SLOT = (.77, .23, .17, 1.0), (.95, .88, .74, 1.0)
SHADE, DARK = (.10, .07, .03, .5), (.17, .11, .06, .82)
FOCUS = (.10, .45, .95, 1.0)


def clock(seconds):
    s = int(math.ceil(seconds))
    return f"{s}s" if s < 60 else f"{s // 60}m {s % 60:02d}s"


def short(n):
    return str(n) if n < 10000 else f"{n / 1000:.1f}k"


class Hud:
    def __init__(self, engine, game):
        self.e, self.g = engine, game
        self.atlas = engine.assets.texture(ATLAS, mipmaps=True, wrap="clamp")
        batch = engine.ui.batch
        self.font = batch.default_font or BitmapFont.default()
        batch.default_font = self.font
        self.batch = batch
        self.sizes = {}
        self.zones = []
        self.panel = None
        self.tray = False
        self.good = None
        self.armed = False
        self.flying = []
        self.toast_text, self.toast_time, self.toast_bad = "", 0.0, False
        self.info, self.info_time = None, 0.0
        self.t = 0.0
        self.s = 1.0

    # Drawing helpers. Positions and sizes are pixels; `s` converts design units.

    def image(self, name, x, y, size, color=WHITE):
        self.batch.draw(self.atlas, x, y, size, size, color, UV[name])

    def box(self, x, y, w, h, color, radius):
        """Rounded box, cut in nine from the `round` cell."""
        r = min(radius, w / 2, h / 2)
        u0, v0, u1, v1 = UV["round"]
        um, vm = (u0 + u1) / 2, (v0 + v1) / 2
        draw, tex = self.batch.draw, self.atlas
        xs = ((x, r, u0, um), (x + r, w - 2 * r, um, um), (x + w - r, r, um, u1))
        for yy, hh, va, vb in ((y, r, v0, vm), (y + r, h - 2 * r, vm, vm), (y + h - r, r, vm, v1)):
            if hh > 0:
                for xx, ww, ua, ub in xs:
                    if ww > 0:
                        draw(tex, xx, yy, ww, hh, color, (ua, va, ub, vb))

    def card(self, x, y, w, h, fill=CREAM, edge=EDGE, radius=14, line=2.5):
        s = self.s
        self.box(x, y + 2 * s, w, h, (0.0, 0.0, 0.0, .22), radius * s)
        self.box(x, y, w, h, edge, radius * s)
        self.box(x + line * s, y + line * s, w - 2 * line * s, h - 2 * line * s, fill, (radius - line) * s)

    def measure(self, text, size):
        key = (text, size)
        if key not in self.sizes:
            if len(self.sizes) > 600:
                self.sizes.clear()
            self.sizes[key] = self.font.measure(text, size)
        return self.sizes[key]

    def text(self, text, x, y, size, color=INK, align="left", width=0.0, shadow=None):
        """Text centred on y. `size` is in design units and shrinks to fit `width` pixels."""
        px = size * self.s
        w, h = self.measure(text, px)
        if width and w > width:
            px *= width / w
            h *= width / w
        self.batch.text(self.font, text, x, y - h / 2, px, color, align, shadow)

    def zone(self, x, y, w, h, action, *args, focus=True):
        self.zones.append((x, y, w, h, action, args, focus))
        if focus and self.g.nav and self.g.focus == len(self.zones) - 1:
            s = self.s
            for grow, color in ((5 * s, WHITE), (3 * s, FOCUS)):
                self.batch.border(x - grow, y - grow, w + 2 * grow, h + 2 * grow, 3 * s, color)

    def button(self, label, x, y, w, h, action, *args, kind="green", size=15, icon=None):
        fill, edge, ink = {"green": (GREEN, GREEN_EDGE, WHITE), "amber": (AMBER, AMBER_EDGE, INK),
                           "plain": (CREAM, EDGE, INK), "off": (GREY, GREY_EDGE, SOFT)}[kind]
        self.card(x, y, w, h, fill, edge, 11, 2)
        pad = h * .72 if icon else 0
        if icon:
            tw = min(self.measure(label, size * self.s)[0], w - pad - 14 * self.s)
            left = x + (w - tw - pad) / 2
            self.image(icon, left, y + h * .16, h * .68)
            self.text(label, left + pad, y + h / 2, size, ink, width=w - pad - 14 * self.s)
        else:
            self.text(label, x + w / 2, y + h / 2, size, ink, "center", w - 12 * self.s)
        self.zone(x, y, w, h, action, *args)

    def bar(self, x, y, w, h, value, color):
        self.box(x, y, w, h, (.80, .70, .55, 1.0), h / 2)
        if value > .01:
            self.box(x, y, max(h, w * min(1.0, value)), h, color, h / 2)

    # Requests from the game

    def say(self, text, bad=False):
        self.toast_text, self.toast_time, self.toast_bad = text, 2.6, bad

    def open(self, name, arg=None):
        self.panel, self.panel_arg, self.armed = name, arg, False
        self.tray = False
        self.g.focus = None

    def close(self):
        self.panel = None
        self.g.focus = None

    def fly(self, icon, start, count=1):
        if start and len(self.flying) < 24:
            for i in range(count):
                self.flying.append([icon, start[0], start[1], -.09 * i])

    # Frame

    def resize(self):
        w, h = self.e.width, self.e.height
        self.w, self.h, self.tall = w, h, h >= w
        self.s = max(.5, min(min(w, h) / 390.0, max(w, h) / 700.0))
        self.top = (50 if self.tall else 10) * self.s

    def draw(self, dt, now):
        self.t += dt
        self.zones.clear()
        self.resize()
        farm = self.g.farm
        self._bubbles(farm, now)
        self._plot_info(farm, now, dt)
        self._status(farm)
        if self.tray:
            self._tray(farm)
        else:
            self._dock(farm, now)
        self._fly(dt)
        if self.g.nav and not self.panel:
            self._cursor()
        if self.panel:
            self.batch.rect(0, 0, self.w, self.h, SHADE)
            self.zone(0, 0, self.w, self.h, self.close, focus=False)
            getattr(self, "_panel_" + self.panel)(farm, now)
        self._toast(dt)

    def loading(self, value, note=""):
        self.resize()
        s, w, h = self.s, self.w, self.h
        self.batch.rect(0, 0, w, h, (.42, .68, .30, 1.0))
        self.text("Maple Hollow", w / 2, h * .42, 40, WHITE, "center", w * .9, (0.0, 0.0, 0.0, .3))
        bw = min(w * .7, 300 * s)
        self.batch.rect((w - bw) / 2, h * .54, bw, 12 * s, (.20, .38, .13, 1.0))
        self.batch.rect((w - bw) / 2, h * .54, bw * max(0.0, min(1.0, value)), 12 * s, (1.0, .85, .35, 1.0))
        if note:
            self.text(note, w / 2, h * .54 + 32 * s, 14, WHITE, "center", w * .9)

    # World labels

    def _bubble(self, spot, color, width, action, *args):
        """Opens a bubble above a spot and returns its top left corner, or None."""
        p = self.g.world.screen(*self.g.world.anchor(spot))
        if p is None:
            return None
        s = self.s
        h = 32 * s
        x, y = p[0] - width / 2, p[1] - h - 9 * s
        self.image("tail", p[0] - 8 * s, y + h - 6 * s, 16 * s, color)
        self.box(x, y, width, h, color, 12 * s)
        self.zone(x, y, width, h, action, *args, focus=False)
        return x, y

    def _bubbles(self, farm, now):
        s, world = self.s, self.g.world
        for slot, truck in enumerate(world.trucks):
            if truck["phase"] != "parked" or not farm.order_ready(slot, now):
                continue
            items = farm.orders[slot]["items"]
            ready = farm.can_fill(items)
            at = self._bubble(("truck", slot), (.80, .95, .66, 1.0) if ready else WHITE, (len(items) * 22 + 10) * s, self.open, "orders", slot)
            if at:
                for i, good in enumerate(items):
                    self.image(good, at[0] + (5 + i * 22) * s, at[1] + 5 * s, 22 * s)
                    if farm.have(good) >= items[good]:
                        self.image("check", at[0] + (15 + i * 22) * s, at[1] + 17 * s, 14 * s)
        for kind, a in farm.animals.items():
            state = farm.pen_state(kind, now)
            tap = self.g.tap_spot, ("pen", kind)
            if state == "ready":
                at = self._bubble(("pen", kind), WHITE, 36 * s, *tap)
                if at:
                    self.image(a["good"], at[0] + 3 * s, at[1] + (1 - abs(math.sin(self.t * 4)) * 3) * s, 30 * s)
            elif state == "hungry":
                enough = farm.have(a["feed"]) >= a["feed_qty"]
                at = self._bubble(("pen", kind), WHITE, 72 * s, *tap)
                if at:
                    self.image(a["feed"], at[0] + 6 * s, at[1] + 5 * s, 22 * s)
                    self.text(f"{farm.have(a['feed'])}/{a['feed_qty']}", at[0] + 48 * s, at[1] + 16 * s, 15, GREEN if enough else RED, "center")
            elif state == "buy":
                label = str(a["cost"])
                at = self._bubble(("pen", kind), AMBER, (len(label) * 10 + 38) * s, *tap)
                if at:
                    self.image("coin", at[0] + 6 * s, at[1] + 5 * s, 22 * s)
                    self.text(label, at[0] + 31 * s, at[1] + 16 * s, 15)
        if world.train_phase == "waiting" and farm.train_state(now) == "waiting":
            at = self._bubble(("train",), WHITE, 36 * s, self.open, "train")
            if at:
                self.image("train", at[0] + 3 * s, at[1] + 1 * s, 30 * s)

    def _plot_info(self, farm, now, dt):
        if self.info is None:
            return
        self.info_time -= dt
        i = self.info
        if self.info_time <= 0 or i >= len(farm.plots) or farm.plots[i] is None or farm.progress(i, now) >= 1.0:
            self.info = None
            return
        p = self.g.world.screen(*self.g.world.anchor(("plot", i)))
        if p is None:
            return
        s, crop = self.s, farm.plots[i]["crop"]
        w, h = 118 * s, 40 * s
        x, y = p[0] - w / 2, p[1] - h - 6 * s
        self.card(x, y, w, h, radius=11)
        self.image(crop, x + 6 * s, y + 6 * s, 28 * s)
        self.text(clock(farm.seconds_left(i, now)), x + 74 * s, y + 13 * s, 14, INK, "center")
        self.bar(x + 39 * s, y + 25 * s, 70 * s, 8 * s, farm.progress(i, now), GREEN)

    def _cursor(self):
        x, y = self.g.world.pixel(self.g.cursor)
        size = (46 + math.sin(self.t * 5) * 4) * self.s
        self.image("ring", x - size / 2, y - size / 2 + 12 * self.s, size, FOCUS)

    # Fixed parts

    def _status(self, farm):
        s, y = self.s, self.top
        x = 12 * s
        self.card(x + 20 * s, y + 5 * s, 126 * s, 28 * s, radius=14)
        need = farm.xp_needed()
        self.bar(x + 44 * s, y + 12 * s, 95 * s, 14 * s, farm.xp / need, AMBER)
        self.text(f"{farm.xp}/{need}", x + 91 * s, y + 19 * s, 12, INK, "center")
        self.image("star", x - 4 * s, y - 5 * s, 48 * s)
        self.text(str(farm.level), x + 20 * s, y + 20 * s, 17, WHITE, "center", 26 * s, (0.0, 0.0, 0.0, .35))
        label = short(farm.coins)
        w = (len(label) * 11 + 54) * s
        cx = self.w - 12 * s - w
        self.card(cx, y + 5 * s, w, 28 * s, radius=14)
        self.image("coin", cx + 2 * s, y + 4 * s, 30 * s)
        self.text(label, cx + w - 12 * s, y + 19 * s, 17, INK, "right")
        hint = "" if self.panel or self.tray else farm.hint(self.g.now)
        if hint:
            hw = min(self.w - 24 * s, self.measure(hint, 15 * s)[0] + 30 * s)
            hy = y + 46 * s if self.tall else y + 4 * s
            self.box((self.w - hw) / 2, hy, hw, 30 * s, DARK, 15 * s)
            self.text(hint, self.w / 2, hy + 15 * s, 15, WHITE, "center", hw - 20 * s)

    def _round(self, icon, x, y, size, action, *args, note="", hot=False):
        s = self.s
        self.card(x, y, size, size, radius=16)
        self.image(icon, x + size * .13, y + size * .08, size * .74)
        if note:
            nw = max(24 * s, self.measure(note, 12 * s)[0] + 12 * s)
            self.box(x + (size - nw) / 2, y + size - 11 * s, nw, 18 * s, RED if hot else INK, 9 * s)
            self.text(note, x + size / 2, y + size - 2 * s, 12, WHITE, "center")
        self.zone(x, y, size, size, action, *args, focus=False)

    def _dock(self, farm, now):
        s, size = self.s, 56 * self.s
        y = self.h - size - 22 * s
        x = 12 * s
        ready = sum(farm.order_ready(i, now) and farm.can_fill(o["items"]) for i, o in enumerate(farm.orders))
        self._round("truck", x, y, size, self.open, "orders", note=str(ready) if ready else "")
        self._round("barn", x + size + 9 * s, y, size, self.open, "barn", note=f"{farm.stored()}/{farm.barn_cap}", hot=farm.space() < 2)
        if farm.train_state(now) != "locked":
            wait = farm.train["at"] - now
            self._round("train", x + 2 * (size + 9 * s), y, size, self.g.tap_spot, ("train",), note=clock(wait) if wait > 0 else "")
        small = 42 * s
        rx = self.w - small - 12 * s
        for i, (sign, factor) in enumerate((("+", .8), ("-", 1.25))):
            by = self.h - 22 * s - small * (2 - i) - 7 * s * (1 - i)
            self.card(rx, by, small, small, radius=13)
            self.text(sign, rx + small / 2, by + small / 2, 26, INK, "center")
            self.zone(rx, by, small, small, self.g.world.zoom_by, factor, focus=False)
        by = self.h - 22 * s - small * 3 - 14 * s
        self.card(rx, by, small, small, radius=13)
        self.image("gear", rx + small * .16, by + small * .16, small * .68, SOFT)
        self.zone(rx, by, small, small, self.open, "settings", focus=False)

    def _tray(self, farm):
        """Seed picker. Drag a seed over plots, or tap a seed and then plots."""
        s, names = self.s, list(farm.crops)
        w = min(self.w - 16 * s, 372 * s)
        cell = (w - 20 * s) / len(names)
        h = 98 * s
        x, y = (self.w - w) / 2, self.h - h - 16 * s
        self.card(x, y, w, h, radius=18)
        self.zone(x, y, w, h, None, focus=False)
        for i, name in enumerate(names):
            c, cx = farm.crops[name], x + 10 * s + i * cell
            locked = c["level"] > farm.level
            if name == self.g.seed:
                self.box(cx + 1 * s, y + 9 * s, cell - 2 * s, h - 18 * s, AMBER, 12 * s)
            size = min(cell - 8 * s, 46 * s)
            self.image(name, cx + (cell - size) / 2, y + 13 * s, size, (.45, .40, .35, .45) if locked else WHITE)
            mid = cx + cell / 2
            if locked:
                self.image("lock", mid - 11 * s, y + 26 * s, 22 * s)
                self.text(f"Lv {c['level']}", mid, y + 70 * s, 13, SOFT, "center")
            else:
                self.text(clock(c["grow"]) if c["grow"] < 60 else f"{c['grow'] // 60}m", mid, y + 68 * s, 13, INK, "center")
                self.text("Free" if not c["cost"] else str(c["cost"]), mid, y + 83 * s, 13, GREEN_EDGE if c["cost"] <= farm.coins else RED, "center")
            self.zone(cx, y, cell, h, self.g.pick_seed, name, focus=False)
        tip = "Drag a seed across the soil"
        tw = self.measure(tip, 14 * s)[0] + 26 * s
        self.box((self.w - tw) / 2, y - 36 * s, tw, 27 * s, DARK, 13 * s)
        self.text(tip, self.w / 2, y - 22.5 * s, 14, WHITE, "center")
        self._x(x + w - 14 * s, y - 14 * s, self.g.close_tray)
        if self.g.seed_drag:
            px, py = self.g.seed_drag
            self.image(self.g.seed, px - 26 * s, py - 52 * s, 52 * s)

    def _x(self, cx, cy, action):
        r = 17 * self.s
        self.image("circle", cx - r, cy - r, 2 * r, WHITE)
        self.image("circle", cx - r * .86, cy - r * .86, r * 1.72, RED)
        self.text("x", cx, cy - 1 * self.s, 18, WHITE, "center")
        self.zone(cx - r * 1.2, cy - r * 1.2, r * 2.4, r * 2.4, action)

    def _fly(self, dt):
        s, keep = self.s, []
        tx, ty = 105 * s, self.h - 50 * s
        for f in self.flying:
            f[3] += dt / .75
            t = max(0.0, f[3])
            if f[3] >= 1.0:
                continue
            keep.append(f)
            k = t * t
            size = (34 - 12 * k) * s
            self.image(f[0], f[1] + (tx - f[1]) * k - size / 2, f[2] + (ty - f[2]) * k - math.sin(t * math.pi) * 60 * s - size / 2, size)
        self.flying = keep

    def _toast(self, dt):
        if self.toast_time <= 0:
            return
        self.toast_time -= dt
        s = self.s
        w = min(self.w - 24 * s, self.measure(self.toast_text, 16 * s)[0] + 34 * s)
        y = self.top + 84 * s if self.tall else self.top + 42 * s
        self.box((self.w - w) / 2, y, w, 34 * s, (.60, .16, .11, .95) if self.toast_bad else DARK, 17 * s)
        self.text(self.toast_text, self.w / 2, y + 17 * s, 16, WHITE, "center", w - 24 * s)

    # Panels

    def _frame(self, title, height, width=350):
        """Draws a centred panel. Returns x, y below the title, and width."""
        self.s *= min(1.0, (self.h - 16 * self.s) / (height * self.s))
        s = self.s
        w = min(self.w - 24 * s, width * s)
        h = height * s
        x, y = (self.w - w) / 2, (self.h - h) / 2
        self.card(x, y, w, h, radius=22, line=4)
        self.zone(x, y, w, h, None, focus=False)
        self.text(title, x + w / 2, y + 27 * s, 23, INK, "center", w - 90 * s)
        self._x(x + w - 25 * s, y + 25 * s, self.close)
        return x, y + 50 * s, w

    def _panel_orders(self, farm, now):
        x, y, w = self._frame("Truck orders", 338)
        s = self.s
        for slot, order in enumerate(farm.orders):
            ry, rh = y + slot * 94 * s, 87 * s
            self.box(x + 12 * s, ry, w - 24 * s, rh, AMBER if slot == self.panel_arg else SLOT, 14 * s)
            self.box(x + 14 * s, ry + 2 * s, w - 28 * s, rh - 4 * s, SLOT, 12 * s)
            left = order["at"] - now
            if left > 0:
                self.image("truck", x + 24 * s, ry + 20 * s, 46 * s)
                self.text(f"Next order in {clock(left)}", x + 84 * s, ry + rh / 2, 16, SOFT)
                continue
            for i, (good, need) in enumerate(order["items"].items()):
                ix, have = x + (22 + i * 57) * s, farm.have(good)
                self.image(good, ix + 5 * s, ry + 6 * s, 38 * s)
                self.text(f"{min(have, 999)}/{need}", ix + 24 * s, ry + 52 * s, 14, GREEN_EDGE if have >= need else RED, "center")
            self.image("coin", x + 22 * s, ry + 62 * s, 19 * s)
            self.text(str(order["coins"]), x + 44 * s, ry + 72 * s, 14)
            self.image("star", x + 84 * s, ry + 62 * s, 19 * s)
            self.text(str(order["xp"]), x + 106 * s, ry + 72 * s, 14)
            bx, bw = x + w - 118 * s, 96 * s
            self.button("Send", bx, ry + 7 * s, bw, 40 * s, self.g.deliver, slot, kind="green" if farm.can_fill(order["items"]) else "off")
            self.button("Skip", bx, ry + 51 * s, bw, 30 * s, self.g.dismiss, slot, kind="plain", size=13)

    def _panel_barn(self, farm, now):
        x, y, w = self._frame("Barn", 402)
        s = self.s
        self.bar(x + 22 * s, y, w - 44 * s, 20 * s, farm.stored() / farm.barn_cap, AMBER)
        self.text(f"{farm.stored()} of {farm.barn_cap} spaces used", x + w / 2, y + 10 * s, 14, INK, "center")
        goods = [g for g in farm.goods if farm.have(g)]
        if self.good not in goods:
            self.good = goods[0] if goods else None
        cell, gy = (w - 24 * s) / 5, y + 30 * s
        for i, good in enumerate(goods):
            cx, cy = x + 12 * s + i % 5 * cell, gy + i // 5 * 76 * s
            self.box(cx + 2 * s, cy, cell - 4 * s, 71 * s, AMBER if good == self.good else SLOT, 11 * s)
            size = min(44 * s, cell - 12 * s)
            self.image(good, cx + (cell - size) / 2, cy + 5 * s, size)
            self.text(str(farm.have(good)), cx + cell / 2, cy + 60 * s, 15, INK, "center")
            self.zone(cx + 2 * s, cy, cell - 4 * s, 71 * s, self.pick_good, good)
        if not goods:
            self.text("Empty. Harvest a crop to fill it.", x + w / 2, gy + 74 * s, 16, SOFT, "center", w - 40 * s)
        by = gy + 160 * s
        if self.good:
            price, have = farm.goods[self.good]["price"], farm.have(self.good)
            self.text(f"{farm.label(self.good)} sells for {price} each", x + w / 2, by + 6 * s, 15, INK, "center")
            half = (w - 34 * s) / 2
            self.button("Sell 1", x + 12 * s, by + 22 * s, half, 42 * s, self.g.sell, self.good, 1, kind="amber")
            self.button(f"Sell all +{short(price * have)}", x + 22 * s + half, by + 22 * s, half, 42 * s, self.g.sell, self.good, have, kind="amber")
        cost = farm.barn_cost()
        self.button(f"Add {farm.cfg['barn']['step']} spaces: {short(cost)}", x + 12 * s, by + 78 * s, w - 24 * s, 46 * s,
                    self.g.upgrade_barn, kind="green" if cost <= farm.coins else "off", icon="coin")
        self.text("Trucks pay more than selling here", x + w / 2, by + 140 * s, 13, SOFT, "center")

    def pick_good(self, good):
        self.good = good

    def _panel_train(self, farm, now):
        if farm.train_state(now) != "waiting":
            self.close()
            return
        x, y, w = self._frame("Train station", 316)
        s = self.s
        coins, xp = farm.train_reward()
        self.text("Fill every wagon for a big reward", x + w / 2, y + 4 * s, 15, SOFT, "center")
        cell = (w - 24 * s) / 3
        for i, wagon in enumerate(farm.train["wagons"]):
            cx, cy = x + 12 * s + i * cell, y + 22 * s
            self.box(cx + 3 * s, cy, cell - 6 * s, 146 * s, (.82, .93, .70, 1.0) if wagon["done"] else SLOT, 14 * s)
            self.image(wagon["good"], cx + cell / 2 - 27 * s, cy + 8 * s, 54 * s)
            have, need = farm.have(wagon["good"]), wagon["qty"]
            if wagon["done"]:
                self.text(str(need), cx + cell / 2, cy + 76 * s, 17, INK, "center")
                self.image("check", cx + cell / 2 - 20 * s, cy + 94 * s, 40 * s)
            else:
                self.text(f"{have}/{need}", cx + cell / 2, cy + 76 * s, 17, GREEN_EDGE if have >= need else RED, "center")
                self.button("Load", cx + 9 * s, cy + 94 * s, cell - 18 * s, 42 * s, self.g.load_wagon, i, kind="green" if have >= need else "off")
        self.image("coin", x + 22 * s, y + 182 * s, 30 * s)
        self.text(str(coins), x + 56 * s, y + 197 * s, 18)
        self.image("star", x + 102 * s, y + 182 * s, 30 * s)
        self.text(str(xp), x + 136 * s, y + 197 * s, 18)
        self.button("Send away", x + w - 142 * s, y + 178 * s, 128 * s, 40 * s, self.g.skip_train, kind="plain", size=14)
        self.text("Loaded goods are paid at market price", x + w / 2, y + 239 * s, 13, SOFT, "center", w - 30 * s)

    def _panel_pen(self, farm, now):
        a = farm.animals[self.panel_arg]
        x, y, w = self._frame(f"Buy {a['label'].lower()}?", 250, 310)
        s = self.s
        for i, (icon, line) in enumerate(((a["feed"], f"{a['feed_qty']} {farm.label(a['feed'])} to feed them"), ("clock", clock(a["time"]) + " to wait"),
                                          (a["good"], f"{a['yield']} {farm.label(a['good'])} each time"))):
            self.image(icon, x + 32 * s, y + (2 + i * 42) * s, 36 * s)
            self.text(line, x + 82 * s, y + (20 + i * 42) * s, 16, INK, width=w - 100 * s)
        self.button(str(a["cost"]), x + 32 * s, y + 138 * s, w - 64 * s, 46 * s, self.g.buy_pen, self.panel_arg,
                    kind="green" if a["cost"] <= farm.coins else "off", size=18, icon="coin")

    def _panel_plot(self, farm, now):
        x, y, w = self._frame("Clear a new plot?", 202, 310)
        s, cost = self.s, farm.plot_cost()
        self.image("shovel", x + w / 2 - 34 * s, y - 2 * s, 68 * s)
        self.button(str(cost), x + 32 * s, y + 88 * s, w - 64 * s, 46 * s, self.g.buy_plot, kind="green" if cost <= farm.coins else "off", size=18, icon="coin")

    def _panel_level(self, farm, now):
        level, bonus = self.panel_arg
        opened = farm.unlocks_at(level)
        x, y, w = self._frame("Level up!", 262 + 24 * len(opened), 310)
        s = self.s
        size = (92 + math.sin(self.t * 4) * 5) * s
        self.image("star", x + w / 2 - size / 2, y + 42 * s - size / 2, size)
        self.text(str(level), x + w / 2, y + 47 * s, 32, WHITE, "center", shadow=(0.0, 0.0, 0.0, .35))
        self.image("coin", x + w / 2 - 34 * s, y + 98 * s, 28 * s)
        self.text(f"+{bonus}", x + w / 2, y + 112 * s, 18)
        if opened:
            self.text("Now open:", x + w / 2, y + 137 * s, 14, SOFT, "center")
        for i, name in enumerate(opened):
            self.text(name, x + w / 2, y + (158 + 24 * i) * s, 18, GREEN_EDGE, "center")
        self.button("Keep farming", x + 32 * s, y + (152 + 24 * len(opened)) * s, w - 64 * s, 46 * s, self.close, size=17)

    def _panel_settings(self, farm, now):
        x, y, w = self._frame("Settings", 324)
        s, g = self.s, self.g
        half = (w - 34 * s) / 2
        for i, (key, label) in enumerate((("sound", "Sound"), ("vibrate", "Vibration"))):
            on = g.settings[key]
            self.button(f"{label}: {'on' if on else 'off'}", x + 12 * s + i * (half + 10 * s), y, half, 42 * s, g.toggle, key, kind="green" if on else "off")
        self.text("Graphics", x + 16 * s, y + 62 * s, 15)
        quarter = (w - 24 * s) / 4
        for i, level in enumerate(("auto", "low", "medium", "high")):
            self.button(level.capitalize(), x + 12 * s + i * quarter + 2 * s, y + 76 * s, quarter - 4 * s, 38 * s, g.set_quality, level,
                        kind="amber" if g.settings["quality"] == level else "plain", size=14)
        for i, line in enumerate(("Drag the ground to look around", "Pinch, or tap + and -, to zoom", "Swipe over ripe crops to harvest",
                                  "Keys: arrows, Space, Esc, Q and E", "Pad: stick, A, B, L1 and R1")):
            self.text(line, x + 16 * s, y + (131 + i * 18.5) * s, 14, SOFT, width=w - 32 * s)
        self.button("Tap again to erase this farm" if self.armed else "Start a new farm", x + 12 * s, y + 218 * s, w - 24 * s, 42 * s,
                    self._erase, kind="amber" if self.armed else "plain", size=14)

    def _erase(self):
        if self.armed:
            self.g.new_farm()
        self.armed = not self.armed
