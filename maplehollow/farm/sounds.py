"""Short generated sound effects, so the app ships no audio files."""
import io
import math
import wave
from array import array

from components.extras.audio import AudioOutput
from components.extras.engine3d import AudioClip, AudioSource

RATE = 22050
# Each sound is a list of (start second, frequency, length, volume).
NOTES = {
    "tap": ((0, 660, .05, .25),),
    "plant": ((0, 300, .07, .35), (.05, 420, .08, .3)),
    "harvest": ((0, 620, .07, .3), (.05, 930, .1, .3)),
    "coins": ((0, 988, .08, .28), (.07, 1319, .2, .3)),
    "feed": ((0, 440, .08, .3), (.09, 554, .1, .3)),
    "error": ((0, 220, .1, .3), (.1, 175, .14, .3)),
    "level": ((0, 523, .14, .28), (.12, 659, .14, .28), (.24, 784, .14, .28), (.36, 1047, .4, .32)),
    "train": ((0, 370, .35, .2), (0, 466, .35, .2), (.42, 370, .5, .2), (.42, 466, .5, .2)),
}


def _render(notes):
    out = [0.0] * int(RATE * max(start + length for start, _, length, _ in notes))
    for start, freq, length, volume in notes:
        base, count = int(start * RATE), int(length * RATE)
        step = freq * math.tau / RATE
        for i in range(min(count, len(out) - base)):
            fade = min(1.0, i / 90) * (1.0 - i / count) ** 2
            out[base + i] += (math.sin(i * step) + .25 * math.sin(i * step * 2)) * fade * volume
    return out


def _wav(samples):
    """Packs float samples as a 16-bit mono WAV. Some engine versions reject floats in from_samples."""
    pcm = array("h", [int(max(-1.0, min(1.0, s)) * 32767) for s in samples])
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(pcm.tobytes())
    return out.getvalue()


class Sounds:
    def __init__(self, engine, canvas):
        self.engine = engine
        self.output = AudioOutput(canvas)
        engine.audio.attach(self.output.start())
        self.source = AudioSource()
        engine.scene.create("sounds", None, (0.0, 0.0, 0.0), self.source)
        self.clips = {}
        self.queue = list(NOTES)

    def prepare(self):
        """Renders one clip per call, so loading never stalls. True when done."""
        if self.queue:
            name = self.queue.pop()
            self.clips[name] = AudioClip.from_bytes(_wav(_render(NOTES[name])), name=name)
        return not self.queue

    def play(self, name):
        clip = self.clips.get(name)
        if clip:
            self.source.play_one_shot(clip, 0.8)

    def close(self):
        self.output.close()
