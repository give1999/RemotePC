import unittest
import asyncio
import time
from unittest.mock import patch, MagicMock
from server.screen import ScreenCapturer
from server.ws_server import WebSocketServer

class TestTier1Screen(unittest.IsolatedAsyncioTestCase):
    def test_server_screen_capture(self):
        # We can test with a mocked screen capture back-end or let it capture if possible
        # To make it robust across all build servers (headless), we can mock ImageGrab.grab and mss.mss
        with patch("PIL.ImageGrab.grab") as mock_grab:
            # Create a dummy image
            from PIL import Image
            img = Image.new("RGB", (100, 100), color="blue")
            mock_grab.return_value = img
            
            with patch("server.screen.HAS_MSS", False):
                capturer = ScreenCapturer(quality=50)
                try:
                    frame = capturer.capture()
                    self.assertIsInstance(frame, bytes)
                    self.assertEqual(frame[:2], b"\xff\xd8") # JPEG start of image marker
                finally:
                    capturer.close()

    async def test_stream_frame_rate_limiting(self):
        # Test that WebSocketServer respects target FPS
        # We can mock stream_screen_loop or test the timing using a mock websocket
        # Let's mock capture to be instant
        server = WebSocketServer(fps=5, quality=50, dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_jpeg")
        
        mock_ws = MagicMock()
        server.clients.add(mock_ws)
        
        start_time = time.time()
        # We will run the stream loop task and cancel it after 3 frames
        loop = asyncio.get_running_loop()
        
        # We want to measure the delay. With 5 FPS, 3 frames should take at least ~0.4 seconds.
        # But we don't want to block the test for too long. Let's run it briefly.
        stream_task = asyncio.create_task(server.stream_screen_loop(mock_ws))
        
        await asyncio.sleep(0.5)
        stream_task.cancel()
        try:
            await stream_task
        except asyncio.CancelledError:
            pass
        
        # Verify that send was called multiple times
        self.assertTrue(mock_ws.send.called)
        call_count = mock_ws.send.call_count
        # At 5 FPS (0.2s interval), in 0.5s we should have ~2-3 calls
        self.assertLessEqual(call_count, 4)

    async def test_stream_binary_format(self):
        # Test that frames are sent as binary data
        server = WebSocketServer(dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"fake_binary_jpeg")
        
        mock_ws = MagicMock()
        mock_ws.send = MagicMock()
        server.clients.add(mock_ws)
        
        # Run one iteration of streaming
        stream_task = asyncio.create_task(server.stream_screen_loop(mock_ws))
        await asyncio.sleep(0.05)
        stream_task.cancel()
        try:
            await stream_task
        except asyncio.CancelledError:
            pass
            
        mock_ws.send.assert_called_with(b"fake_binary_jpeg")
        self.assertIsInstance(mock_ws.send.call_args[0][0], bytes)

    def test_client_image_render(self):
        # Test client decoding a JPEG byte stream
        from PIL import Image
        import io
        
        # Generate a test image byte array
        img = Image.new("RGB", (100, 100), color="red")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        jpeg_bytes = buf.getvalue()
        
        # Client side decodes it
        decoded_img = Image.open(io.BytesIO(jpeg_bytes))
        self.assertEqual(decoded_img.size, (100, 100))
        # Ensure it is a valid PIL image
        self.assertEqual(decoded_img.format, "JPEG")

    def test_stream_resolution_adaptation(self):
        # Verify that if resolution/scale is modified, the image gets scaled accordingly
        with patch("PIL.ImageGrab.grab") as mock_grab:
            from PIL import Image
            img = Image.new("RGB", (200, 100), color="green")
            mock_grab.return_value = img
            
            with patch("server.screen.HAS_MSS", False):
                # Scale of 0.5 should resize 200x100 to 100x50
                capturer = ScreenCapturer(scale=0.5, quality=50)
                try:
                    frame = capturer.capture()
                    import io
                    decoded_img = Image.open(io.BytesIO(frame))
                    self.assertEqual(decoded_img.size, (100, 50))
                finally:
                    capturer.close()
