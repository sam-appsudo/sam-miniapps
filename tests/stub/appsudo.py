class App:
    def __init__(self, name, path):
        self.name, self.application_path, self.renders, self.ran = name, path, 0, False

    def run(self):
        self.ran = True

    def render(self, view):
        self.renders += 1
        assert self.renders == 1, "render() may be called only once"
