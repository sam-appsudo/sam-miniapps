"""Game rules for Maple Hollow.

Plain Python with no framework imports. Every method that depends on time takes
`now` (epoch seconds), so crops keep growing while the app is closed and tests
can move the clock.
"""
import json
import random

SAVE_VERSION = 1


def _int(value, default=0, low=0, high=10 ** 9):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return int(max(low, min(high, value)))


class Farm:
    """All saved state, plus the actions a player can take."""

    def __init__(self, balance, now, seed=None):
        self.cfg = balance
        self.crops = balance["crops"]
        self.animals = balance["animals"]
        self.goods = {**self.crops, **balance["products"]}
        self.rng = random.Random(seed)
        self.events = []
        self.revision = 0
        start = balance["start"]
        self.coins = start["coins"]
        self.xp = 0
        self.level = 1
        self.barn_cap = start["barn"]
        self.store = dict(start["goods"])
        self.plots = [None] * start["plots"]
        self.pens = {}
        self.orders = [self.new_order(now) for _ in range(balance["trucks"]["count"])]
        self.train = {"wagons": [], "at": now}
        self.stats = {"planted": 0, "harvested": 0, "orders": 0}

    # Helpers

    def _changed(self, *event):
        self.revision += 1
        if event:
            self.events.append(event)

    def take_events(self):
        out, self.events = self.events, []
        return out

    def label(self, good):
        return self.goods[good]["label"]

    def stored(self):
        return sum(self.store.values())

    def space(self):
        return max(0, self.barn_cap - self.stored())

    def have(self, good):
        return self.store.get(good, 0)

    def _add(self, good, qty):
        self.store[good] = self.have(good) + qty

    def _remove(self, good, qty):
        left = self.have(good) - qty
        if left > 0:
            self.store[good] = left
        else:
            self.store.pop(good, None)

    def xp_needed(self):
        lv = self.cfg["levels"]
        return int(lv["base"] * self.level ** lv["power"])

    def _gain(self, coins=0, xp=0):
        self.coins += coins
        self.xp += xp
        while self.xp >= self.xp_needed():
            self.xp -= self.xp_needed()
            self.level += 1
            bonus = 10 * self.level
            self.coins += bonus
            self._changed("level", self.level, bonus)

    def unlocked_crops(self):
        return [k for k, c in self.crops.items() if c["level"] <= self.level]

    def unlocks_at(self, level):
        """Names of everything that opens at `level`."""
        out = [c["label"] for c in self.crops.values() if c["level"] == level]
        out += [a["label"] for a in self.animals.values() if a["level"] == level]
        if self.cfg["train"]["level"] == level:
            out.append("Train station")
        return out

    # Crops

    def progress(self, index, now):
        """Growth from 0 to 1, or None for an empty plot."""
        plot = self.plots[index]
        if plot is None:
            return None
        grow = self.crops[plot["crop"]]["grow"]
        return max(0.0, min(1.0, (now - plot["at"]) / grow))

    def seconds_left(self, index, now):
        plot = self.plots[index]
        if plot is None:
            return 0
        return max(0, plot["at"] + self.crops[plot["crop"]]["grow"] - now)

    def plant(self, index, crop, now):
        if not 0 <= index < len(self.plots) or self.plots[index] is not None:
            return "busy"
        c = self.crops[crop]
        if c["level"] > self.level:
            return "locked"
        if c["cost"] > self.coins:
            return "coins"
        self.coins -= c["cost"]
        self.plots[index] = {"crop": crop, "at": now}
        self.stats["planted"] += 1
        self._changed()
        return "ok"

    def harvest(self, index, now):
        if not 0 <= index < len(self.plots) or self.plots[index] is None:
            return "empty"
        if self.progress(index, now) < 1.0:
            return "growing"
        crop = self.plots[index]["crop"]
        c = self.crops[crop]
        if self.space() < c["yield"]:
            return "full"
        self.plots[index] = None
        self._add(crop, c["yield"])
        self.stats["harvested"] += 1
        self._changed("harvest", index, crop, c["yield"])
        self._gain(xp=c["xp"])
        return "ok"

    def plot_cost(self):
        p = self.cfg["plots"]
        extra = len(self.plots) - self.cfg["start"]["plots"]
        return int(p["base_cost"] * p["growth"] ** extra)

    def buy_plot(self):
        if len(self.plots) >= self.cfg["plots"]["max"]:
            return "max"
        cost = self.plot_cost()
        if cost > self.coins:
            return "coins"
        self.coins -= cost
        self.plots.append(None)
        self._changed("plot", len(self.plots) - 1)
        return "ok"

    # Barn

    def barn_cost(self):
        b = self.cfg["barn"]
        done = (self.barn_cap - self.cfg["start"]["barn"]) // b["step"]
        return int(b["base_cost"] * b["growth"] ** done)

    def upgrade_barn(self):
        cost = self.barn_cost()
        if cost > self.coins:
            return "coins"
        self.coins -= cost
        self.barn_cap += self.cfg["barn"]["step"]
        self._changed("barn", self.barn_cap)
        return "ok"

    def sell(self, good, qty=1):
        qty = min(qty, self.have(good))
        if qty <= 0:
            return "empty"
        self._remove(good, qty)
        self._gain(coins=qty * self.goods[good]["price"])
        self._changed("sold", good, qty)
        return "ok"

    # Animals

    def pen_state(self, kind, now):
        """locked, buy, hungry, working or ready."""
        if kind not in self.pens:
            return "buy" if self.animals[kind]["level"] <= self.level else "locked"
        at = self.pens[kind]
        if at is None:
            return "hungry"
        return "ready" if now >= at + self.animals[kind]["time"] else "working"

    def pen_seconds_left(self, kind, now):
        at = self.pens.get(kind)
        return 0 if at is None else max(0, at + self.animals[kind]["time"] - now)

    def buy_pen(self, kind):
        a = self.animals[kind]
        if kind in self.pens:
            return "owned"
        if a["level"] > self.level:
            return "locked"
        if a["cost"] > self.coins:
            return "coins"
        self.coins -= a["cost"]
        self.pens[kind] = None
        self._changed("pen", kind)
        return "ok"

    def feed(self, kind, now):
        a = self.animals[kind]
        if self.pen_state(kind, now) != "hungry":
            return "busy"
        if self.have(a["feed"]) < a["feed_qty"]:
            return "feed"
        self._remove(a["feed"], a["feed_qty"])
        self.pens[kind] = now
        self._changed("fed", kind)
        return "ok"

    def collect(self, kind, now):
        a = self.animals[kind]
        if self.pen_state(kind, now) != "ready":
            return "busy"
        if self.space() < a["yield"]:
            return "full"
        self.pens[kind] = None
        self._add(a["good"], a["yield"])
        self._changed("collect", kind, a["good"], a["yield"])
        self._gain(xp=a["xp"])
        return "ok"

    # Orders

    def available_goods(self):
        """Goods the player can make right now, so an order is never impossible."""
        out = self.unlocked_crops()
        out += [a["good"] for k, a in self.animals.items() if k in self.pens]
        return out

    def _value(self, items):
        return sum(self.goods[g]["price"] * q for g, q in items.items())

    def new_order(self, now, delay=0):
        pool = self.available_goods()
        kinds = min(len(pool), self.rng.randint(1, 1 + (self.level >= 2) + (self.level >= 5)))
        items = {}
        for good in self.rng.sample(pool, kinds):
            items[good] = self.rng.randint(2, 4 + min(6, self.level // 2))
        value = self._value(items)
        return {"items": items, "coins": int(value * self.cfg["trucks"]["bonus"]) + 2,
                "xp": 2 + value // 8, "at": now + delay}

    def order_ready(self, slot, now):
        return now >= self.orders[slot]["at"]

    def can_fill(self, items):
        return all(self.have(g) >= q for g, q in items.items())

    def deliver(self, slot, now):
        order = self.orders[slot]
        if not self.order_ready(slot, now):
            return "away"
        if not self.can_fill(order["items"]):
            return "goods"
        for g, q in order["items"].items():
            self._remove(g, q)
        self.stats["orders"] += 1
        self._changed("delivered", slot, order["coins"], order["xp"])
        self._gain(order["coins"], order["xp"])
        self.orders[slot] = self.new_order(now, self.cfg["trucks"]["return_time"])
        return "ok"

    def dismiss(self, slot, now):
        if not self.order_ready(slot, now):
            return "away"
        self.orders[slot] = self.new_order(now, self.cfg["trucks"]["dismiss_time"])
        self._changed("dismissed", slot)
        return "ok"

    # Train

    def train_state(self, now):
        """locked, away or waiting. A waiting train always has wagons to load."""
        if self.level < self.cfg["train"]["level"]:
            return "locked"
        if now < self.train["at"]:
            return "away"
        if not self.train["wagons"]:
            self._new_train()
        return "waiting"

    def _new_train(self):
        pool = self.available_goods()
        wagons = []
        for i in range(self.cfg["train"]["wagons"]):
            good = pool[-1 - i % len(pool)] if i < 2 else self.rng.choice(pool)
            wagons.append({"good": good, "qty": self.rng.randint(4, 6 + min(8, self.level)), "done": False})
        self.train["wagons"] = wagons
        self._changed()

    def train_reward(self):
        value = sum(self.goods[w["good"]]["price"] * w["qty"] for w in self.train["wagons"])
        return int(value * self.cfg["train"]["bonus"]), 5 + value // 6

    def load_wagon(self, index, now):
        if self.train_state(now) != "waiting":
            return "away"
        wagon = self.train["wagons"][index]
        if wagon["done"]:
            return "done"
        if self.have(wagon["good"]) < wagon["qty"]:
            return "goods"
        self._remove(wagon["good"], wagon["qty"])
        wagon["done"] = True
        self._changed("wagon", index)
        if all(w["done"] for w in self.train["wagons"]):
            coins, xp = self.train_reward()
            self.train = {"wagons": [], "at": now + self.cfg["train"]["away_time"]}
            self._changed("train", coins, xp)
            self._gain(coins, xp)
        return "ok"

    def send_train_away(self, now):
        """Skips a request. Goods already loaded are paid at market price."""
        if self.train_state(now) != "waiting":
            return "away"
        paid = sum(self.goods[w["good"]]["price"] * w["qty"] for w in self.train["wagons"] if w["done"])
        self.train = {"wagons": [], "at": now + self.cfg["train"]["away_time"]}
        self._changed("train_skipped", paid)
        self._gain(coins=paid)
        return "ok"

    # Guidance

    def hint(self, now):
        """One short line for new players, or an empty string."""
        if self.stats["harvested"] == 0:
            if self.stats["planted"] == 0:
                return "Tap a soil plot to pick a seed"
            if any(p and self.progress(i, now) >= 1.0 for i, p in enumerate(self.plots)):
                return "Swipe across ripe wheat to harvest it"
            return "Wheat takes 20 seconds. Plant the rest!"
        if self.stats["orders"] == 0:
            return "Tap a truck to fill its order"
        if self.level >= 2 and not self.pens:
            return "You can buy chickens. Tap their pen"
        return ""

    # Saving

    def dumps(self):
        return json.dumps({
            "v": SAVE_VERSION, "coins": self.coins, "xp": self.xp, "level": self.level,
            "barn": self.barn_cap, "store": self.store, "plots": self.plots, "pens": self.pens,
            "orders": self.orders, "train": self.train, "stats": self.stats,
        }, separators=(",", ":"))

    def loads(self, text, now):
        """Restores a save. Returns False and changes nothing if it is unusable."""
        try:
            d = json.loads(text)
            if not isinstance(d, dict) or d.get("v") != SAVE_VERSION:
                return False
            cfg = self.cfg
            level = _int(d["level"], 1, 1, 999)
            store = {g: _int(q) for g, q in d["store"].items() if g in self.goods and _int(q) > 0}
            plots = []
            for p in d["plots"][:cfg["plots"]["max"]]:
                ok = isinstance(p, dict) and p.get("crop") in self.crops
                # A clock that moved backwards must not freeze a crop.
                plots.append({"crop": p["crop"], "at": min(now, float(p["at"]))} if ok else None)
            pens = {k: None if at is None else min(now, float(at))
                    for k, at in d["pens"].items() if k in self.animals}
            limit = now + max(cfg["trucks"]["dismiss_time"], cfg["trucks"]["return_time"])
            orders = []
            for o in d["orders"][:cfg["trucks"]["count"]]:
                items = {g: _int(q, 1, 1) for g, q in o["items"].items() if g in self.goods}
                if items:
                    orders.append({"items": items, "coins": _int(o["coins"]), "xp": _int(o["xp"]),
                                   "at": min(limit, float(o["at"]))})
            wagons = [{"good": w["good"], "qty": _int(w["qty"], 1, 1), "done": bool(w["done"])}
                      for w in d["train"]["wagons"] if w["good"] in self.goods]
            train_at = min(now + cfg["train"]["away_time"], float(d["train"]["at"]))
            stats = {k: _int(d["stats"].get(k)) for k in self.stats}
            coins, xp, barn = _int(d["coins"]), _int(d["xp"]), _int(d["barn"], cfg["start"]["barn"], cfg["start"]["barn"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return False
        self.level, self.coins, self.xp, self.barn_cap = level, coins, xp, barn
        self.store, self.pens, self.stats = store, pens, stats
        self.plots = plots + [None] * (cfg["start"]["plots"] - len(plots))
        self.orders = orders
        while len(self.orders) < cfg["trucks"]["count"]:
            self.orders.append(self.new_order(now))
        done = len(wagons) != cfg["train"]["wagons"] or all(w["done"] for w in wagons)
        self.train = {"wagons": [] if done else wagons, "at": train_at}
        self.revision += 1
        return True
