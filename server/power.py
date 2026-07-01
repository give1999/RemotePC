import subprocess
import logging

class PowerManager:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        logging.info("PowerManager initialized")

    def execute_command(self, command: str) -> bool:
        logging.info(f"Received power command {command}")
        
        cmd_args = []
        if command == "shutdown":
            cmd_args = ["shutdown", "/s", "/t", "0"]
        elif command == "reboot":
            cmd_args = ["shutdown", "/r", "/t", "0"]
        elif command == "sleep":
            cmd_args = ["powershell", "-Command", "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"]
        elif command == "lock":
            cmd_args = ["rundll32.exe", "user32.dll,LockWorkStation"]
        else:
            logging.error(f"Unknown power command {command}")
            return False

        if self.dry_run:
            logging.info(f"Dry run enabled. Suppressing execution of command: {' '.join(cmd_args)}")
            return True

        try:
            logging.info(f"Executing system command: {' '.join(cmd_args)}")
            subprocess.run(cmd_args, check=True, shell=False)
            return True
        except Exception as e:
            logging.error(f"Failed to execute power command {command}: {e}")
            return False
