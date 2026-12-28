
"""Request a fresh Wi-Fi scan through the Windows Native Wi-Fi API.

This module triggers and monitors a scan. It does not retrieve or parse
the resulting BSSID list; that remains the responsibility of windows_wifi.py.
"""

from __future__ import annotations

import ctypes
import platform
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass


# Native Wi-Fi constants
WLAN_NOTIFICATION_SOURCE_NONE = 0
WLAN_NOTIFICATION_SOURCE_ACM = 0x00000008

# L2_NOTIFICATION_CODE_V2_BEGIN + ACM enumeration index
WLAN_NOTIFICATION_ACM_SCAN_COMPLETE = 7
WLAN_NOTIFICATION_ACM_SCAN_FAIL = 8

WLAN_MAX_NAME_LENGTH = 256
ERROR_SUCCESS = 0


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class WLAN_INTERFACE_INFO(ctypes.Structure):
    _fields_ = [
        ("InterfaceGuid", GUID),
        ("strInterfaceDescription", wintypes.WCHAR * WLAN_MAX_NAME_LENGTH),
        ("isState", ctypes.c_int),
    ]


class WLAN_INTERFACE_INFO_LIST(ctypes.Structure):
    _fields_ = [
        ("dwNumberOfItems", wintypes.DWORD),
        ("dwIndex", wintypes.DWORD),
        ("InterfaceInfo", WLAN_INTERFACE_INFO * 1),
    ]


class WLAN_NOTIFICATION_DATA(ctypes.Structure):
    _fields_ = [
        ("NotificationSource", wintypes.DWORD),
        ("NotificationCode", wintypes.DWORD),
        ("InterfaceGuid", GUID),
        ("dwDataSize", wintypes.DWORD),
        ("pData", ctypes.c_void_p),
    ]


@dataclass(frozen=True)
class ScanResult:
    interface_description: str
    status: str
    duration_s: float


class NativeWifiError(RuntimeError):
    """Raised when Windows cannot perform a native Wi-Fi scan."""


def _check(result: int, operation: str) -> None:
    if result != ERROR_SUCCESS:
        if result == 5:
            detail = (
                "Access denied. Check Windows location permissions "
                "and Wi-Fi scan API access."
            )
        elif result == 5_000:
            detail = "The WLAN interface is unavailable."
        else:
            detail = f"Windows error code: {result}"

        raise NativeWifiError(f"{operation} failed. {detail}")


def request_fresh_scan(timeout_s: float = 30.0) -> ScanResult:
    """Request a scan and wait for its completion notification."""

    if platform.system() != "Windows":
        raise NativeWifiError("Native Wi-Fi scanning requires Windows.")

    if timeout_s <= 0:
        raise ValueError("timeout_s must be greater than zero.")

    wlanapi = ctypes.WinDLL("wlanapi.dll")

    HANDLE = ctypes.c_void_p

    wlanapi.WlanOpenHandle.argtypes = [
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(HANDLE),
    ]
    wlanapi.WlanOpenHandle.restype = wintypes.DWORD

    wlanapi.WlanEnumInterfaces.argtypes = [
        HANDLE,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.POINTER(WLAN_INTERFACE_INFO_LIST)),
    ]
    wlanapi.WlanEnumInterfaces.restype = wintypes.DWORD

    wlanapi.WlanScan.argtypes = [
        HANDLE,
        ctypes.POINTER(GUID),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    wlanapi.WlanScan.restype = wintypes.DWORD

    wlanapi.WlanFreeMemory.argtypes = [ctypes.c_void_p]
    wlanapi.WlanFreeMemory.restype = None

    wlanapi.WlanCloseHandle.argtypes = [HANDLE, ctypes.c_void_p]
    wlanapi.WlanCloseHandle.restype = wintypes.DWORD

    CALLBACK = ctypes.WINFUNCTYPE(
        None,
        ctypes.POINTER(WLAN_NOTIFICATION_DATA),
        ctypes.c_void_p,
    )

    wlanapi.WlanRegisterNotification.argtypes = [
        HANDLE,
        wintypes.DWORD,
        wintypes.BOOL,
        CALLBACK,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
    ]
    wlanapi.WlanRegisterNotification.restype = wintypes.DWORD

    negotiated_version = wintypes.DWORD()
    client_handle = HANDLE()

    result = wlanapi.WlanOpenHandle(
        2,
        None,
        ctypes.byref(negotiated_version),
        ctypes.byref(client_handle),
    )
    _check(result, "WlanOpenHandle")

    interface_list = ctypes.POINTER(WLAN_INTERFACE_INFO_LIST)()
    callback = None
    registered = False

    try:
        result = wlanapi.WlanEnumInterfaces(
            client_handle,
            None,
            ctypes.byref(interface_list),
        )
        _check(result, "WlanEnumInterfaces")

        if not interface_list:
            raise NativeWifiError("No Wi-Fi interfaces were found.")

        items = interface_list.contents
        if items.dwNumberOfItems == 0:
            raise NativeWifiError("No Wi-Fi interfaces are available.")

        # Prefer a connected interface (state 1 means connected).
        interfaces = [
            items.InterfaceInfo[i]
            for i in range(items.dwNumberOfItems)
        ]
        interface = next(
            (item for item in interfaces if item.isState == 1),
            interfaces[0],
        )

        interface_guid = interface.InterfaceGuid
        interface_name = interface.strInterfaceDescription

        completed = threading.Event()
        notification_status = {"code": None}

        def on_notification(notification_ptr, context):
            if not notification_ptr:
                return

            notification = notification_ptr.contents

            if (
                notification.InterfaceGuid.Data1
                != interface_guid.Data1
                or notification.InterfaceGuid.Data2
                != interface_guid.Data2
                or notification.InterfaceGuid.Data3
                != interface_guid.Data3
                or bytes(notification.InterfaceGuid.Data4)
                != bytes(interface_guid.Data4)
            ):
                return

            code = notification.NotificationCode

            if code in (
                WLAN_NOTIFICATION_ACM_SCAN_COMPLETE,
                WLAN_NOTIFICATION_ACM_SCAN_FAIL,
            ):
                notification_status["code"] = code
                completed.set()

        # Keep a reference to the callback alive until unregistered.
        callback = CALLBACK(on_notification)

        result = wlanapi.WlanRegisterNotification(
            client_handle,
            WLAN_NOTIFICATION_SOURCE_ACM,
            True,
            callback,
            None,
            None,
            None,
        )
        _check(result, "WlanRegisterNotification")
        registered = True

        started = time.monotonic()

        result = wlanapi.WlanScan(
            client_handle,
            ctypes.byref(interface_guid),
            None,
            None,
            None,
        )
        _check(result, "WlanScan")

        if not completed.wait(timeout_s):
            raise NativeWifiError(
                f"Wi-Fi scan timed out after {timeout_s:.1f} seconds."
            )

        duration = time.monotonic() - started

        if notification_status["code"] == WLAN_NOTIFICATION_ACM_SCAN_FAIL:
            raise NativeWifiError("Windows reported that the Wi-Fi scan failed.")

        return ScanResult(
            interface_description=interface_name,
            status="completed",
            duration_s=duration,
        )

    finally:
        if registered:
            wlanapi.WlanRegisterNotification(
                client_handle,
                WLAN_NOTIFICATION_SOURCE_NONE,
                True,
                CALLBACK(),
                None,
                None,
                None,
            )

        if interface_list:
            wlanapi.WlanFreeMemory(interface_list)

        wlanapi.WlanCloseHandle(client_handle, None)
