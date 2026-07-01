import threading
import sys
import ctypes

class InputEventLog:
    def __init__(self):
        self.events = []
        self.lock = threading.Lock()

    def log(self, event_type, **kwargs):
        with self.lock:
            self.events.append({"type": event_type, **kwargs})

    def get_events(self):
        with self.lock:
            return list(self.events)

    def clear(self):
        with self.lock:
            self.events.clear()

event_log = InputEventLog()

class MockPyAutoGUI:
    def __init__(self, log):
        self.log = log
        self.FAILSAFE = True
        self.PAUSE = 0.1

    def moveTo(self, x, y, duration=0.0):
        self.log.log("mouse_move", x=x, y=y, duration=duration)

    def click(self, x=None, y=None, button="left"):
        self.log.log("mouse_click", x=x, y=y, button=button)

    def doubleClick(self, x=None, y=None, button="left"):
        self.log.log("mouse_double_click", x=x, y=y, button=button)

    def mouseDown(self, x=None, y=None, button="left"):
        self.log.log("mouse_down", x=x, y=y, button=button)

    def mouseUp(self, x=None, y=None, button="left"):
        self.log.log("mouse_up", x=x, y=y, button=button)

    def dragTo(self, x, y, duration=0.0, button="left"):
        self.log.log("mouse_drag", x=x, y=y, duration=duration, button=button)

    def write(self, text, interval=0.0):
        self.log.log("keyboard_write", text=text, interval=interval)

    def press(self, keys):
        self.log.log("keyboard_press", keys=keys)

    def keyDown(self, key):
        self.log.log("keyboard_down", key=key)

    def keyUp(self, key):
        self.log.log("keyboard_up", key=key)

    def size(self):
        return 1920, 1080

class MockMouse:
    def __init__(self, log):
        self.log = log

    def move(self, x, y, absolute=True, duration=0):
        self.log.log("mouse_move", x=x, y=y, absolute=absolute, duration=duration)

    def click(self, button="left"):
        self.log.log("mouse_click", button=button)

    def double_click(self, button="left"):
        self.log.log("mouse_double_click", button=button)

    def press(self, button="left"):
        self.log.log("mouse_down", button=button)

    def release(self, button="left"):
        self.log.log("mouse_up", button=button)

    def drag(self, start_x, start_y, end_x, end_y, absolute=True, duration=0):
        self.log.log("mouse_drag", start_x=start_x, start_y=start_y, end_x=end_x, end_y=end_y, absolute=absolute, duration=duration)

class MockKeyboard:
    def __init__(self, log):
        self.log = log

    def write(self, text, delay=0):
        self.log.log("keyboard_write", text=text, delay=delay)

    def press(self, key):
        self.log.log("keyboard_down", key=key)

    def release(self, key):
        self.log.log("keyboard_up", key=key)

    def send(self, key):
        self.log.log("keyboard_press", key=key)

    def press_and_release(self, hotkey):
        self.log.log("keyboard_hotkey", hotkey=hotkey)

def patch_modules():
    pyautogui_mock = MockPyAutoGUI(event_log)
    mouse_mock = MockMouse(event_log)
    keyboard_mock = MockKeyboard(event_log)

    sys.modules["pyautogui"] = pyautogui_mock
    sys.modules["mouse"] = mouse_mock
    sys.modules["keyboard"] = keyboard_mock

    return pyautogui_mock, mouse_mock, keyboard_mock

def unpatch_modules():
    for mod in ["pyautogui", "mouse", "keyboard"]:
        if mod in sys.modules:
            del sys.modules[mod]

class MockFunc:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = []
        self.restype = None

    def __call__(self, *args, **kwargs):
        return self.callback(*args, **kwargs)

def patch_ctypes():
    if not hasattr(ctypes, "windll"):
        class Dummy:
            pass
        ctypes.windll = Dummy()
        ctypes.windll.user32 = Dummy()

        def mock_set_cursor_pos(x, y):
            event_log.log("mouse_move", x=x, y=y)
            return 1

        def mock_get_system_metrics(index):
            if index == 0:
                return 1920
            elif index == 1:
                return 1080
            return 0

        def mock_send_input(nInputs, pInputs, cbSize):
            try:
                for i in range(nInputs):
                    inp = pInputs[i]
                    if inp.type == 0:
                        mi = inp.ii.mi
                        event_log.log("mouse_input_struct", flags=mi.dwFlags, dx=mi.dx, dy=mi.dy)
                    elif inp.type == 1:
                        ki = inp.ii.ki
                        event_log.log("keyboard_input_struct", flags=ki.dwFlags, wVk=ki.wVk, wScan=ki.wScan)
            except Exception:
                event_log.log("send_input_raw", nInputs=nInputs)
            return nInputs

        ctypes.windll.user32.SetCursorPos = MockFunc(mock_set_cursor_pos)
        ctypes.windll.user32.GetSystemMetrics = MockFunc(mock_get_system_metrics)
        ctypes.windll.user32.SendInput = MockFunc(mock_send_input)
    else:
        def mock_set_cursor_pos(x, y):
            event_log.log("mouse_move", x=x, y=y)
            return 1

        def mock_get_system_metrics(index):
            if index == 0:
                return 1920
            elif index == 1:
                return 1080
            return 0

        def mock_send_input(nInputs, pInputs, cbSize):
            try:
                for i in range(nInputs):
                    inp = pInputs[i]
                    if inp.type == 0:
                        mi = inp.ii.mi
                        event_log.log("mouse_input_struct", flags=mi.dwFlags, dx=mi.dx, dy=mi.dy)
                    elif inp.type == 1:
                        ki = inp.ii.ki
                        event_log.log("keyboard_input_struct", flags=ki.dwFlags, wVk=ki.wVk, wScan=ki.wScan)
            except Exception:
                event_log.log("send_input_raw", nInputs=nInputs)
            return nInputs

        ctypes.windll.user32.SetCursorPos = MockFunc(mock_set_cursor_pos)
        ctypes.windll.user32.GetSystemMetrics = MockFunc(mock_get_system_metrics)
        ctypes.windll.user32.SendInput = MockFunc(mock_send_input)
