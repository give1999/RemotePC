import unittest
import time
from unittest.mock import patch, MagicMock
from server.input_emulation import InputEmulator

class TestTier2Input(unittest.TestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_out_of_bounds(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test out of bounds coordinate < 0.0 (should clamp to 0)
        emulator.handle_mouse_move(-0.5, -0.2)
        mock_set_pos.assert_called_with(0, 0)
        
        # Test out of bounds coordinate > 1.0 (should clamp to width-1, height-1)
        mock_set_pos.reset_mock()
        emulator.handle_mouse_move(1.5, 2.0)
        mock_set_pos.assert_called_with(1919, 1079)

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_missing_actions(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Sending "move" action without "start" should not call SendInput (no drag button pressed),
        # but it should still move the mouse cursor
        emulator.handle_mouse_drag(0.5, 0.5, "move")
        mock_set_pos.assert_called_once_with(960, 540)
        self.assertFalse(mock_send_input.called)
        
        # Same for sending "end" without "start" (it should still move the mouse and call mouse-up)
        mock_set_pos.reset_mock()
        mock_send_input.reset_mock()
        emulator.handle_mouse_drag(0.6, 0.6, "end")
        mock_set_pos.assert_called_once_with(1152, 648)
        self.assertTrue(mock_send_input.called)

    @patch("server.input_emulation.SendInput")
    def test_keyboard_unicode_emojis(self, mock_send_input):
        emulator = InputEmulator()
        
        # Pass unsupported character (emoji: 😊 with ord = 128522)
        # It should be filtered out by our new logic and not raise ctypes ArgumentError
        try:
            emulator.handle_key_press("😊")
        except Exception as e:
            self.fail(f"Emoji key press raised an exception: {e}")
            
        self.assertFalse(mock_send_input.called)
        
        # A mixed string "A😊B" should send "A" and "B" but skip "😊"
        mock_send_input.reset_mock()
        emulator.handle_key_press("A😊B")
        self.assertEqual(mock_send_input.call_count, 2) # A (down+up) and B (down+up) are separate SendInput calls

    @patch("server.input_emulation.SendInput")
    def test_keyboard_rapid_input(self, mock_send_input):
        emulator = InputEmulator()
        
        # Simulate rapid key presses
        keys = ["H", "e", "l", "l", "o"]
        for key in keys:
            emulator.handle_key_press(key)
            
        self.assertEqual(mock_send_input.call_count, 5)

    @patch("server.input_emulation.SendInput")
    def test_mouse_double_click_timing(self, mock_send_input):
        # Double click requires two clicks in rapid succession.
        # We verify that sending two click events rapidly works and processes correctly.
        emulator = InputEmulator()
        
        # First click
        emulator.handle_mouse_click("left", "click")
        # Simulate tiny pause
        time.sleep(0.01)
        # Second click
        emulator.handle_mouse_click("left", "click")
        
        self.assertEqual(mock_send_input.call_count, 2)
        # Check that both clicks were left clicks (nInputs = 2 each)
        for call in mock_send_input.call_args_list:
            self.assertEqual(call[0][0], 2)
