import unittest
from unittest.mock import patch, MagicMock
from server.input_emulation import InputEmulator

class TestTier1Input(unittest.TestCase):
    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_move_relative(self, mock_metrics, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Test relative coordinate mapping: 0.5, 0.5 -> 960, 540
        emulator.handle_mouse_move(0.5, 0.5)
        mock_set_pos.assert_called_once_with(960, 540)
        
        # Test relative coordinate mapping: 0.25, 0.75 -> 480, 810
        mock_set_pos.reset_mock()
        emulator.handle_mouse_move(0.25, 0.75)
        mock_set_pos.assert_called_once_with(480, 810)

    @patch("server.input_emulation.SendInput")
    def test_mouse_click_actions(self, mock_send_input):
        emulator = InputEmulator()
        
        # Test click action (triggers two events: down and up)
        emulator.handle_mouse_click("left", "click")
        self.assertTrue(mock_send_input.called)
        self.assertEqual(mock_send_input.call_args[0][0], 2) # nInputs = 2
        
        # Test down action (triggers one event: down)
        mock_send_input.reset_mock()
        emulator.handle_mouse_click("right", "down")
        self.assertTrue(mock_send_input.called)
        self.assertEqual(mock_send_input.call_args[0][0], 1) # nInputs = 1

        # Test up action (triggers one event: up)
        mock_send_input.reset_mock()
        emulator.handle_mouse_click("right", "up")
        self.assertTrue(mock_send_input.called)
        self.assertEqual(mock_send_input.call_args[0][0], 1) # nInputs = 1

    @patch("ctypes.windll.user32.SetCursorPos")
    @patch("server.input_emulation.SendInput")
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_mouse_drag_sequence(self, mock_metrics, mock_send_input, mock_set_pos):
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator = InputEmulator()
        
        # Drag start: moves cursor and sends left mouse down
        emulator.handle_mouse_drag(0.1, 0.2, "start")
        mock_set_pos.assert_called_with(192, 216)
        self.assertEqual(mock_send_input.call_count, 1)
        
        # Drag move: only moves cursor
        mock_send_input.reset_mock()
        mock_set_pos.reset_mock()
        emulator.handle_mouse_drag(0.3, 0.4, "move")
        mock_set_pos.assert_called_with(576, 432)
        self.assertEqual(mock_send_input.call_count, 0)
        
        # Drag end: moves cursor and sends left mouse up
        mock_send_input.reset_mock()
        mock_set_pos.reset_mock()
        emulator.handle_mouse_drag(0.5, 0.6, "end")
        mock_set_pos.assert_called_with(960, 648)
        self.assertEqual(mock_send_input.call_count, 1)

    @patch("server.input_emulation.SendInput")
    def test_keyboard_char_press(self, mock_send_input):
        emulator = InputEmulator()
        
        # Test character input "a"
        emulator.handle_key_press("a")
        self.assertTrue(mock_send_input.called)
        args = mock_send_input.call_args[0]
        self.assertEqual(args[0], 2) # down and up
        inputs = args[1]
        self.assertEqual(inputs[0].ii.ki.wScan, ord("a"))
        # Unicode flag is 0x0004
        self.assertTrue(inputs[0].ii.ki.dwFlags & 0x0004)

    @patch("server.input_emulation.SendInput")
    def test_keyboard_special_keys(self, mock_send_input):
        emulator = InputEmulator()
        
        # Test enter key (0x0D)
        emulator.handle_key_press("enter")
        self.assertTrue(mock_send_input.called)
        args = mock_send_input.call_args[0]
        inputs = args[1]
        self.assertEqual(inputs[0].ii.ki.wVk, 0x0D)
        self.assertEqual(inputs[0].ii.ki.wScan, 0) # Virtual key, not scan code
        
        # Test escape key (0x1B)
        mock_send_input.reset_mock()
        emulator.handle_key_press("esc")
        self.assertTrue(mock_send_input.called)
        args = mock_send_input.call_args[0]
        inputs = args[1]
        self.assertEqual(inputs[0].ii.ki.wVk, 0x1B)
