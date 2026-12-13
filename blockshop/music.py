"""Quiet background music, made up as it goes along.

There is no music file to ship and nothing to license: the app synthesises
its own ambient piece with `math` and writes it with `wave`, both standard
library, so this adds no dependency to a project that deliberately has none.

Why generated rather than a recording: a loop short enough to ship is a loop
a child hears a hundred times in an afternoon. Each clip here comes from a
different seed, so the music never repeats, and because the notes are drawn
from a pentatonic scale there are no semitone clashes to land on -- any note
sounds right against any other and against the drone underneath.

Playing it needs a program that can play a WAV, which every Mint install has
(paplay, or aplay from alsa-utils). If none is found the music simply stays
unavailable and the rest of the app does not care.
"""

from __future__ import annotations

import array
import json
import math
import os
import random
import shutil
import subprocess
import sys
import threading
import wave

# 22.05 kHz is ample: the highest partial in the piece is about 4.4 kHz, and
# halving the sample rate halves the time it takes a slow laptop to render.
RATE = 22050

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"),
    "jacksblockshop",
)
CONFIG_PATH = os.path.join(CONFIG_DIR, "music.json")

CACHE_DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"),
    "jacksblockshop", "music",
)
KEEP_CLIPS = 4          # how many rendered clips to leave on disk

# Clips are always rendered at this peak and quietened when they are played,
# so changing the volume never means rendering anything again.
REFERENCE_PEAK = 0.90
DEFAULT_VOLUME = 0.55

# A minor pentatonic, two octaves and a bit.
SCALE = (220.00, 261.63, 293.66, 329.63, 392.00,
         440.00, 523.25, 587.33, 659.25, 784.00, 880.00)

# Am - F - C - G, each held a long time. (root, fifth)
CHORDS = ((110.00, 164.81), (87.31, 130.81), (130.81, 196.00), (98.00, 146.83))

# Slightly stretched partials with falling levels: reads as "struck".
PARTIALS = ((1.000, 1.00), (2.003, 0.38), (3.010, 0.14), (4.98, 0.05))

# Two passes of decaying taps. One pass alone sounds like distinct echoes;
# a second, longer pass gives those reflections reflections of their own,
# which smears them into a tail.
REVERB_PASSES = (
    ((0.047, 0.26), (0.071, 0.21), (0.113, 0.17),
     (0.157, 0.13), (0.211, 0.10), (0.283, 0.07)),
    ((0.317, 0.14), (0.419, 0.10), (0.563, 0.06)),
)

# Players that can play a plain WAV file, best first.
PLAYERS = (
    ("paplay", ()),
    ("pw-play", ()),
    ("aplay", ("-q",)),
    ("ffplay", ("-nodisp", "-autoexit", "-loglevel", "quiet")),
    ("mpv", ("--no-video", "--really-quiet")),
)


# ---------------------------------------------------------------- settings
def _settings(path: str = CONFIG_PATH) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
            return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def load_preference(path: str = CONFIG_PATH) -> bool:
    """Was the music left switched on last time?"""
    return bool(_settings(path).get("music_on", False))


def load_volume(path: str = CONFIG_PATH) -> float:
    try:
        value = float(_settings(path).get("volume", DEFAULT_VOLUME))
    except (TypeError, ValueError):
        return DEFAULT_VOLUME
    return min(1.0, max(0.0, value))


def save_preference(on: bool, path: str = CONFIG_PATH, volume=None) -> bool:
    """Write both settings, keeping whichever one was not passed."""
    data = _settings(path)
    data["music_on"] = bool(on)
    data["volume"] = load_volume(path) if volume is None else min(1.0, max(0.0, float(volume)))
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        return True
    except OSError:
        return False


def find_player():
    """The first WAV player on this machine: (path, extra args), or None."""
    for name, args in PLAYERS:
        found = shutil.which(name)
        if found:
            return (found, tuple(args))
    return None


# --------------------------------------------------------------- synthesis
def _note(freq: float, dur: float, amp: float):
    """One soft bell-ish tone: a few sine partials under a decay."""
    count = int(dur * RATE)
    out = [0.0] * count
    decay = 2.6 / dur
    two_pi = 2.0 * math.pi
    for i in range(count):
        t = i / RATE
        # ~25ms attack so it does not click, then a long exponential tail.
        env = (1.0 - math.exp(-t * 40.0)) * math.exp(-t * decay) * amp
        if env < 1e-5:
            continue
        total = 0.0
        for mult, level in PARTIALS:
            total += level * math.sin(two_pi * freq * mult * t)
        out[i] = total * env
    return out


def _wrap_add(buf, start: int, samples) -> None:
    """Add samples into buf at start, wrapping past the end."""
    n = len(buf)
    for i, value in enumerate(samples):
        buf[(start + i) % n] += value


def _pad(buf, length_s: float, chord_s: float) -> None:
    """A low, breathing drone under everything."""
    two_pi = 2.0 * math.pi
    swell_period = length_s / 2.0
    for i in range(len(buf)):
        t = i / RATE
        index = int(t // chord_s) % len(CHORDS)
        low, high = CHORDS[index]
        nxt = CHORDS[(index + 1) % len(CHORDS)]
        into = t - (t // chord_s) * chord_s
        # Cross into the next chord over the last three seconds.
        blend = (into - (chord_s - 3.0)) / 3.0 if into > chord_s - 3.0 else 0.0
        swell = 0.55 + 0.45 * math.sin(two_pi * t / swell_period)
        value = 0.0
        for (a, b), weight in (((low, high), 1.0 - blend), (nxt, blend)):
            if weight <= 0.0:
                continue
            value += weight * (math.sin(two_pi * a * t)
                               + 0.6 * math.sin(two_pi * b * t)
                               + 0.3 * math.sin(two_pi * a * 2.0 * t))
        buf[i] += value * swell * 0.055


def _reverb(buf) -> None:
    n = len(buf)
    for taps in REVERB_PASSES:
        source = list(buf)
        for delay_s, gain in taps:
            delay = int(delay_s * RATE)
            for i in range(n):
                buf[i] += source[i - delay] * gain   # negative index wraps


def generate(length_s: float = 60.0, seed=None, peak: float = REFERENCE_PEAK):
    """Render one clip at the reference level. 16-bit mono, as array('h')."""
    n = int(length_s * RATE)
    buf = [0.0] * n
    rng = random.Random(seed)

    _pad(buf, length_s, length_s / len(CHORDS))

    # A sparse random walk up and down the scale, with rests.
    where = 0.0
    position = rng.randrange(2, 7)
    while where < length_s:
        if rng.random() < 0.18:                        # breathe
            where += rng.uniform(2.0, 4.5)
            continue
        position = max(0, min(len(SCALE) - 1,
                              position + rng.choice((-2, -1, -1, 0, 1, 1, 2))))
        freq = SCALE[position]
        dur = rng.uniform(2.4, 5.0)
        amp = rng.uniform(0.18, 0.42) * (0.75 if freq > 600 else 1.0)
        _wrap_add(buf, int(where * RATE), _note(freq, dur, amp))
        if rng.random() < 0.22 and position >= 3:      # a quiet fifth below
            _wrap_add(buf, int(where * RATE),
                      _note(SCALE[position - 3], dur * 0.8, amp * 0.45))
        where += rng.uniform(1.6, 3.4)

    _reverb(buf)

    loudest = max((abs(v) for v in buf), default=0.0) or 1.0
    gain = peak / loudest
    fade = int(0.8 * RATE)                   # clips follow one another, so
    out = array.array("h", bytes(2 * n))     # ease each one in and out
    for i in range(n):
        value = math.tanh(buf[i] * gain * 1.1) * 0.92
        if i < fade:
            value *= i / fade
        elif i > n - fade:
            value *= (n - i) / fade
        out[i] = max(-32767, min(32767, int(value * 32767)))
    return out


def write_wav(path: str, samples, rate: int = RATE) -> None:
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())


def scale_wav(source: str, target: str, volume: float) -> None:
    """Write a quieter copy of a clip.

    The volume is applied to the samples rather than passed to the player:
    paplay's --volume is documented but widely ignored once PipeWire is
    answering for PulseAudio, and pw-play's has its own history of muting
    outright. Doing it here works the same way whichever player is found.
    """
    with wave.open(source, "rb") as handle:
        params = handle.getparams()
        frames = handle.readframes(handle.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    for i, value in enumerate(samples):
        samples[i] = int(value * volume)
    with wave.open(target, "wb") as handle:
        handle.setparams(params)
        handle.writeframes(samples.tobytes())


# ----------------------------------------------------------------- playing
class Music:
    """Plays clip after clip in the background until told to stop.

    Rendering happens on a worker thread, never on tkinter's, so switching
    the music on cannot freeze the window. Clips are kept in the cache
    folder, so only the very first run has to wait for one.
    """

    def __init__(self, length_s: float = 60.0, cache_dir: str = CACHE_DIR,
                 volume: float = DEFAULT_VOLUME):
        self.length_s = length_s
        self.cache_dir = cache_dir
        self.volume = min(1.0, max(0.0, volume))
        self.player = find_player()
        self._thread = None
        self._stop = threading.Event()
        self._process = None
        self._lock = threading.Lock()

    # -- state ------------------------------------------------------------
    def available(self) -> bool:
        return self.player is not None

    def is_playing(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def why_unavailable(self) -> str:
        return ("No program to play sound was found. On Mint: "
                "sudo apt install pulseaudio-utils")

    # -- switch -----------------------------------------------------------
    def start(self) -> bool:
        if not self.available() or self.is_playing():
            return self.is_playing()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="blockshop-music",
                                        daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            process = self._process
            self._process = None
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def set_volume(self, volume: float) -> None:
        """Change the level. Takes effect on the next clip, which is started
        straight away so the change can be heard rather than waited for."""
        self.volume = min(1.0, max(0.0, float(volume)))
        with self._lock:
            process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()        # the worker moves to the next clip
            except OSError:
                pass

    def toggle(self) -> bool:
        """Returns True if the music is now on."""
        if self.is_playing():
            self.stop()
            return False
        return self.start()

    # -- the worker -------------------------------------------------------
    def _cached(self):
        try:
            names = sorted(name for name in os.listdir(self.cache_dir)
                           if name.startswith("clip-") and name.endswith(".wav"))
        except OSError:
            return []
        return [os.path.join(self.cache_dir, name) for name in names]

    def _render(self, length_s: float):
        """Render one clip into the cache and return its path.

        The work happens in a separate process, not just a thread: rendering
        is plain Python arithmetic, so a thread would hold the interpreter
        lock and make painting feel sticky while it ran. A process runs on
        its own core and leaves the window alone.
        """
        seed = random.randrange(1, 10 ** 9)
        path = os.path.join(self.cache_dir, "clip-%09d.wav" % seed)
        os.makedirs(self.cache_dir, exist_ok=True)
        partial = path + ".part"
        rendered = False
        try:
            done = subprocess.run(
                [sys.executable, os.path.abspath(__file__), "render", partial,
                 "%.3f" % length_s, str(seed), "%.3f" % REFERENCE_PEAK],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=600,
            )
            rendered = done.returncode == 0 and os.path.exists(partial)
        except (OSError, subprocess.SubprocessError):
            rendered = False
        if not rendered:                       # no child process: do it here
            write_wav(partial, generate(length_s, seed, REFERENCE_PEAK))
        os.replace(partial, path)              # never play a half-written file
        clips = self._cached()
        if len(clips) > KEEP_CLIPS:
            for old_clip in clips[:-KEEP_CLIPS]:
                try:
                    os.remove(old_clip)
                except OSError:
                    pass
        return path

    def _at_volume(self, path: str) -> str:
        """The file to actually hand the player, quietened if need be."""
        volume = self.volume
        if volume >= 0.995:
            return path
        target = os.path.join(self.cache_dir, "playing.wav")
        try:
            # Written aside and moved into place, so a player still finishing
            # with the old file keeps reading the file it opened.
            scale_wav(path, target + ".part", volume)
            os.replace(target + ".part", target)
            return target
        except (OSError, wave.Error, MemoryError):
            return path

    def _play(self, path: str) -> None:
        program, args = self.player
        try:
            process = subprocess.Popen(
                (program,) + tuple(args) + (path,),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            self._stop.set()
            return
        with self._lock:
            self._process = process
        while process.poll() is None:
            if self._stop.wait(0.2):
                try:
                    process.terminate()
                except OSError:
                    pass
                break
        with self._lock:
            if self._process is process:
                self._process = None

    def _stock(self) -> None:
        """Keep a few clips rendered and waiting, then leave the CPU alone."""
        while not self._stop.is_set():
            clips = self._cached()
            if len(clips) >= KEEP_CLIPS:
                if self._stop.wait(2.0):
                    return
                continue
            try:
                # The very first clip is short, so the music starts sooner;
                # everything after it is full length.
                self._render(20.0 if not clips else self.length_s)
            except (OSError, MemoryError):
                return
            if self._stop.wait(1.5):
                return

    def _run(self) -> None:
        threading.Thread(target=self._stock, name="blockshop-music-render",
                         daemon=True).start()
        last = None
        while not self._stop.is_set():
            clips = self._cached()
            choices = [clip for clip in clips if clip != last] or clips
            if not choices:
                if self._stop.wait(0.5):       # first run: wait for a clip
                    return
                continue
            last = random.choice(choices)
            if self.volume <= 0.001:          # silent: idle instead of playing
                if self._stop.wait(0.5):
                    return
                continue
            self._play(self._at_volume(last))


def _render_to_file(argv) -> int:
    """`python3 music.py render <path> <seconds> <seed> <peak>`"""
    try:
        path, seconds, seed, peak = argv[0], float(argv[1]), int(argv[2]), float(argv[3])
    except (IndexError, ValueError):
        sys.stderr.write("usage: music.py render <path> <seconds> <seed> <peak>\n")
        return 2
    write_wav(path, generate(seconds, seed, peak))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "render":
        raise SystemExit(_render_to_file(sys.argv[2:]))
    # Handy for listening to what it makes: writes one clip and plays it.
    import time

    target = sys.argv[1] if len(sys.argv) > 1 else "ambient-preview.wav"
    began = time.time()
    write_wav(target, generate(float(sys.argv[2]) if len(sys.argv) > 2 else 60.0))
    print("wrote %s in %.1fs" % (target, time.time() - began))
