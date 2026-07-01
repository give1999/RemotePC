import logging
import cv2
import numpy as np
import sys
import ctypes
import threading
from PIL import ImageGrab

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception as e:
        logging.warning(f"Failed to set DPI awareness via shcore: {e}")
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception as e2:
            logging.warning(f"Failed to set DPI awareness via user32: {e2}")

try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False
    logging.warning("mss is not installed. Will fall back to PIL ImageGrab.")

class ScreenCapturer:
    def __init__(self, quality=70, scale=1.0):
        self.quality = quality
        self.scale = scale
        self.sct = None
        self.lock = threading.Lock()
        if HAS_MSS:
            try:
                self.sct = mss.mss()
            except Exception as e:
                logging.error(f"Failed to initialize mss: {e}")
                self.sct = None

    def capture(self) -> bytes:
        with self.lock:
            try:
                if HAS_MSS and self.sct:
                    if len(self.sct.monitors) >= 2:
                        monitor = self.sct.monitors[1]
                    elif len(self.sct.monitors) >= 1:
                        monitor = self.sct.monitors[0]
                    else:
                        raise IndexError("No monitors available in mss")
                    sct_img = self.sct.grab(monitor)
                    img = np.array(sct_img)
                    img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
                else:
                    monitor = {"left": 0, "top": 0}
                    img_pil = ImageGrab.grab()
                    img = np.array(img_pil)
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

                # Draw the cursor on the captured image
                try:
                    import win32gui
                    flags, hcursor, (cx, cy) = win32gui.GetCursorInfo()
                    if flags == 1:  # CURSOR_SHOWING
                        if HAS_MSS and self.sct:
                            if len(self.sct.monitors) >= 2:
                                current_monitor = self.sct.monitors[1]
                            elif len(self.sct.monitors) >= 1:
                                current_monitor = self.sct.monitors[0]
                            else:
                                current_monitor = {"left": 0, "top": 0}
                        else:
                            current_monitor = {"left": 0, "top": 0}

                        rx = cx - current_monitor.get("left", 0)
                        ry = cy - current_monitor.get("top", 0)

                        # Draw standard arrow cursor
                        arrow_pts = np.array([
                            [rx, ry],
                            [rx, ry + 15],
                            [rx + 4, ry + 11],
                            [rx + 7, ry + 17],
                            [rx + 9, ry + 16],
                            [rx + 6, ry + 10],
                            [rx + 11, ry + 10]
                        ], dtype=np.int32)

                        cv2.fillPoly(img, [arrow_pts], (255, 255, 255))
                        cv2.polylines(img, [arrow_pts], isClosed=True, color=(0, 0, 0), thickness=1)
                except Exception:
                    pass

                if self.scale != 1.0:
                    width = int(img.shape[1] * self.scale)
                    height = int(img.shape[0] * self.scale)
                    img = cv2.resize(img, (width, height), interpolation=cv2.INTER_AREA)

                result, buffer = cv2.imencode('.jpg', img, [int(cv2.IMWRITE_JPEG_QUALITY), self.quality])
                if not result:
                    raise RuntimeError("OpenCV JPEG encoding failed")
                return buffer.tobytes()
            except Exception as e:
                logging.error(f"Error capturing screen: {e}")
                raise e

    def close(self):
        with self.lock:
            if self.sct:
                try:
                    self.sct.close()
                except Exception:
                    pass
