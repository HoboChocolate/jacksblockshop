"""Pro Controller support, straight from /dev/input/js0.

Linux hands joysticks and gamepads to any program as a stream of 8-byte
events, so a Nintendo Switch Pro Controller (wired or paired over Bluetooth)
needs no extra library at all - the kernel's hid-nintendo driver does the work.

Button numbers differ between kernel versions, so the defaults below are a
best guess and the app has a setup screen that learns the real ones.
"""

from __future__ import annotations

import fcntl
import glob
import json
import os
import queue
import struct
import threading
import time

EVENT_SIZE = 8
EVENT_FORMAT = "IhBB"  # time, value, type, number
TYPE_BUTTON = 0x01
TYPE_AXIS = 0x02
TYPE_INIT = 0x80

AXIS_MAX = 32767.0

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"),
    "jacksblockshop",
)
CONFIG_PATH = os.path.join(CONFIG_DIR, "controller.json")

# Every action the controller can be pointed at, with a friendly label.
ACTIONS = (
    ("paint", "Paint (hold and move to draw)"),
    ("erase", "Rub out"),
    ("fill", "Fill the shape"),
    ("pick", "Pick up a colour"),
    ("next_color", "Next colour"),
    ("prev_color", "Previous colour"),
    ("next_face", "Next side of the block"),
    ("prev_face", "Previous side of the block"),
    ("toggle_face", "Link or unlink this side"),
    ("undo", "Undo"),
    ("redo", "Redo"),
    ("save", "Save"),
    ("reset_view", "Straighten up the 3-D block"),
    ("spin", "Spin the block"),
)
ACTION_LABEL = dict(ACTIONS)

AXIS_ACTIONS = (
    ("cursor_x", "Move left and right"),
    ("cursor_y", "Move up and down"),
    ("orbit_yaw", "Turn the 3-D block"),
    ("orbit_pitch", "Tilt the 3-D block"),
)
AXIS_ACTION_LABEL = dict(AXIS_ACTIONS)

# Pro Controller, as most kernels number it. The setup screen fixes the rest.
DEFAULT_BUTTONS = {
    "0": "paint",        # A
    "1": "erase",        # B
    "2": "fill",         # Y
    "3": "pick",         # X
    "5": "prev_color",   # L
    "6": "next_color",   # R
    "7": "prev_face",    # ZL
    "8": "next_face",    # ZR
    "9": "undo",         # minus
    "10": "save",        # plus
    "11": "reset_view",  # home
    "12": "toggle_face", # left stick click
    "13": "spin",        # right stick click
    "16": "cursor_up",   # d-pad, when the kernel reports it as buttons
    "17": "cursor_down",
    "18": "cursor_left",
    "19": "cursor_right",
}
DEFAULT_AXES = {
    "0": "cursor_x",
    "1": "cursor_y",
    "2": "orbit_yaw",
    "3": "orbit_pitch",
    "4": "cursor_x",     # d-pad, when the kernel reports it as a hat
    "5": "cursor_y",
}

# d-pad buttons map onto the same movement as the stick.
DIRECTION_BUTTONS = {
    "cursor_up": (0, -1),
    "cursor_down": (0, 1),
    "cursor_left": (-1, 0),
    "cursor_right": (1, 0),
}


class Mapping:
    """Which physical button does what, saved between sessions."""

    def __init__(self, buttons=None, axes=None, deadzone=0.45, repeat_ms=130):
        self.buttons = dict(buttons if buttons is not None else DEFAULT_BUTTONS)
        self.axes = dict(axes if axes is not None else DEFAULT_AXES)
        self.deadzone = deadzone
        self.repeat_ms = repeat_ms

    def action_for_button(self, number: int):
        return self.buttons.get(str(number))

    def action_for_axis(self, number: int):
        return self.axes.get(str(number))

    def assign_button(self, number: int, action):
        key = str(number)
        # One button, one job: drop any other button holding this action.
        for existing in [k for k, v in self.buttons.items() if v == action]:
            self.buttons.pop(existing, None)
        if action is None:
            self.buttons.pop(key, None)
        else:
            self.buttons[key] = action

    def assign_axis(self, number: int, action):
        key = str(number)
        if action is None:
            self.axes.pop(key, None)
        else:
            self.axes[key] = action

    def to_dict(self):
        return {
            "buttons": self.buttons,
            "axes": self.axes,
            "deadzone": self.deadzone,
            "repeat_ms": self.repeat_ms,
        }

    def save(self, path: str = CONFIG_PATH) -> bool:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
            return True
        except OSError:
            return False

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Mapping":
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return cls()
        return cls(
            buttons=data.get("buttons"),
            axes=data.get("axes"),
            deadzone=float(data.get("deadzone", 0.45)),
            repeat_ms=int(data.get("repeat_ms", 130)),
        )

    def reset(self):
        self.buttons = dict(DEFAULT_BUTTONS)
        self.axes = dict(DEFAULT_AXES)


def find_devices():
    return sorted(glob.glob("/dev/input/js*"))


def device_name(path: str) -> str:
    """Ask the kernel what the pad calls itself."""
    try:
        with open(path, "rb") as handle:
            # JSIOCGNAME(128): read 128 bytes of the device name
            request = (2 << 30) | (128 << 16) | (ord("j") << 8) | 0x13
            buf = bytearray(128)
            fcntl.ioctl(handle, request, buf, True)
            return buf.split(b"\x00")[0].decode("utf-8", "replace") or "Gamepad"
    except Exception:
        return "Gamepad"


class Controller:
    """Reads a joystick device on a background thread. Never blocks the GUI."""

    def __init__(self):
        self.events = queue.Queue()
        self.status = "Looking for a controller..."
        self.name = None
        self.path = None
        self.connected = False
        self._stop = threading.Event()
        self._thread = None

    # -- lifecycle --------------------------------------------------------
    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread = None

    @property
    def running(self) -> bool:
        return self._thread is not None and not self._stop.is_set()

    # -- the reader thread ------------------------------------------------
    def _run(self):
        while not self._stop.is_set():
            devices = find_devices()
            if not devices:
                self.connected = False
                self.status = "No controller yet - plug one in or pair it"
                self._stop.wait(2.0)
                continue
            path = devices[0]
            try:
                handle = open(path, "rb")
            except PermissionError:
                self.connected = False
                self.status = (
                    "Found %s but not allowed to read it "
                    "(try: sudo usermod -aG input $USER, then log out and back in)"
                    % path
                )
                self._stop.wait(5.0)
                continue
            except OSError:
                self.connected = False
                self.status = "Could not open %s" % path
                self._stop.wait(2.0)
                continue

            self.path = path
            self.name = device_name(path)
            self.connected = True
            self.status = "%s ready" % self.name
            try:
                with handle:
                    while not self._stop.is_set():
                        data = handle.read(EVENT_SIZE)
                        if not data or len(data) < EVENT_SIZE:
                            break
                        _stamp, value, kind, number = struct.unpack(EVENT_FORMAT, data)
                        if kind & TYPE_INIT:
                            continue  # startup echo of the current state
                        if kind & TYPE_BUTTON:
                            self.events.put(("button", number, 1 if value else 0))
                        elif kind & TYPE_AXIS:
                            self.events.put(("axis", number, value / AXIS_MAX))
            except OSError:
                pass
            self.connected = False
            self.status = "Controller unplugged - will reconnect on its own"
            self._stop.wait(1.0)

    # -- the GUI side -----------------------------------------------------
    def drain(self):
        """Hand over everything that has arrived since last time."""
        out = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except queue.Empty:
                break
        return out


class PadState:
    """Turns a stream of pad events into 'move the cursor' / 'do this once'.

    Kept apart from the GUI so it can be tested with made-up events.
    """

    def __init__(self, mapping: Mapping):
        self.mapping = mapping
        self.axis_values = {}
        self.held_buttons = set()
        self._next_move = 0.0

    def handle(self, events):
        """Returns (one_shot_actions, released_actions) for these events."""
        pressed, released = [], []
        for kind, number, value in events:
            if kind == "button":
                action = self.mapping.action_for_button(number)
                if value:
                    self.held_buttons.add(number)
                    if action:
                        pressed.append(action)
                else:
                    self.held_buttons.discard(number)
                    if action:
                        released.append(action)
            else:
                self.axis_values[number] = value
        return pressed, released

    def holding(self, action: str) -> bool:
        for number in self.held_buttons:
            if self.mapping.action_for_button(number) == action:
                return True
        return False

    def axis(self, action: str) -> float:
        """Strongest reading among the sticks pointed at this action."""
        best = 0.0
        for number, value in self.axis_values.items():
            if self.mapping.action_for_axis(number) == action:
                if abs(value) > abs(best):
                    best = value
        return 0.0 if abs(best) < self.mapping.deadzone else best

    def step(self, now=None):
        """How far to move the cursor this tick: (dx, dy), repeat-limited."""
        now = time.monotonic() if now is None else now
        dx = dy = 0
        held_x = self.axis("cursor_x")
        held_y = self.axis("cursor_y")
        if held_x:
            dx = 1 if held_x > 0 else -1
        if held_y:
            dy = 1 if held_y > 0 else -1
        for number in self.held_buttons:
            action = self.mapping.action_for_button(number)
            if action in DIRECTION_BUTTONS:
                bx, by = DIRECTION_BUTTONS[action]
                dx = dx or bx
                dy = dy or by
        if dx == 0 and dy == 0:
            self._next_move = 0.0
            return 0, 0
        if now < self._next_move:
            return 0, 0
        first = self._next_move == 0.0
        self._next_move = now + (0.26 if first else self.mapping.repeat_ms / 1000.0)
        return dx, dy
