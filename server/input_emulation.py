import logging
import ctypes
from ctypes import wintypes
import math

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]

class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("ii", INPUT_UNION),
    ]

SendInput = ctypes.windll.user32.SendInput
SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
SendInput.restype = wintypes.UINT

SPECIAL_KEYS = {
    "enter": 0x0D,
    "backspace": 0x08,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "shift": 0x10,
    "ctrl": 0x11,
    "control": 0x11,
    "alt": 0x12,
    "space": 0x20,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "delete": 0x2E,
}

class InputEmulator:
    def __init__(self):
        self.update_screen_size()
        logging.info("InputEmulator initialized")

    def update_screen_size(self):
        self.screen_width = ctypes.windll.user32.GetSystemMetrics(0)
        self.screen_height = ctypes.windll.user32.GetSystemMetrics(1)

    def handle_mouse_move(self, x: float, y: float):
        try:
            x_val = float(x)
            y_val = float(y)
        except (TypeError, ValueError) as e:
            raise ValueError("Invalid mouse move coordinates (could not convert to float)") from e

        if math.isnan(x_val) or math.isnan(y_val):
            raise ValueError("NaN coordinates not allowed")
        if not math.isfinite(x_val) or not math.isfinite(y_val):
            raise OverflowError("Infinite coordinates not allowed")

        x_val = max(0.0, min(1.0, x_val))
        y_val = max(0.0, min(1.0, y_val))
        self.update_screen_size()
        x_pixel = int(x_val * self.screen_width)
        y_pixel = int(y_val * self.screen_height)
        x_pixel = max(0, min(self.screen_width - 1, x_pixel))
        y_pixel = max(0, min(self.screen_height - 1, y_pixel))
        ctypes.windll.user32.SetCursorPos(x_pixel, y_pixel)

    def handle_mouse_click(self, button: str, action: str):
        if button not in ("left", "right"):
            logging.warning(f"Unsupported mouse button {button}")
            return

        if button == "left":
            down_flag = MOUSEEVENTF_LEFTDOWN
            up_flag = MOUSEEVENTF_LEFTUP
        else:
            down_flag = MOUSEEVENTF_RIGHTDOWN
            up_flag = MOUSEEVENTF_RIGHTUP

        if action == "click":
            mi_down = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=down_flag, time=0, dwExtraInfo=0)
            input_down = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi_down))
            mi_up = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=up_flag, time=0, dwExtraInfo=0)
            input_up = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi_up))
            inputs = (INPUT * 2)(input_down, input_up)
            SendInput(2, inputs, ctypes.sizeof(INPUT))
        elif action == "down":
            mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=down_flag, time=0, dwExtraInfo=0)
            inp = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi))
            SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        elif action == "up":
            mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=up_flag, time=0, dwExtraInfo=0)
            inp = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi))
            SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        else:
            logging.warning(f"Unsupported mouse click action {action}")

    def handle_mouse_drag(self, x: float, y: float, action: str):
        try:
            x_val = float(x)
            y_val = float(y)
        except (TypeError, ValueError) as e:
            raise ValueError("Invalid mouse drag coordinates (could not convert to float)") from e

        if math.isnan(x_val) or math.isnan(y_val):
            raise ValueError("NaN coordinates not allowed")
        if not math.isfinite(x_val) or not math.isfinite(y_val):
            raise OverflowError("Infinite coordinates not allowed")

        x_val = max(0.0, min(1.0, x_val))
        y_val = max(0.0, min(1.0, y_val))
        self.update_screen_size()
        x_pixel = int(x_val * self.screen_width)
        y_pixel = int(y_val * self.screen_height)
        x_pixel = max(0, min(self.screen_width - 1, x_pixel))
        y_pixel = max(0, min(self.screen_height - 1, y_pixel))

        if action == "start":
            ctypes.windll.user32.SetCursorPos(x_pixel, y_pixel)
            mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN, time=0, dwExtraInfo=0)
            inp = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi))
            SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        elif action == "move":
            ctypes.windll.user32.SetCursorPos(x_pixel, y_pixel)
        elif action == "end":
            ctypes.windll.user32.SetCursorPos(x_pixel, y_pixel)
            mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP, time=0, dwExtraInfo=0)
            inp = INPUT(type=INPUT_MOUSE, ii=INPUT_UNION(mi=mi))
            SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        else:
            logging.warning(f"Unsupported drag action {action}")

    def handle_key_press(self, key: str):
        if not key:
            return
        if not isinstance(key, str):
            raise AttributeError("Key must be a string")

        key_lower = key.lower()
        if key_lower in SPECIAL_KEYS:
            vk_code = SPECIAL_KEYS[key_lower]
            ki_down = KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
            input_down = INPUT(type=INPUT_KEYBOARD, ii=INPUT_UNION(ki=ki_down))
            ki_up = KEYBDINPUT(wVk=vk_code, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
            input_up = INPUT(type=INPUT_KEYBOARD, ii=INPUT_UNION(ki=ki_up))
            inputs = (INPUT * 2)(input_down, input_up)
            SendInput(2, inputs, ctypes.sizeof(INPUT))
        else:
            for char in key:
                if ord(char) > 0xFFFF:
                    logging.warning(f"Ignoring unsupported unicode character (emoji): {char}")
                    continue
                ki_down = KEYBDINPUT(wVk=0, wScan=ord(char), dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
                input_down = INPUT(type=INPUT_KEYBOARD, ii=INPUT_UNION(ki=ki_down))
                ki_up = KEYBDINPUT(wVk=0, wScan=ord(char), dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
                input_up = INPUT(type=INPUT_KEYBOARD, ii=INPUT_UNION(ki=ki_up))
                inputs = (INPUT * 2)(input_down, input_up)
                SendInput(2, inputs, ctypes.sizeof(INPUT))
