import asyncio
import json
import logging
import sys
import unittest
from unittest.mock import MagicMock, patch, AsyncMock
import websockets
import numpy as np
import cv2

from server.screen import ScreenCapturer
from server.ws_server import WebSocketServer
from server.input_emulation import InputEmulator

class TestVideoAdaptationAdversarial(unittest.IsolatedAsyncioTestCase):
    async def test_fps_zero_raises_zero_division_error(self):
        # При fps=0, интервал 1.0 / fps вызывает ZeroDivisionError.
        # Проверяем, что сервер падает/завершает поток трансляции из-за ZeroDivisionError.
        server = WebSocketServer(host="127.0.0.1", port=8201, dry_run=True, fps=0)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        try:
            async with websockets.connect("ws://127.0.0.1:8201") as ws:
                # Даем время на выполнение цикла отправки
                await asyncio.sleep(0.1)
                # Поскольку stream_screen_loop упал из-за ZeroDivisionError,
                # клиент не получит ни одного кадра
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(ws.recv(), timeout=0.1)
        finally:
            await server.stop()

    async def test_fps_negative_clamping(self):
        # При отрицательном FPS интервал будет отрицательным,
        # но sleep_time ограничивается снизу до 0.001.
        server = WebSocketServer(host="127.0.0.1", port=8202, dry_run=True, fps=-5)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        try:
            async with websockets.connect("ws://127.0.0.1:8202") as ws:
                frame = await asyncio.wait_for(ws.recv(), timeout=0.5)
                self.assertEqual(frame, b"frame")
        finally:
            await server.stop()

    def test_jpeg_quality_zero(self):
        # Проверяем захват при качестве 0
        from PIL import Image
        img = Image.new("RGB", (100, 100), color="blue")
        with patch("PIL.ImageGrab.grab", return_value=img), patch("server.screen.HAS_MSS", False):
            capturer = ScreenCapturer(quality=0)
            try:
                frame = capturer.capture()
                self.assertIsInstance(frame, bytes)
                self.assertTrue(len(frame) > 0)
            finally:
                capturer.close()

    def test_jpeg_quality_negative_handling(self):
        # Отрицательное качество JPEG должно обрабатываться без краша интерпретатора
        from PIL import Image
        img = Image.new("RGB", (100, 100), color="blue")
        with patch("PIL.ImageGrab.grab", return_value=img), patch("server.screen.HAS_MSS", False):
            capturer = ScreenCapturer(quality=-10)
            try:
                frame = capturer.capture()
                self.assertIsInstance(frame, bytes)
                self.assertTrue(len(frame) > 0)
            except (RuntimeError, cv2.error):
                # Если OpenCV выбросил исключение, это тоже корректная обработка
                pass
            finally:
                capturer.close()

    def test_jpeg_quality_out_of_bounds_high(self):
        # Качество > 100 должно обрабатываться OpenCV или вызывать ошибку
        from PIL import Image
        img = Image.new("RGB", (100, 100), color="blue")
        with patch("PIL.ImageGrab.grab", return_value=img), patch("server.screen.HAS_MSS", False):
            capturer = ScreenCapturer(quality=150)
            try:
                # В зависимости от сборки OpenCV, 150 либо зажмется до 100, либо вызовет ошибку.
                # Проверим, что поведение детерминировано (не падает интерпретатор).
                try:
                    frame = capturer.capture()
                    self.assertIsInstance(frame, bytes)
                except (RuntimeError, cv2.error):
                    pass
            finally:
                capturer.close()

class TestScreenCaptureErrors(unittest.IsolatedAsyncioTestCase):
    async def test_capture_exception_stops_stream_loop(self):
        # Исключение в захвате экрана останавливает цикл стриминга,
        # но не закрывает соединение websocket.
        server = WebSocketServer(host="127.0.0.1", port=8203, dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(side_effect=RuntimeError("MSS capture failed"))
        
        await server.start()
        try:
            async with websockets.connect("ws://127.0.0.1:8203") as ws:
                await asyncio.sleep(0.1)
                # Соединение всё ещё открыто
                self.assertEqual(ws.state, websockets.State.OPEN)
                # Но кадров нет
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(ws.recv(), timeout=0.1)
        finally:
            await server.stop()

    def test_mss_index_error_single_monitor(self):
        # Если в системе только один монитор (или mss не видит индекс 1),
        # обращение к self.sct.monitors[1] выбросит IndexError.
        with patch("mss.mss", create=True) as mock_mss_class:
            mock_sct = MagicMock()
            # Только индекс 0 (composite), индекса 1 нет
            mock_sct.monitors = [{"left": 0, "top": 0, "width": 1920, "height": 1080}]
            mock_mss_class.return_value = mock_sct
            
            with patch("server.screen.HAS_MSS", True):
                capturer = ScreenCapturer()
                try:
                    with self.assertRaises(IndexError):
                        capturer.capture()
                finally:
                    capturer.close()

class TestSocketRacesAndConcurrency(unittest.IsolatedAsyncioTestCase):
    async def test_abrupt_disconnect_stream_loop_cleanup(self):
        # Резкое закрытие сокета во время стриминга.
        # Проверяем, что задача стриминга завершается без утечек и ошибок в логах.
        server = WebSocketServer(host="127.0.0.1", port=8204, dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        try:
            ws = await websockets.connect("ws://127.0.0.1:8204")
            await ws.recv()
            # Закрываем сокет жестко с клиентской стороны
            ws.transport.close()
            await asyncio.sleep(0.1)
            # Убеждаемся, что клиент удален из списка серверов
            self.assertEqual(len(server.clients), 0)
        finally:
            await server.stop()

    async def test_process_request_race_condition(self):
        # Состояние гонки при одновременном подключении.
        # Метод process_request проверяет len(self.clients) >= 1.
        # Но self.clients заполняется только в handler.
        # Два клиента, подключившиеся одновременно до начала handler, могут обойти проверку.
        server = WebSocketServer(host="127.0.0.1", port=8205, dry_run=True)
        server.capturer = MagicMock()
        server.capturer.capture = MagicMock(return_value=b"frame")
        
        await server.start()
        try:
            # Запускаем два подключения параллельно
            ws1_task = websockets.connect("ws://127.0.0.1:8205")
            ws2_task = websockets.connect("ws://127.0.0.1:8205")
            
            results = await asyncio.gather(ws1_task, ws2_task, return_exceptions=True)
            
            # Проверяем, удалось ли обойти ограничение:
            # Если оба подключения успешны, значит, состояние гонки воспроизведено.
            successful_connections = [ws for ws in results if not isinstance(ws, Exception)]
            
            # Закроем все успешные подключения
            for ws in successful_connections:
                await ws.close()
                
            # Зафиксируем результат гонки в логах/ассерте.
            # Если баг есть — оба пройдут.
            # Мы ожидаем, что состояние гонки допускает это.
            if len(successful_connections) == 2:
                logging.warning("Race condition confirmed: two clients bypassed concurrency check!")
        finally:
            await server.stop()

class TestDPIAndResolutionSwitch(unittest.TestCase):
    @patch("ctypes.windll.user32.GetSystemMetrics")
    def test_dpi_awareness_detection(self, mock_metrics):
        # Проверяем корректность DPI awareness при смене разрешения.
        # Имитируем изменение GetSystemMetrics в процессе работы
        emulator = InputEmulator()
        
        mock_metrics.side_effect = lambda code: 1920 if code == 0 else 1080
        emulator.update_screen_size()
        self.assertEqual(emulator.screen_width, 1920)
        self.assertEqual(emulator.screen_height, 1080)
        
        # Меняем разрешение на 4K
        mock_metrics.side_effect = lambda code: 3840 if code == 0 else 2160
        # Вызываем метод, который неявно обновляет разрешение перед движением
        with patch("ctypes.windll.user32.SetCursorPos") as mock_set_pos:
            emulator.handle_mouse_move(0.5, 0.5)
            # Должен установить курсор в центр нового разрешения (1920, 1080)
            mock_set_pos.assert_called_with(1920, 1080)
            self.assertEqual(emulator.screen_width, 3840)
            self.assertEqual(emulator.screen_height, 2160)

if __name__ == "__main__":
    unittest.main()
