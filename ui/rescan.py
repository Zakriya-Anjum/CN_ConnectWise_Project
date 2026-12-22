"""Ask Windows for a fresh Wi-Fi scan; netsh alone only reads the cached list."""
import ctypes
import time


def request_scan(wait_s=4.0):
    """Return True if a scan was started. Does nothing outside Windows."""
    try:
        api = ctypes.windll.wlanapi
        handle, version = ctypes.c_void_p(), ctypes.c_ulong()
        if api.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
            return False
        try:
            found = ctypes.c_void_p()
            if api.WlanEnumInterfaces(handle, None, ctypes.byref(found)):
                return False
            count = ctypes.c_ulong.from_address(found.value).value
            started = False
            for i in range(count):
                # list header is 8 bytes; each entry is 532 bytes and starts with its GUID
                guid = ctypes.create_string_buffer(ctypes.string_at(found.value + 8 + 532 * i, 16), 16)
                started = api.WlanScan(handle, guid, None, None, None) == 0 or started
            api.WlanFreeMemory(found)
        finally:
            api.WlanCloseHandle(handle, None)
        if started:
            time.sleep(wait_s)
        return started
    except (AttributeError, OSError):
        return False
