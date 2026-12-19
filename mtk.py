import os
import shlex
import subprocess
import sys
import time


def start_universal_bypass():
    print("--- MTK Universal Termux Bridge ---")
    print("Waiting for device in BROM mode...")

    forwarded_args = " ".join(shlex.quote(arg) for arg in sys.argv[1:])

    while True:
        try:
            output = subprocess.check_output(["termux-usb", "-l"], text=True).strip()
            if "/dev/bus/usb/" in output:
                address = ""
                for line in output.splitlines():
                    if "/dev/bus/usb/" in line:
                        address = line.strip().strip('",[] ')
                        break

                if address:
                    print(f"\n[!] Found: {address}")
                    print("[*] REQUESTING PERMISSION... ACCEPT THE POPUP!")
                    inner = f'export TERMUX_USB_FD="$1"; python3 mtk_cli.py "$1" {forwarded_args}'
                    cmd = f"termux-usb -r -e {shlex.quote(inner)} {shlex.quote(address)}"
                    proc = subprocess.run(["termux-usb", "-r", "-e", inner, address])
                    sys.exit(proc.returncode)
        except KeyboardInterrupt:
            sys.exit(0)
        except Exception:
            pass
        time.sleep(0.1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 mtk.py printgpt --loader mtkclient/Loader/MTK_DA_V6.bin")
    else:
        start_universal_bypass()
