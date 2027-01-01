import json, os, sys, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "maplehollow")
sys.path.insert(0, ROOT)
from farm.rules import Farm
CFG = json.load(open(os.path.join(ROOT, "data/balance.json")))

class Rules(unittest.TestCase):
    def setUp(self): self.f = Farm(CFG, 1000, seed=3)

    def test_grow_offline_and_harvest(self):
        f = self.f
        self.assertEqual(f.plant(0, "wheat", 1000), "ok")
        self.assertEqual(f.plant(0, "wheat", 1000), "busy")
        self.assertEqual(f.harvest(0, 1010), "growing")
        g = Farm(CFG, 1015); self.assertTrue(g.loads(f.dumps(), 1015))
        self.assertEqual(g.harvest(0, 99999), "ok")
        self.assertEqual(g.have("wheat"), 6)

    def test_locks_and_costs(self):
        f = self.f
        self.assertEqual(f.plant(0, "pumpkin", 0), "locked")
        f.level, f.coins = 2, 0
        self.assertEqual(f.plant(0, "corn", 0), "coins")
        self.assertEqual(f.plant(0, "wheat", 0), "ok")   # never stuck without coins
        self.assertEqual(f.buy_plot(), "coins")

    def test_full_barn_loses_nothing(self):
        f = self.f; f.store = {"wheat": 40}; f.plant(0, "wheat", 0)
        self.assertEqual(f.harvest(0, 100), "full"); self.assertIsNotNone(f.plots[0])

    def test_pen_cycle(self):
        f = self.f; self.assertEqual(f.pen_state("chicken", 0), "locked")
        f.level, f.coins = 2, 60
        self.assertEqual(f.buy_pen("chicken"), "ok"); self.assertEqual(f.coins, 0)
        self.assertEqual(f.feed("chicken", 0), "ok"); self.assertEqual(f.have("wheat"), 1)
        self.assertEqual(f.collect("chicken", 59), "busy"); self.assertEqual(f.collect("chicken", 60), "ok")
        self.assertEqual(f.have("egg"), 3); self.assertEqual(f.feed("chicken", 61), "feed")

    def test_order(self):
        f = self.f; o = f.orders[0]; f.store = dict(o["items"]); c = f.coins
        self.assertEqual(f.deliver(0, 1000), "ok"); self.assertGreaterEqual(f.coins, c + o["coins"])
        self.assertEqual(f.stored(), 0); self.assertEqual(f.deliver(0, 1001), "away")
        self.assertTrue(f.order_ready(0, 1008))

    def test_train(self):
        f = self.f; self.assertEqual(f.train_state(1000), "locked"); f.level = 3
        self.assertEqual(f.train_state(1000), "waiting")
        for i, w in enumerate(list(f.train["wagons"])):
            f.store[w["good"]] = w["qty"]; self.assertEqual(f.load_wagon(i, 1000), "ok")
        self.assertEqual(f.train_state(1001), "away"); self.assertEqual(f.train_state(1180), "waiting")

    def test_bad_saves(self):
        f = self.f; before = f.dumps()
        for bad in ("", "x", "[]", "{}", '{"v":1}', '{"v":1,"level":2,"store":[]}', "null"):
            self.assertFalse(f.loads(bad, 0), bad); self.assertEqual(f.dumps(), before)
        d = json.loads(before); d["plots"][0] = {"crop": "wheat", "at": 9e9}
        self.assertTrue(f.loads(json.dumps(d), 1000)); self.assertEqual(f.seconds_left(0, 1000), 20)

    def test_bot_reaches_level_8(self):
        """A greedy player with 5 s steps must progress and never get stuck."""
        f = Farm(CFG, 0, seed=1); reached = {1: 0}; t = 0
        while f.level < 8 and t < 48 * 3600:
            t += 5
            for i in range(len(f.plots)):
                f.harvest(i, t)
                need = {}
                for o in f.orders:
                    for g, q in o["items"].items(): need[g] = need.get(g, 0) + q
                for w in f.train["wagons"]:
                    if not w["done"]: need[w["good"]] = need.get(w["good"], 0) + w["qty"]
                for k in f.pens: a = f.animals[k]; need[a["feed"]] = need.get(a["feed"], 0) + 3
                short = {g: q - f.have(g) - 2 * sum(1 for p in f.plots if p and p["crop"] == g) for g, q in need.items() if g in f.crops}
                pick = max(short, key=short.get) if short else "wheat"
                if f.plots[i] is None and f.plant(i, pick, t) == "coins": f.plant(i, "wheat", t)
            for s in range(3): f.deliver(s, t)
            for k in f.animals: f.buy_pen(k); f.collect(k, t); f.feed(k, t)
            if f.train_state(t) == "waiting":
                for i in range(3):
                    if f.train_state(t) == "waiting": f.load_wagon(i, t)
            if f.space() < 6: f.upgrade_barn() == "ok" or f.sell(max(f.store, key=f.store.get), 5)
            if f.coins > 2 * f.plot_cost(): f.buy_plot()
            reached.setdefault(f.level, t)
        print("minutes to level:", {k: round(v / 60, 1) for k, v in reached.items()})
        self.assertGreaterEqual(f.level, 8)
if __name__ == "__main__": unittest.main()
