import os
import sys
import json
import datetime
import subprocess

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LOG_PATH = os.path.join(PROJECT_ROOT, "power_commands.log")

_original_system = os.system
_original_run = subprocess.run
_original_call = getattr(subprocess, "call", None)

def is_dry_run():
    return os.environ.get("DRY_RUN") == "1"

def log_power_command(command):
    timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    entry = {"timestamp": timestamp, "command": command}
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as e:
        sys.stderr.write(f"Failed to write log: {e}\n")

def shutdown():
    if is_dry_run():
        log_power_command("shutdown")
        return True
    if sys.platform == "win32":
        return os.system("shutdown /s /t 0") == 0
    else:
        return os.system("shutdown -h now") == 0

def reboot():
    if is_dry_run():
        log_power_command("reboot")
        return True
    if sys.platform == "win32":
        return os.system("shutdown /r /t 0") == 0
    else:
        return os.system("shutdown -r now") == 0

def sleep():
    if is_dry_run():
        log_power_command("sleep")
        return True
    if sys.platform == "win32":
        return os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0") == 0
    else:
        return os.system("systemctl suspend") == 0

def lock():
    if is_dry_run():
        log_power_command("lock")
        return True
    if sys.platform == "win32":
        import ctypes
        try:
            return ctypes.windll.user32.LockWorkStation() != 0
        except Exception:
            return False
    else:
        return False

def _extract_cmd_str(*args, **kwargs):
    if args:
        if isinstance(args[0], list):
            return " ".join(str(x) for x in args[0]).lower()
        return str(args[0]).lower()
    elif "args" in kwargs:
        if isinstance(kwargs["args"], list):
            return " ".join(str(x) for x in kwargs["args"]).lower()
        return str(kwargs["args"]).lower()
    return ""

def patched_system(command):
    cmd_str = str(command).lower()
    if is_dry_run() and any(x in cmd_str for x in ["shutdown", "suspend", "setsuspendstate", "lockworkstation"]):
        if "shutdown /r" in cmd_str or "-r" in cmd_str:
            log_power_command("reboot")
        elif "shutdown" in cmd_str:
            log_power_command("shutdown")
        elif "setsuspendstate" in cmd_str:
            log_power_command("sleep")
        elif "lockworkstation" in cmd_str:
            log_power_command("lock")
        else:
            log_power_command(cmd_str)
        return 0
    return _original_system(command)

def patched_run(*args, **kwargs):
    cmd_str = _extract_cmd_str(*args, **kwargs)
    if is_dry_run() and any(x in cmd_str for x in ["shutdown", "suspend", "setsuspendstate", "lockworkstation"]):
        if "shutdown /r" in cmd_str or "-r" in cmd_str:
            log_power_command("reboot")
        elif "shutdown" in cmd_str:
            log_power_command("shutdown")
        elif "setsuspendstate" in cmd_str:
            log_power_command("sleep")
        elif "lockworkstation" in cmd_str:
            log_power_command("lock")
        else:
            log_power_command(cmd_str)
        orig_args = args[0] if args else kwargs.get("args")
        return subprocess.CompletedProcess(args=orig_args, returncode=0)
    return _original_run(*args, **kwargs)

def patched_call(*args, **kwargs):
    cmd_str = _extract_cmd_str(*args, **kwargs)
    if is_dry_run() and any(x in cmd_str for x in ["shutdown", "suspend", "setsuspendstate", "lockworkstation"]):
        if "shutdown /r" in cmd_str or "-r" in cmd_str:
            log_power_command("reboot")
        elif "shutdown" in cmd_str:
            log_power_command("shutdown")
        elif "setsuspendstate" in cmd_str:
            log_power_command("sleep")
        elif "lockworkstation" in cmd_str:
            log_power_command("lock")
        else:
            log_power_command(cmd_str)
        return 0
    if _original_call:
        return _original_call(*args, **kwargs)
    return 0

def patch_system_calls():
    os.system = patched_system
    subprocess.run = patched_run
    if _original_call:
        subprocess.call = patched_call

def unpatch_system_calls():
    os.system = _original_system
    subprocess.run = _original_run
    if _original_call:
        subprocess.call = _original_call
