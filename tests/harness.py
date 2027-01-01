"""Runs the real game code against the stand-in in tests/stub."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "maplehollow")
sys.dont_write_bytecode = True
sys.path[:0] = [APP, os.path.join(HERE, "stub")]

import maplehollow  # noqa: E402
from runtime.DataStore import DataStore  # noqa: E402


class Player:
    """Plays through touches, keys and buttons only."""

    def __init__(self, width=390, height=844, keep=False, healthy=True):
        self.healthy = healthy
        if not keep:
            DataStore.disk.clear()
        self.clock = 1_800_000_000.0
        time.time = lambda: self.clock
        self.app = maplehollow.MapleHollowApp(APP)
        self.app.run()
        self.win = self.app.window
        self.win.boot(width, height)
        self.e = self.win._engine
        self.frames(20)

    def frames(self, n=1, dt=1 / 60):
        for _ in range(n):
            self.clock += dt
            self.win.frame(dt)
            assert not (self.healthy and self.win.error), self.win.error

    def wait(self, seconds):
        self.frames(int(seconds * 20), .05)

    def tap(self, x, y):
        self.e.input.feed_touch(0, 1, x, y)
        self.frames(2)
        self.e.input.feed_touch(2, 1, x, y)
        self.frames(2)

    def swipe(self, points, steps=6):
        self.e.input.feed_touch(0, 1, *points[0])
        self.frames()
        for a, b in zip(points, points[1:]):
            for i in range(1, steps + 1):
                self.e.input.feed_touch(1, 1, a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
                self.frames()
        self.e.input.feed_touch(2, 1, *points[-1])
        self.frames(2)

    def key(self, name):
        self.e.input.feed_key(name, True)
        self.frames(2)
        self.e.input.feed_key(name, False)
        self.frames(2)

    def plot(self, i):
        from farm.world import plot_position
        x, z = plot_position(i)
        return self.win.world.screen(x, 0, z)

    def zone(self, name, *args):
        """Centre of the last drawn zone with this action."""
        for z in reversed(self.win.hud.zones):
            if z[4] and z[4].__name__ == name and z[5][:len(args)] == args:
                return z[0] + z[2] / 2, z[1] + z[3] / 2
        raise AssertionError(f"no zone {name}{args}")

    def press(self, name, *args):
        self.tap(*self.zone(name, *args))
