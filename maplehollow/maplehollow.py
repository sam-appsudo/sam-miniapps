"""Maple Hollow: a cozy 3D farm game."""
from appsudo import App
from components.canvas3d import Canvas3D

from farm.game import FarmWindow


class MapleHollowApp(App):
    def __init__(self, application_path):
        App.__init__(self, "MapleHollow", application_path)
        self.canvas = Canvas3D()
        self.canvas.set_app_dir(application_path)
        self.canvas.set_target_fps(60)
        self.window = FarmWindow(self.canvas, application_path)

    def run(self):
        App.run(self)
        self.render(self.canvas.render())

    def get_gamepad(self):
        """The game reads touch itself, so the on-screen controller stays hidden."""
        return None

    def on_close(self):
        self.canvas.close()

    def get_gamepad(self):
        return None
