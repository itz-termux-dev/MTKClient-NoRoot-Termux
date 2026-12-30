#!/usr/bin/env python3
# Termux USB Bridge Wrapper for MTKClient-NoRoot-Termux
# Pre-warms bytecode/runner before polling, detects BROM USB address,
# requests permission via termux-usb -r -e, and immediately execs mtk_cli.py.

import json
import os
import py_compile
import re
import shlex
import subprocess
import sys
import tempfile
import time

USB_ADDR_RE = re.compile(r"/dev/bus/usb/\d+/\d+")


def list_usb_addresses():
    output = subprocess.check_output(["termux-usb", "-l"], text=True).strip()
    found = []
    try:
        parsed = json.loads(output)
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, str) and USB_ADDR_RE.fullmatch(item.strip()):
                    found.append(item.strip())
    except Exception:
        pass
    for match in USB_ADDR_RE.findall(output):
        if match not in found:
            found.append(match)
    return found


def prewarm_scripts(repo_dir, cli_path):
    """Pre-compile bytecode for mtk.py and mtk_cli.py before BROM polling starts."""
    for target in (os.path.abspath(__file__), cli_path):
        try:
            if os.path.isfile(target):
                py_compile.compile(target, doraise=False)
        except Exception:
            pass


def write_usb_runner_script(repo_dir, cli_path, py, forwarded_args):
    quoted_args = " ".join(shlex.quote(a) for a in forwarded_args)
    runner_dir = os.path.join(repo_dir, ".termux_usb_runner")
    os.makedirs(runner_dir, exist_ok=True)
    runner_path = os.path.join(runner_dir, "run_mtk_cli.sh")
    lines = [
        "#!/data/data/com.termux/files/usr/bin/sh",
        'FD="$1"',
        'export TERMUX_USB_FD="$FD"',
        f"cd {shlex.quote(repo_dir)} || exit 1",
        (
            f'exec {shlex.quote(py)} -B {shlex.quote(cli_path)} --usb-fd "$FD" {quoted_args}'
            if not os.path.isdir(os.path.join(repo_dir, "__pycache__"))
            and quoted_args
            else (
                f'exec {shlex.quote(py)} {shlex.quote(cli_path)} --usb-fd "$FD" {quoted_args}'
                if quoted_args
                else f'exec {shlex.quote(py)} {shlex.quote(cli_path)} --usb-fd "$FD"'
            )
        ),
    ]
    script_content = "\n".join(lines) + "\n"
    try:
        with open(runner_path, "w", encoding="utf-8") as f:
            f.write(script_content)
        os.chmod(runner_path, 0o755)
        return runner_path
    except Exception:
        fd_tmp, tmp_path = tempfile.mkstemp(prefix="mtk_usb_", suffix=".sh")
        with os.fdopen(fd_tmp, "w", encoding="utf-8") as f:
            f.write(script_content)
        os.chmod(tmp_path, 0o755)
        return tmp_path


def build_termux_usb_callback(repo_dir, cli_path, forwarded_args):
    py = sys.executable
    runner_path = write_usb_runner_script(repo_dir, cli_path, py, forwarded_args)
    if runner_path and os.path.isfile(runner_path):
        return runner_path

    quoted_args = " ".join(shlex.quote(a) for a in forwarded_args)
    base = (
        f"cd {shlex.quote(repo_dir)} && "
        f"TERMUX_USB_FD=$1 {shlex.quote(py)} {shlex.quote(cli_path)} --usb-fd $1"
    )
    cmd = f"{base} {quoted_args}" if quoted_args else base
    return f"sh -c {shlex.quote(cmd)} _"


def print_wrapper_help():
    print(
        "Usage: python3 mtk.py [options] <command> [args...]\n"
        "       python3 mtk.py --help\n\n"
        "Termux USB Bridge Wrapper for MTKClient-NoRoot-Termux.\n"
        "Pre-warms scripts, waits for a BROM USB device, requests permission via\n"
        "termux-usb -r -e, and forwards commands immediately to mtk_cli.py.\n\n"
        "Examples:\n"
        "  python3 mtk.py printgpt --loader mtkclient/Loader/MTK_DA_V6.bin\n"
        "  python3 mtk.py e metadata,userdata,md_udc\n"
        "  python3 mtk.py devices"
    )


def run_usb_bridge(forwarded_args):
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    cli_path = os.path.join(repo_dir, "mtk_cli.py")

    # Prepare both scripts before the device enters BROM so no compile time is lost later.
    prewarm_scripts(repo_dir, cli_path)
    callback_cmd = build_termux_usb_callback(repo_dir, cli_path, forwarded_args)

    print("--- MTK Universal Termux Bridge ---")
    print("Waiting for device in BROM mode...")

    while True:
        try:
            addresses = list_usb_addresses()
            if addresses:
                address = addresses[0]
                print(f"\n[!] Found USB address: {address}")
                print("[*] Permission required is sent — press the OK button as soon as possible!")

                proc = subprocess.run(
                    ["termux-usb", "-r", "-e", callback_cmd, address],
                    capture_output=True,
                    text=True,
                )
                if proc.stdout:
                    sys.stdout.write(proc.stdout)
                if proc.stderr:
                    sys.stderr.write(proc.stderr)

                combined_err = f"{proc.stdout or ''}\n{proc.stderr or ''}".lower()
                still_present = address in list_usb_addresses()

                if proc.returncode == 0:
                    print("[+] Permission granted — the given command is being executed.")
                    print("[+] The given command finished successfully, and the target phone is safe to disconnect.")
                    return 0

                if (
                    "no such device" in combined_err
                    or "permission denied" in combined_err
                    or not still_present
                ):
                    print(
                        "[!] The OK tap was too slow (phone exited BROM or USB permission was denied). "
                        "Reconnect the device in BROM mode and try the connection again."
                    )
                    return proc.returncode or 1

                return proc.returncode
        except KeyboardInterrupt:
            return 0
        except Exception:
            pass
        time.sleep(0.05)


def main(argv=None):
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    if not raw_argv or any(flag in raw_argv for flag in ("-h", "--help")):
        print_wrapper_help()
        return 0
    return run_usb_bridge(raw_argv)


if __name__ == "__main__":
    sys.exit(main() or 0)
