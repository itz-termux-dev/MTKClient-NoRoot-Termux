import logging
import os
from struct import pack, unpack
from mtkclient.Library.gui_utils import LogBase, logsetup


class _DummyCDC:
    def __init__(self, pid=0x0003, vid=0x0E8D):
        self.pid = pid
        self.vid = vid


class Port(metaclass=LogBase):
    def __init__(self, mtk, portconfig, serialportname=None, loglevel=logging.INFO):
        self.__logger, self.info, self.debug, self.warning, self.error = logsetup(
            self, self.__logger, loglevel, mtk.config.gui
        )
        self.config = mtk.config
        self.mtk = mtk
        self.fd = None
        self.connected = False
        self.cdc = _DummyCDC()
        self.pid = 0x0003

        fd_source = serialportname or os.environ.get("TERMUX_USB_FD")
        if fd_source is not None and str(fd_source).isdigit():
            self.fd = int(fd_source)
            self.info("Using Termux-USB FD Sniper Mode")
            for _ in range(20000):
                try:
                    os.write(self.fd, b"\x00")
                    self.connected = True
                    break
                except Exception:
                    continue

    def usbwrite(self, data, timeout=1000):
        if self.fd is None:
            return 0
        if not data:
            return 0
        try:
            return os.write(self.fd, data)
        except Exception:
            return 0

    def usbread(self, size, timeout=1000, maxtimeout=None):
        if self.fd is None or size <= 0:
            return b""
        chunks = bytearray()
        while len(chunks) < size:
            try:
                part = os.read(self.fd, size - len(chunks))
            except Exception:
                break
            if not part:
                break
            chunks.extend(part)
        return bytes(chunks)

    def rdword(self, count=1, direct=False):
        data = self.usbread(4 * count)
        if len(data) < 4 * count:
            return 0 if count == 1 else []
        if count == 1:
            return unpack(">I", data)[0]
        return list(unpack(f">{count}I", data))

    def rword(self, count=1):
        data = self.usbread(4 * count)
        if len(data) < 4 * count:
            return 0 if count == 1 else []
        if count == 1:
            return unpack("<I", data)[0]
        return list(unpack(f"<{count}I", data))

    def rbyte(self, size=1):
        return self.usbread(size)

    def close(self, reset=False):
        self.connected = False

    def run_handshake(self):
        startcmd = b"\xa0\x0a\x50\x05"
        for byte in startcmd:
            if not self.usbwrite(bytes([byte])):
                return False
            echo = self.usbread(1)
            if not echo or echo[0] != (~byte & 0xFF):
                return False
        self.info("Device detected :)")
        return True

    def serial_handshake(self, maxtries=100):
        for _ in range(maxtries):
            if self.run_handshake():
                return True
        return False

    def handshake(self, maxtries=None, loop=0):
        if self.connected and self.run_handshake():
            return True
        return False

    def echo(self, data):
        if isinstance(data, int):
            data = pack(">I", data)
        if isinstance(data, bytes):
            data = [data]
        for val in data:
            if not self.usbwrite(val):
                return False
            if val != self.usbread(len(val)):
                return False
        return True

    def mtk_cmd(self, cmd, size=0):
        if self.echo(cmd):
            if size > 0:
                return self.usbread(size)
            return b""
        return b""
