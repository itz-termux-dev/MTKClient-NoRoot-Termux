#!/usr/bin/env python3
import logging
import os
from struct import unpack

from mtkclient.config.payloads import PathConfig
from mtkclient.config.usb_ids import default_ids
from mtkclient.Library.DA.mtk_daloader import DAloader
from mtkclient.Library.error import ErrorHandler
from mtkclient.Library.gui_utils import LogBase, logsetup
from mtkclient.Library.mtk_preloader import Preloader
from mtkclient.Library.pltools import PLTools
from mtkclient.Library.Port import Port


class Mtk(metaclass=LogBase):
    def __init__(self, config, loglevel=logging.INFO, serialportname: str = None, preinit=True):
        self.config = config
        self.pathconfig = PathConfig()
        base_logger = logging.getLogger(__name__)
        base_logger.setLevel(loglevel)
        self.__logger, self.info, self.debug, self.warning, self.error = logsetup(
            self, base_logger, loglevel, config.gui
        )
        self.eh = ErrorHandler()
        self.serialportname = serialportname or os.environ.get("TERMUX_USB_FD")
        self.port = None
        self.preloader = None
        self.daloader = None

        if preinit:
            self.setup(
                getattr(config, "vid", None),
                getattr(config, "pid", None),
                getattr(config, "interface", None),
                self.serialportname,
            )

    def setup(self, vid=None, pid=None, interface=None, serialportname: str = None):
        fd = serialportname or os.environ.get("TERMUX_USB_FD")
        self.serialportname = fd

        if fd:
            self.port = Port(
                mtk=self,
                portconfig=[],
                serialportname=fd,
                loglevel=self.__logger.level,
            )
        else:
            if vid is None:
                vid = getattr(self.config, "vid", None)
            if pid is None:
                pid = getattr(self.config, "pid", None)
            if interface is None:
                interface = getattr(self.config, "interface", -1)

            if vid is not None and pid is not None and vid != -1 and pid != -1:
                if interface in (None, -1):
                    for dev in default_ids:
                        if dev[0] == vid and dev[1] == pid:
                            interface = dev[2]
                            break
                portconfig = [[vid, pid, interface if interface is not None else -1]]
            else:
                portconfig = default_ids

            self.port = Port(
                mtk=self,
                portconfig=portconfig,
                serialportname=None,
                loglevel=self.__logger.level,
            )

        self.preloader = Preloader(self, self.__logger.level)
        self.daloader = DAloader(self, self.__logger.level)

    def parse_preloader(self, preloader):
        if isinstance(preloader, str):
            if os.path.exists(preloader):
                with open(preloader, "rb") as rf:
                    data = rf.read()
            else:
                return self.config.chipconfig.da_payload_addr, b""
        else:
            data = preloader

        data = bytearray(data)
        if len(data) >= 0x34:
            magic = unpack("<I", data[:4])[0]
            if magic == 0x014D4D4D or data[:4] == b"\x4d\x4d\x4d\x01":
                self.info("Valid preloader detected.")
                daaddr = unpack("<I", data[0x1C:0x20])[0]
                jump_offset = unpack("<I", data[0x30:0x34])[0]
                daaddr = jump_offset + daaddr
                return daaddr, data[jump_offset:]

        self.warning("Preloader detected as shellcode, might fail to run.")
        return self.config.chipconfig.da_payload_addr, data

    def get_device_info(self):
        """Standard MTK command to retrieve hardware IDs."""
        return self.preloader.get_hw_info()

    def crasher(self, display=True, mode=None):
        """Universal BROM crasher for forcing devices into the correct mode."""
        rmtk = self
        plt = PLTools(self, self.__logger.level)
        if self.config.enforcecrash or self.config.meid is None or not self.config.is_brom:
            self.info("We're not in bootrom, trying to crash da...")
            if mode is None:
                for crashmode in range(0, 3):
                    try:
                        plt.crash(crashmode)
                    except Exception as err:
                        self.__logger.debug(str(err))
                    rmtk = Mtk(
                        config=self.config,
                        loglevel=self.__logger.level,
                        serialportname=rmtk.port.serialportname if rmtk.port else self.serialportname,
                    )
                    rmtk.preloader.display = display
                    if rmtk.preloader.init() and self.config.is_brom:
                        break
            else:
                try:
                    plt.crash(mode)
                except Exception as err:
                    self.__logger.debug(str(err))
                rmtk = Mtk(
                    config=self.config,
                    loglevel=self.__logger.level,
                    serialportname=rmtk.port.serialportname if rmtk.port else self.serialportname,
                )
                rmtk.preloader.display = display
                if rmtk.preloader.init():
                    return rmtk
        return rmtk

    def run_exploit(self, mode=None):
        """Universal Exploit Wrapper."""
        plt = PLTools(self, self.__logger.level)
        try:
            return plt.run_exploit(mode) if mode is not None else plt.run_exploit()
        except Exception as e:
            self.error(f"Exploit failed: {str(e)}")
            return False

    def bypass_security(self):
        if getattr(self.config.chipconfig, "damode", None) == 6:
            return self
        mtk = self.crasher()
        plt = PLTools(mtk, self.__logger.level)
        if self.config.payloadfile is None:
            loader = getattr(self.config.chipconfig, "loader", None)
            payload_name = loader if loader else "generic_patcher_payload.bin"
            self.config.payloadfile = os.path.join(self.pathconfig.get_payloads_path(), payload_name)

        if os.path.exists(self.config.payloadfile) and plt.runpayload(filename=self.config.payloadfile):
            if mtk.serialportname:
                mtk.port.serial_handshake()
            else:
                mtk.port.run_handshake()
            return mtk

        self.error("Error on running kamakiri payload or payload missing.")
        return self
