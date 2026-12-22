
from real_world.windows_native_scan import (
    request_fresh_scan,
    NativeWifiError,
)

try:
    result = request_fresh_scan(timeout_s=30)

    print("Scan successful")
    print("Interface:", result.interface_description)
    print("Status:", result.status)
    print(f"Duration: {result.duration_s:.2f} seconds")

except NativeWifiError as exc:
    print("Native scan failed:")
    print(exc)
