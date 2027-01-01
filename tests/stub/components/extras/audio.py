class AudioOutput:
    live = 0

    def __init__(self, canvas=None):
        self.open = False

    def start(self):
        self.open = True
        AudioOutput.live += 1
        return self

    def close(self):
        assert self.open
        self.open = False
        AudioOutput.live -= 1
