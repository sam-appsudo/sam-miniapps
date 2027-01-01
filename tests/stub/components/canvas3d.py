class Canvas3D:
    __slots__ = ("dir", "fps", "window", "rendered", "closed")

    def __init__(self):
        self.window, self.rendered, self.closed = None, False, False

    def set_app_dir(self, path):
        self.dir = path

    def set_target_fps(self, fps):
        assert 1 <= fps <= 120
        self.fps = fps

    def render(self):
        self.rendered = True
        return self

    def close(self):
        if not self.closed:
            self.closed = True
            self.window.on_destroy(None)
