#!/usr/bin/env python3
# MTK Flash Client (c) B.Kerler 2018-2025 (refactored & cleaned 2025/2026)
# Licensed under GPLv3 License

import argparse
import logging
import os
import shlex
import subprocess
import sys
import time

from mtkclient.Library.mtk_main import Main, metamodes

INFO = "MTK Flash/Exploit Client V2.1.4 (c) B.Kerler 2018-2026"

CMDS_HELP = {
    "printgpt": "Print GPT Table information",
    "gpt": "Save gpt table to given directory",
    "r": "Read flash to filename",
    "rl": "Read all partitions from flash to a directory",
    "rf": "Read whole flash to file",
    "rs": "Read sectors starting at start_sector to filename",
    "ro": "Read flash starting at offset to filename",
    "fs": "Mount the device as a FUSE filesystem",
    "w": "Write partition from filename",
    "wf": "Write flash from filename",
    "wl": "Write partitions from directory path to flash",
    "wo": "Write flash starting at offset from filename",
    "e": "Erase partition",
    "es": "Erase partition with sector count",
    "ess": "Erase sector with sector count",
    "footer": "Read crypto footer from flash",
    "reset": "Send mtk reset command",
    "meta": "Switch to meta mode",
    "meta2": "Switch to meta mode (wdt)",
    "dumpbrom": "Try to dump the bootrom",
    "dumpsram": "Try to dump the sram",
    "dumppreloader": "Try to dump the preloader",
    "payload": "Run a specific kamakiri / da payload",
    "crash": "Try to crash the preloader",
    "brute": "Bruteforce the kamakiri var1",
    "gettargetconfig": "Get target config (sbc, daa, etc.)",
    "logs": "Get target logs",
    "peek": "Read memory in patched preloader mode",
    "stage": "Run stage2 payload via boot rom mode (kamakiri)",
    "plstage": "Run stage2 payload via preloader mode (send_da)",
    "da": "Run da xflash/legacy special commands",
    "script": "Run multiple commands using text script",
    "multi": "Run multiple commands using semicolon-separated list",
    "devices": "List supported devices",
}


# ================== Argument Groups ==================

def add_connection_group(parser):
    g = parser.add_argument_group("Connection & Interface")
    g.add_argument("--vid", type=str)
    g.add_argument("--pid", type=str)
    g.add_argument("--serialport", nargs="?", const="DETECT", default=None,
                   help="Use serial port (can be DETECT)")
    g.add_argument("--noreconnect", action="store_true")
    g.add_argument("--stock", action="store_true", help="use stock da")
    g.add_argument("--uartloglevel", help="Set uart log level (0=Trace, 2=Normal)")
    g.add_argument("--logchannel", help='Set log channel ("UART","USB", "BOTH")', default="UART")
    g.add_argument("--loglevel", help="Set log level (0=Trace, 2=Normal)")
    g.add_argument("--write_preloader_to_file", action="store_true", help="Dump preloader to file")
    g.add_argument("--generatekeys", action="store_true", help="Derive HW keys")
    g.add_argument("--iot", help="Use special mode for iot MT6261/2301", action="store_true",
                   default=False)
    g.add_argument("--socid", action="store_true", help="Read Soc ID")


def add_auth_group(parser):
    g = parser.add_argument_group("Authentication")
    g.add_argument("--auth", type=str, help="Use auth file (auth_sv5.auth)")
    g.add_argument("--cert", type=str, help="Use cert file")


def add_debug_group(parser):
    g = parser.add_argument_group("Debug & Sector")
    g.add_argument("--debugmode", action="store_true", help="Enable verbose mode")


def add_exploit_group(parser):
    g = parser.add_argument_group("Bootrom / Preloader Exploit")
    g.add_argument("--loader", type=str, help="Use specific DA loader, disable autodetection")
    g.add_argument("--preloader", help="Set the preloader filename for dram config")
    g.add_argument("--ptype", help="Payload type: amonet, kamakiri, kamakiri2, carbonara")
    g.add_argument("--var1", help="Set kamakiri specific var1 value")
    g.add_argument("--uart_addr", help="Set payload uart_addr value")
    g.add_argument("--da_addr", help="Set a specific da payload addr")
    g.add_argument("--brom_addr", help="Set a specific brom payload addr")
    g.add_argument("--mode", help="Set a crash mode (0=dasend1,1=dasend2,2=daread)")
    g.add_argument("--wdt", help="Set a specific watchdog addr")
    g.add_argument("--skipwdt", action="store_true", help="Skip wdt init")
    g.add_argument("--crash", action="store_true", help="Enforce crash if device is in pl mode")
    g.add_argument("--appid", help="Use app id (hexstring)")


def add_gpt_group(parser):
    g = parser.add_argument_group("GPT & Partition")
    g.add_argument("--sectorsize", default="0x200", help="Set default sector size")
    g.add_argument("--gpt-num-part-entries", default="0", help="Set GPT entry count")
    g.add_argument("--gpt-part-entry-size", default="0", help="Set GPT entry size")
    g.add_argument("--gpt-part-entry-start-lba", default="0", help="Set GPT entry start lba sector")
    g.add_argument("--parttype", help="Partition type (user/boot1/rpmb/lu0 etc.)")
    g.add_argument("--skip", help="Skip partitions (comma separated names)")


def add_termux_group(parser):
    g = parser.add_argument_group("Termux No-Root USB")
    g.add_argument("--termux-usb", action="store_true",
                   help="Poll termux-usb and request permission before running")
    g.add_argument("--usb-fd", type=int, default=None, help=argparse.SUPPRESS)


# ================== Base Parser ==================

def create_base_parser():
    parser = argparse.ArgumentParser(description=INFO, add_help=False)
    add_connection_group(parser)
    add_auth_group(parser)
    add_debug_group(parser)
    add_exploit_group(parser)
    add_gpt_group(parser)
    add_termux_group(parser)
    return parser


def add_common_flash_cmd(subparsers, name, title, parent_parser):
    return subparsers.add_parser(name, help=title, parents=[parent_parser])


def build_parser():
    base = create_base_parser()
    parser = argparse.ArgumentParser(
        description=INFO,
        parents=[base],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="cmd", required=True, metavar="command")

    common_cmds = [
        "printgpt", "gpt", "r", "rl", "rf", "rs", "ro",
        "w", "wf", "wl", "wo", "e", "es", "ess", "footer",
    ]
    cmd_parsers = {
        cmd: add_common_flash_cmd(subparsers, cmd, CMDS_HELP.get(cmd, cmd), base)
        for cmd in common_cmds
    }

    cmd_parsers["r"].add_argument("partitionname", help="Partitions (comma sep)")
    cmd_parsers["r"].add_argument("filename", help="Output files (comma sep)")
    cmd_parsers["r"].add_argument("--offset", help="Offset to read from")
    cmd_parsers["r"].add_argument("--length", help="Length to read")

    cmd_parsers["w"].add_argument("partitionname", help="Partitions (comma sep)")
    cmd_parsers["w"].add_argument("filename", help="Input files (comma sep)")
    cmd_parsers["w"].add_argument("--gpt_file", help="Use a gpt file instead of reading gpt from flash")

    for cmd in ["rl", "gpt", "wl"]:
        cmd_parsers[cmd].add_argument("directory", help="Directory path")

    for cmd in ["rf", "wf"]:
        cmd_parsers[cmd].add_argument("filename", help="Flash image file")
        cmd_parsers[cmd].add_argument("--offset", help="Byte offset")
        cmd_parsers[cmd].add_argument("--length", help="Length")
        cmd_parsers[cmd].add_argument(
            "--disable_internal_flash",
            help="Disable internal flash read for iot MT6261/2301",
            action="store_true",
            default=False,
        )

    for cmd in ["rs", "ess"]:
        cmd_parsers[cmd].add_argument("startsector", help="Start sector")
        cmd_parsers[cmd].add_argument("sectors", help="Sector count")

    for cmd in ["ro", "wo"]:
        cmd_parsers[cmd].add_argument("offset", help="Byte offset")
        cmd_parsers[cmd].add_argument("length", help="Length")
        cmd_parsers[cmd].add_argument("filename", help="File")

    cmd_parsers["e"].add_argument("partitionname", help="Partition to erase")
    cmd_parsers["es"].add_argument("partitionname", help="Partition to erase")
    cmd_parsers["es"].add_argument("sectors", help="Sectors count")
    cmd_parsers["footer"].add_argument("filename", help="Filename to store footer")

    cmd_fs = subparsers.add_parser("fs", help="Mount as FUSE filesystem", parents=[base])
    cmd_fs.add_argument("mountpoint")
    cmd_fs.add_argument("--rw", action="store_true")

    subparsers.add_parser("reset", help="Send reset command", parents=[base])
    subparsers.add_parser("meta", help="Enter meta mode", parents=[base]).add_argument(
        "metamode", nargs="?", default=None, help=f"[{metamodes}]"
    )
    subparsers.add_parser("meta2", help="Enter meta mode (wdt)", parents=[base])

    for cmd in ["dumpbrom", "dumpsram", "dumppreloader"]:
        subparsers.add_parser(cmd, help=CMDS_HELP[cmd], parents=[base]).add_argument(
            "--filename", help="Optional filename"
        )

    parser_payload = subparsers.add_parser("payload", help=CMDS_HELP["payload"], parents=[base])
    parser_payload.add_argument("--payload", type=str, help="Payload file (optional)")
    parser_payload.add_argument("--metamode", type=str, default=None, help=f"metamode to use [{metamodes}]")

    for cmd in ["crash", "brute", "gettargetconfig", "logs"]:
        subparsers.add_parser(cmd, help=CMDS_HELP[cmd], parents=[base])

    cmd_peek = subparsers.add_parser("peek", help=CMDS_HELP["peek"], parents=[base])
    cmd_peek.add_argument("address", help="Address to read from memory")
    cmd_peek.add_argument("length", help="Bytes to read from memory")
    cmd_peek.add_argument("--filename", help="Save to file (optional)")

    stage = subparsers.add_parser("stage", help=CMDS_HELP["stage"], parents=[base])
    stage.add_argument("--verifystage2", help="Verify if stage2 data has been written correctly")
    stage.add_argument("--stage2", help="Set stage2 filename")
    stage.add_argument("--stage2addr", help="Set stage2 loading address")
    stage.add_argument("--filename", help="Set stage1 loader filename")

    plstage = subparsers.add_parser("plstage", help=CMDS_HELP["plstage"], parents=[base])
    plstage.add_argument("--startpartition", help="Option for plstage - Boot to (lk, tee1)")
    plstage.add_argument("--offset", help="Address to read from memory")
    plstage.add_argument("--length", help="Bytes to read from memory")
    plstage.add_argument("--pl", help="pl stage filename (optional)")
    plstage.add_argument("--metamode", type=str, help="metamode to use [off,usb,uart]")

    p_da = subparsers.add_parser("da", help=CMDS_HELP["da"], parents=[base])
    da_subs = p_da.add_subparsers(dest="subcmd", required=True)

    da_peek = da_subs.add_parser("peek", parents=[base])
    da_peek.add_argument("address", type=str, help="Address to read from (hex value)")
    da_peek.add_argument("length", type=str, help="Length to read")
    da_peek.add_argument("--filename", type=str, help="Save to file (optional)")

    for sub in ["efuse", "generatekeys", "keyserver", "patchmodem", "dumpbrom"]:
        da_subs.add_parser(sub, parents=[base], help=sub)

    da_meta = da_subs.add_parser("meta", parents=[base], help="MetaMode Tools")
    da_meta.add_argument("metamode", type=str, help="metamode to use [off,usb,uart]")

    da_vbmeta = da_subs.add_parser("vbmeta", parents=[base], help="Patch vbmeta partition")
    da_vbmeta.add_argument("vbmode", type=str, help="vbmeta mode (0..3)")

    da_nvitem = da_subs.add_parser("nvitem", parents=[base], help="nvitem decryption/encryption")
    da_nvitem.add_argument("filename", type=str, help="LD0B_001.bin")
    da_nvitem.add_argument("--encrypt", action="store_true", default=False)
    da_nvitem.add_argument("--seed", type=str, default="3132616263646566")
    da_nvitem.add_argument("--aeskey", type=str, default="0102030405060708090A0B0C0D0E0F1011120B1415161718191A1B1C00000000")

    da_imei = da_subs.add_parser("imei", parents=[base], help="imei decryption/encryption")
    da_imei.add_argument("imeis", type=str, nargs="?", default="")
    da_imei.add_argument("--product", type=str, default="thunder")
    da_imei.add_argument("--write", action="store_true", default=False)
    da_imei.add_argument("--seed", type=str, default="3132616263646566")
    da_imei.add_argument("--aeskey", type=str, default="0102030405060708090A0B0C0D0E0F1011120B1415161718191A1B1C00000000")

    da_rpmb = da_subs.add_parser("rpmb", parents=[base], help="RPMB Tools")
    da_rpmb_cmds = da_rpmb.add_subparsers(dest="rpmb_subcmd", help="Commands: r w e a")
    for sub in ["r", "w"]:
        p_rpmb = da_rpmb_cmds.add_parser(sub, help=f"{sub} rpmb")
        p_rpmb.add_argument("filename", type=str, nargs="?", default="rpmb.bin")
        p_rpmb.add_argument("--sector", help="Start sector (offset/0x100 bytes)")
        p_rpmb.add_argument("--sectors", help="Sector count")
    p_rpmb_e = da_rpmb_cmds.add_parser("e", help="Erase rpmb")
    p_rpmb_e.add_argument("--sector", help="Start sector (offset/0x100 bytes)")
    p_rpmb_e.add_argument("--sectors", help="Sector count")
    da_rpmb_cmds.add_parser("a", help="Auth rpmbkey").add_argument("--rpmbkey", help="rpmb key (hexstring, 32 bytes)")

    for sub in ["memdump", "memdram"]:
        p_mem = da_subs.add_parser(sub, parents=[base], help=sub)
        p_mem.add_argument("directory", type=str)
        p_mem.add_argument("--startpartition", help="Boot to (lk, tee1)")

    da_poke = da_subs.add_parser("poke", parents=[base], help="Write memory")
    da_poke.add_argument("address", type=str)
    da_poke.add_argument("data", type=str)

    da_unlock = da_subs.add_parser("seccfg", parents=[base], help="Unlock device / Configure seccfg")
    da_unlock.add_argument("flag", type=str)
    da_unlock.add_argument("--critical", action="store_true", default=False)

    subparsers.add_parser("devices", help=CMDS_HELP["devices"]).add_argument("--filter", help="Optional Filter string")
    subparsers.add_parser("script", help=CMDS_HELP["script"]).add_argument("script")
    subparsers.add_parser("multi", help=CMDS_HELP["multi"]).add_argument("commands")
    return parser


def run_termux_usb_bridge(argv):
    forwarded = [a for a in argv if a != "--termux-usb"]
    quoted_args = " ".join(shlex.quote(a) for a in forwarded)
    script_path = shlex.quote(os.path.abspath(__file__))
    py = shlex.quote(sys.executable)

    print("--- MTK Universal Termux Bridge ---")
    print("Waiting for device in BROM mode...")
    while True:
        try:
            output = subprocess.check_output(["termux-usb", "-l"], text=True).strip()
            for line in output.splitlines():
                if "/dev/bus/usb/" in line:
                    address = line.strip().strip('",[] ')
                    if address:
                        print(f"\n[!] Found: {address}")
                        print("[*] REQUESTING PERMISSION... ACCEPT THE POPUP!")
                        # Pass FD via env/arg without an `export` command that trips termux-callback.
                        inner = f'TERMUX_USB_FD="$1" {py} {script_path} --usb-fd "$1" {quoted_args}'
                        proc = subprocess.run(["termux-usb", "-r", "-e", inner, address])
                        return proc.returncode
        except KeyboardInterrupt:
            return 0
        except Exception:
            pass
        time.sleep(0.1)


def main(argv=None):
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    if "--termux-usb" in raw_argv and "--usb-fd" not in raw_argv:
        return run_termux_usb_bridge(raw_argv)

    parser = build_parser()
    args = parser.parse_args(raw_argv)

    if args.usb_fd is not None:
        os.environ["TERMUX_USB_FD"] = str(args.usb_fd)

    if not args.cmd:
        parser.print_help()
        return 0

    logging.basicConfig(
        level=logging.DEBUG if args.debugmode else logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    if args.debugmode and not os.path.exists("logs"):
        os.makedirs("logs")

    mtk = Main(args)
    return mtk.run(parser)


if __name__ == "__main__":
    sys.exit(main() or 0)
