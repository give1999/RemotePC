import unittest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
from server.screen import ScreenCapturer
from server.ws_server import WebSocketServer

# Client-side frame receiver simulator
class ClientFrameConsumer:
    def __init__(self):
        self.last_valid_frame = b"initial_placeholder"
        self.skipped_count = 0

    def consume(self, frame_bytes: bytes) -> bytes:
        if not frame_bytes:
            self.skipped_count += 1
            return self.last_valid_frame
        self.last_valid_frame = frame_bytes
        return frame_bytes

class TestTier2Screen(unittest.IsolatedAsyncioTestCase):
    def test_stream_huge_display_resolution(self):
        # Verify 4K image capture doesn't cause errors
        from PIL import Image
        img = Image.new("RGB", (3840, 2160), color="blue")
        
        with patch("PIL.ImageGrab.grab") as mock_grab:
            mock_grab.return_value = img
            with patch("server.screen.HAS_MSS", False):
                capturer = ScreenCapturer(quality=50)
                try:
                    frame = capturer.capture()
                    self.assertIsInstance(frame, bytes)
                    self.assertTrue(len(frame) > 0)
                finally:
                    capturer.close()

    def test_stream_zero_byte_frame(self):
        # Verify client skips empty/zero-byte frames and displays the previous one
        consumer = ClientFrameConsumer()
        
        # Initial frame (valid)
        frame1 = consumer.consume(b"jpeg_frame_data_1")
        self.assertEqual(frame1, b"jpeg_frame_data_1")
        self.assertEqual(consumer.skipped_count, 0)
        
        # Second frame is empty/corrupt
        frame2 = consumer.consume(b"")
        self.assertEqual(frame2, b"jpeg_frame_data_1") # returned previous frame
        self.assertEqual(consumer.skipped_count, 1)

        # Third frame is valid
        frame3 = consumer.consume(b"jpeg_frame_data_3")
        self.assertEqual(frame3, b"jpeg_frame_data_3")
        self.assertEqual(consumer.skipped_count, 1)

    def test_stream_high_latency_adaptation(self):
        # High network ping adaptation logic simulation
        class AdaptiveScreenCapturer(ScreenCapturer):
            def adjust_for_latency(self, ping_ms: float):
                if ping_ms > 200:
                    self.quality = 30
                elif ping_ms > 100:
                    self.quality = 50
                else:
                    self.quality = 70

        capturer = AdaptiveScreenCapturer(quality=70)
        capturer.adjust_for_latency(250) # High ping
        self.assertEqual(capturer.quality, 30)
        
        capturer.adjust_for_latency(50) # Low ping
        self.assertEqual(capturer.quality, 70)

    def test_stream_multiple_monitors(self):
        # Verify monitor index 1 is used for primary screen
        with patch("mss.mss", create=True) as mock_mss_class:
            mock_sct = MagicMock()
            # mock monitors: index 0 is full screen, index 1 is primary monitor
            mock_sct.monitors = [{"left": 0, "top": 0, "width": 3840, "height": 1080},
                                 {"left": 0, "top": 0, "width": 1920, "height": 1080}]
            mock_sct.grab.return_value = MagicMock()
            mock_mss_class.return_value = mock_sct
            
            with patch("server.screen.HAS_MSS", True):
                capturer = ScreenCapturer()
                try:
                    with patch("numpy.array") as mock_arr, patch("cv2.cvtColor") as mock_cvt, patch("cv2.imencode") as mock_enc:
                        mock_enc.return_value = (True, MagicMock(tobytes=lambda: b"jpeg_bytes"))
                        capturer.capture()
                        
                    # Assert it grabbed monitor 1 (index 1)
                    mock_sct.grab.assert_called_with(mock_sct.monitors[1])
                finally:
                    capturer.close()

    def test_stream_uac_prompt_blackout(self):
        # Simulate a permission/OS error when capturing screen (like active UAC dialog)
        with patch("PIL.ImageGrab.grab") as mock_grab:
            # UAC window causes OSError or similar on capture
            mock_grab.side_effect = OSError("The handle is invalid")
            
            with patch("server.screen.HAS_MSS", False):
                capturer = ScreenCapturer()
                try:
                    with self.assertRaises(OSError):
                        capturer.capture()
                finally:
                    capturer.close()
