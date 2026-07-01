import unittest
import os
import json
from unittest.mock import patch, MagicMock
from server.power import PowerManager
from tests.mocks import power_controller

class TestTier1Power(unittest.TestCase):
    def setUp(self):
        # Clear log file before tests
        if os.path.exists(power_controller.LOG_PATH):
            try:
                os.remove(power_controller.LOG_PATH)
            except Exception:
                pass

    def tearDown(self):
        if os.path.exists(power_controller.LOG_PATH):
            try:
                os.remove(power_controller.LOG_PATH)
            except Exception:
                pass

    def test_power_shutdown_command(self):
        # Test dry-run execution
        pm = PowerManager(dry_run=True)
        self.assertTrue(pm.execute_command("shutdown"))
        
        # Test actual system execution using mock
        pm_real = PowerManager(dry_run=False)
        with patch("subprocess.run") as mock_run:
            self.assertTrue(pm_real.execute_command("shutdown"))
            mock_run.assert_called_once_with(["shutdown", "/s", "/t", "0"], check=True, shell=False)

    def test_power_reboot_command(self):
        # Test dry-run execution
        pm = PowerManager(dry_run=True)
        self.assertTrue(pm.execute_command("reboot"))
        
        # Test actual system execution using mock
        pm_real = PowerManager(dry_run=False)
        with patch("subprocess.run") as mock_run:
            self.assertTrue(pm_real.execute_command("reboot"))
            mock_run.assert_called_once_with(["shutdown", "/r", "/t", "0"], check=True, shell=False)

    def test_power_sleep_command(self):
        # Test dry-run execution
        pm = PowerManager(dry_run=True)
        self.assertTrue(pm.execute_command("sleep"))
        
        # Test actual system execution using mock
        pm_real = PowerManager(dry_run=False)
        with patch("subprocess.run") as mock_run:
            self.assertTrue(pm_real.execute_command("sleep"))
            mock_run.assert_called_once_with(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], check=True, shell=False)

    def test_power_lock_command(self):
        # Test dry-run execution
        pm = PowerManager(dry_run=True)
        self.assertTrue(pm.execute_command("lock"))
        
        # Test actual system execution using mock
        pm_real = PowerManager(dry_run=False)
        with patch("subprocess.run") as mock_run:
            self.assertTrue(pm_real.execute_command("lock"))
            mock_run.assert_called_once_with(["rundll32.exe", "user32.dll,LockWorkStation"], check=True, shell=False)

    def test_power_dry_run_log(self):
        # Verify the mock power_controller writes correct JSON logs
        os.environ["DRY_RUN"] = "1"
        self.assertTrue(power_controller.shutdown())
        
        self.assertTrue(os.path.exists(power_controller.LOG_PATH))
        with open(power_controller.LOG_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
        self.assertEqual(len(lines), 1)
        log_entry = json.loads(lines[0])
        self.assertEqual(log_entry["command"], "shutdown")
        self.assertTrue("timestamp" in log_entry)
