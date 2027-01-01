"""Plays the real game code through touch, keyboard and controller input."""
import json
import random
import unittest
from unittest import mock

from harness import APP, DataStore, Player
from components.extras.audio import AudioOutput
from components.extras.engine3d import Assets, Material, QualitySettings
from farm.game import SAVE_KEY


class GameTest(unittest.TestCase):
    def setUp(self):
        self.p = Player()

    @property
    def farm(self):
        return self.p.win.farm

    def sow_and_reap(self):
        p, f = self.p, self.farm
        p.tap(*p.plot(0))
        path = [p.plot(i) for i in range(len(f.plots))]
        p.swipe([p.zone("pick_seed", "wheat")] + path)
        self.assertTrue(all(f.plots))
        p.press("close_tray")
        p.wait(21)
        p.swipe(path)
        self.assertFalse(any(f.plots))

    def shown(self, p):
        return " ".join(op[1] for op in p.e.ui.batch._ops if op[0] == "t")

    def test_starts_when_graphics_never_report_ready(self):
        with mock.patch.object(Assets, "ready", lambda *a: False):
            p = Player()
            p.wait(4)
            self.assertFalse(p.win.playing)
            self.assertIn("Loading graphics", self.shown(p))
            p.wait(5)
            self.assertTrue(p.win.playing)

    def test_starts_when_save_never_answers(self):
        with mock.patch.object(DataStore, "get", lambda *a: None):
            p = Player()
            self.assertFalse(p.win.playing)
            p.wait(5)
            self.assertTrue(p.win.playing)

    def test_problems_are_shown(self):
        with mock.patch.object(QualitySettings, "apply", side_effect=ValueError("broken setup")), mock.patch("traceback.print_exc"):
            p = Player(healthy=False)
            self.assertIn("broken setup", self.shown(p))
        with mock.patch("farm.world.World.update", side_effect=ValueError("broken frame")), mock.patch("traceback.print_exc"):
            p = Player(healthy=False)
            p.frames(5)
            self.assertIn("broken frame", self.shown(p))

    def test_app_contract(self):
        app = self.p.app
        self.assertEqual((app.renders, app.ran, app.get_gamepad()), (1, True, None))
        live = AudioOutput.live
        app.on_close()
        self.assertEqual(AudioOutput.live, live - 1)

    def test_first_order_and_level_up(self):
        p, f = self.p, self.farm
        self.sow_and_reap()
        for _ in range(12):
            if f.level > 1:
                break
            slot = next((i for i, o in enumerate(f.orders) if f.order_ready(i, p.clock) and f.can_fill(o["items"])), None)
            if slot is None:
                self.sow_and_reap()
                continue
            sent = f.stats["orders"]
            p.press("open", "orders")
            p.press("deliver", slot)
            p.wait(1)
            self.assertEqual(f.stats["orders"], sent + 1)
            p.key("escape")
        self.assertGreater(f.level, 1)
        for slot in range(3):
            self.assertIn(p.win.world.trucks[slot]["phase"], ("parked", "leaving", "gone", "arriving"))
        p.wait(20)
        self.assertEqual({t["phase"] for t in p.win.world.trucks}, {"parked"})

    def test_pen_cycle(self):
        p, f = self.p, self.farm
        f.level, f.coins = 2, 100
        p.win.world.look(-7, -7)
        p.wait(2)
        p.press("tap_spot", ("pen", "chicken"))
        p.press("buy_pen", "chicken")
        p.press("tap_spot", ("pen", "chicken"))
        self.assertEqual(f.pen_state("chicken", p.clock), "working")
        p.wait(61)
        p.press("tap_spot", ("pen", "chicken"))
        self.assertEqual(f.have("egg"), 3)

    def test_train(self):
        p, f = self.p, self.farm
        f.level, f.barn_cap = 3, 300
        p.wait(5)
        p.press("tap_spot", ("train",))
        f.store = {"wheat": 90, "corn": 90, "carrot": 90}
        for i in range(3):
            p.frames(2)
            p.press("load_wagon", i)
        p.wait(1)
        self.assertEqual(p.win.world.train_phase, "leaving")
        p.wait(190)
        self.assertEqual(p.win.world.train_phase, "waiting")

    def test_buy_plot_and_sell(self):
        p, f = self.p, self.farm
        p.tap(*p.plot(6))
        p.press("buy_plot")
        self.assertEqual(len(f.plots), 7)
        p.press("open", "barn")
        p.press("sell", "wheat", 1)
        self.assertEqual(f.have("wheat"), 3)

    def test_pan_and_pinch(self):
        p, w = self.p, self.p.win.world
        before = w.ground_at(300, 500)
        p.swipe([(300, 500), (330, 560)])
        after = w.ground_at(330, 560)
        self.assertLess(abs(before[0] - after[0]) + abs(before[1] - after[1]), 1.2)
        zoom, feed = w.zoom, p.e.input.feed_touch
        feed(0, 1, 150, 600), feed(0, 2, 250, 600)
        p.frames(2)
        for i in range(12):
            feed(1, 1, 150 - i * 5, 600), feed(1, 2, 250 + i * 5, 600)
            p.frames()
        feed(2, 1, 0, 0), feed(2, 2, 0, 0)
        p.frames(2)
        self.assertLess(w.zoom, zoom * .7)

    def test_every_controller_button(self):
        p, pads = self.p, self.p.e.input.PADS

        def push(name):
            for value in (1.0, 0.0):
                p.e.input.feed_gamepad_button(0, pads[name], value)
                p.frames(2)
        for name, panel in (("y", "orders"), ("x", "barn"), ("start", "settings")):
            push(name)
            self.assertEqual(p.win.hud.panel, panel)
            push("b")
            self.assertIsNone(p.win.hud.panel)
        zoom = p.win.world.zoom
        push("r2")
        self.assertLess(p.win.world.zoom, zoom)
        push("l2")
        self.assertAlmostEqual(p.win.world.zoom, zoom, delta=.1)
        push("r1")
        self.assertTrue(p.win.hud.tray)

    def test_keyboard_and_controller(self):
        p, f = self.p, self.farm
        p.key("space")
        p.key("space")
        self.assertEqual(f.plots[0]["crop"], "wheat")
        p.key("arrowright")
        self.assertNotEqual(p.win.cursor, ("plot", 0))
        p.e.input.feed_gamepad_button(0, 0, 1.0)
        p.frames(2)
        p.e.input.feed_gamepad_button(0, 0, 0.0)
        p.frames(2)
        self.assertEqual(f.stats["planted"], 2)
        reached = {p.win.cursor}
        rng = random.Random(1)
        for _ in range(900):
            p.key(rng.choice(("arrowleft", "arrowright", "arrowup", "arrowdown")))
            reached.add(p.win.cursor)
        self.assertEqual(reached, set(p.win.world.spots(f)))
        p.key("p")
        seen = set()
        for key in ("arrowdown", "arrowdown", "arrowdown", "arrowdown", "arrowleft", "arrowup", "arrowup"):
            p.key(key)
            seen.add(p.win.focus)
        self.assertGreater(len(seen), 3)

    def test_save_and_reload(self):
        self.sow_and_reap()
        self.p.win.on_pause()
        again = Player(keep=True)
        self.assertEqual(again.win.farm.store, self.farm.store)

    def test_bad_save_starts_fresh(self):
        for bad in ("{", "[]", '{"v":1}', {"a": 1}, 5):
            DataStore.disk[SAVE_KEY] = bad
            self.assertEqual(Player(keep=True).win.farm.level, 1)

    def test_late_save_is_never_overwritten(self):
        self.sow_and_reap()
        self.p.win.save()
        saved, real = DataStore.disk[SAVE_KEY], DataStore.get
        waiting = []
        DataStore.get = lambda key, callback: waiting.append((key, callback))
        try:
            q = Player(keep=True)
            q.wait(5)
            self.assertTrue(q.win.playing)
            q.tap(*q.plot(0))
            q.tap(*q.plot(0))
            q.win.on_pause()
            self.assertEqual(DataStore.disk[SAVE_KEY], saved)
            for key, callback in waiting:
                callback(DataStore.disk.get(key))
            q.wait(1)
            self.assertEqual(q.win.farm.stats["harvested"], json.loads(saved)["stats"]["harvested"])
        finally:
            DataStore.get = real

    def test_new_farm_needs_two_taps(self):
        p = self.p
        self.farm.level, self.farm.coins = 6, 5000
        for kind in self.farm.animals:
            self.farm.buy_pen(kind)
        p.wait(1)
        p.press("open", "settings")
        p.press("_erase")
        self.assertEqual(self.farm.level, 6)
        p.press("_erase")
        p.wait(1)
        self.assertEqual((self.farm.level, p.win.world.animals), (1, []))

    def random_play(self, size, seed):
        p, rng = Player(*size), random.Random(seed)
        f, nodes = p.win.farm, []
        f.level, f.coins = 9, 9000
        materials = Material.made
        for step in range(400):
            kind = rng.random()
            if kind < .45 and p.win.hud.zones:
                z = rng.choice(p.win.hud.zones)
                p.tap(z[0] + z[2] * rng.random(), z[1] + z[3] * rng.random())
            elif kind < .7:
                p.tap(rng.uniform(0, size[0]), rng.uniform(0, size[1]))
            elif kind < .85:
                p.swipe([(rng.uniform(0, size[0]), rng.uniform(0, size[1])) for _ in range(3)], 3)
            elif kind < .95:
                p.key(rng.choice(("space", "escape", "q", "e", "o", "b", "z", "x", "arrowup", "arrowleft", "arrowdown", "arrowright")))
            else:
                p.wait(rng.choice((1, 5, 20)))
            f = p.win.farm
            self.assertGreaterEqual(f.coins, 0)
            self.assertTrue(len(p.e.ui.batch._ops) < 700)
            nodes.append(len(p.e.scene._nodes))
        self.assertEqual(Material.made, materials)
        self.assertLess(max(nodes), 110)
        json.loads(f.dumps())

    def test_random_play_phone(self):
        self.random_play((390, 844), 1)

    def test_random_play_landscape(self):
        self.random_play((844, 390), 2)

    def test_random_play_large_phone(self):
        self.random_play((1080, 2340), 3)

    def test_random_play_tablet(self):
        self.random_play((768, 1024), 4)


if __name__ == "__main__":
    unittest.main()
