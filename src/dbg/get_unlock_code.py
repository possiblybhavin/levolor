#!/usr/bin/env python3
"""
Get unlock code from Levolor remote programmatically (no button press required).

This uses the null-write unlock method discovered by the community:
1. Connect to the remote
2. Write a null (zero-length) value to the button characteristic (AB529101)
3. Read the unlock code back from the same characteristic

This method does NOT require pressing any buttons on the physical remote.
The unlock code can be read programmatically on every connection.

METHOD COMPARISON:
- Null-write (this script): No button press needed, works immediately
- Button press method: Requires holding "All" button, only needed for initial pairing
  (notification method used by official app during first-time pairing)

IMPORTANT: The unlock code is device-specific. Each remote has a unique code.
You can read it multiple times, but it will always be the same for that remote.

Credit: Community discovery - writing a null value to AB529101 characteristic
unlocks the remote and allows reading back the key value without button press.
"""
import argparse
import asyncio
import sys
from typing import Optional

from bleak import BleakClient, BleakScanner

# UUIDs from packet analysis
BUTTON_CHAR_UUID = "ab529101-5310-483a-b4d3-7f1eaa8134a0"


async def find_device_by_name(device_name: str, timeout: float = 10.0):
    """
    Scan for a BLE device by its advertised name.

    Args:
        device_name: The advertised name to search for
        timeout: How long to scan (seconds)

    Returns:
        BLEDevice if found, None otherwise
    """
    print(f"Scanning for BLE devices (looking for name: '{device_name}')...")

    devices = await BleakScanner.discover(timeout=timeout)

    for device in devices:
        if device.name and device.name == device_name:
            print(f"Found device: {device.name} [{device.address}]")
            return device

    print(f"[ERROR] Device with name '{device_name}' not found")
    print(f"[INFO] Found {len(devices)} devices:")
    for device in devices:
        if device.name:
            print(f"  - {device.name} [{device.address}]")

    return None


async def get_unlock_code(device_address: str, timeout: float = 15.0) -> Optional[bytes]:
    """
    Connect to device and obtain unlock code using null-write method.

    This method:
    1. Writes a null (zero-length) value to the button characteristic (AB529101)
    2. Reads the unlock code back from the same characteristic

    No button press required!

    Args:
        device_address: BLE device address or UUID
        timeout: Connection timeout (seconds)

    Returns:
        Unlock code as bytes, or None if failed
    """
    async with BleakClient(device_address, timeout=timeout) as client:
        if not client.is_connected:
            print("[ERROR] Failed to connect to device")
            return None

        print("[OK] Connected")

        # Service and characteristic discovery (automatic in Bleak 2.x)
        num_services = len(list(client.services))
        num_chars = sum(len(list(svc.characteristics)) for svc in client.services)
        print(f"[INFO] Discovered {num_services} services, {num_chars} characteristics\n")

        # Find the button characteristic
        print(f"[STEP 1] Finding button characteristic...")
        print(f"  Looking for UUID: {BUTTON_CHAR_UUID}")

        button_char = None
        for service in client.services:
            for char in service.characteristics:
                if char.uuid.lower() == BUTTON_CHAR_UUID.lower():
                    button_char = char
                    print(f"  Found at handle 0x{char.handle:04x}")
                    print(f"  Properties: {char.properties}")
                    break
            if button_char:
                break

        if not button_char:
            print(f"[ERROR] Could not find button characteristic")
            print(f"\nAvailable characteristics:")
            for service in client.services:
                print(f"  Service {service.uuid}:")
                for char in service.characteristics:
                    print(f"    - {char.uuid} (handle 0x{char.handle:04x})")
            return None

        # Write null (zero-length) value to unlock the remote
        # Community discovery: Writing an empty bytearray to AB529101 triggers
        # the remote to make the unlock code readable. This works without any
        # button press and can be done on every connection.
        print(f"\n[STEP 2] Writing null value to unlock remote...")
        try:
            await client.write_gatt_char(button_char, bytearray(), response=True)
            print(f"  Null write successful")
        except Exception as e:
            print(f"[ERROR] Failed to write null value: {e}")
            return None

        # Read the unlock code back
        print(f"\n[STEP 3] Reading unlock code...")
        try:
            unlock_code = await client.read_gatt_char(button_char)
            print(f"  Read {len(unlock_code)} bytes")
            return bytes(unlock_code)
        except Exception as e:
            print(f"[ERROR] Failed to read unlock code: {e}")
            return None


async def run_get_unlock_code(device_name: Optional[str] = None,
                              device_address: Optional[str] = None,
                              timeout: float = 15.0) -> Optional[bytes]:
    """
    Main entry point for getting unlock code.

    Args:
        device_name: Device name to scan for (alternative to address)
        device_address: Direct device address/UUID
        timeout: Operation timeout

    Returns:
        Unlock code bytes or None
    """
    # Resolve device address
    if device_address:
        target_address = device_address
    elif device_name:
        device = await find_device_by_name(device_name, timeout=10.0)
        if not device:
            return None
        target_address = device.address
    else:
        print("[ERROR] Must provide either --device-name or --device-address")
        return None

    print(f"\nConnecting to {target_address}...")
    unlock_code = await get_unlock_code(target_address, timeout=timeout)
    return unlock_code


def main():
    """Entry point."""
    parser = argparse.ArgumentParser(
        description="Get unlock code from Levolor remote (no button press required)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Get unlock code by device name
  python get_unlock_code.py --device-name "Living Room"

  # Get unlock code by device address (macOS UUID format)
  python get_unlock_code.py --device-address "308CA3A8-3EEF-7141-A399-ED8FF0AC257C"

  # Get unlock code by device address (Linux MAC format)
  python get_unlock_code.py --device-address "AA:BB:CC:DD:EE:FF"

This uses the null-write method which does not require pressing buttons.
"""
    )
    parser.add_argument(
        "--device-name",
        type=str,
        help="BLE advertised name of the remote (e.g., 'Living Room')"
    )
    parser.add_argument(
        "--device-address",
        type=str,
        help="BLE device address or UUID (alternative to --device-name)"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Connection timeout in seconds (default: 15)"
    )

    args = parser.parse_args()

    if not args.device_name and not args.device_address:
        parser.print_help()
        print("\n[ERROR] Must specify either --device-name or --device-address")
        sys.exit(1)

    # Run async function
    unlock_code = asyncio.run(
        run_get_unlock_code(
            device_name=args.device_name,
            device_address=args.device_address,
            timeout=args.timeout
        )
    )

    if unlock_code:
        print(f"\n{'='*60}")
        print(f"[SUCCESS] Unlock code obtained!")
        print(f"{'='*60}")
        print(f"Hex: {unlock_code.hex()}")
        print(f"Bytes: {list(unlock_code)}")
        print(f"Length: {len(unlock_code)} bytes")
        print("\nYou can use this unlock code with control_blinds.py:")
        print(f'  --unlock-hex "{unlock_code.hex()}"')
        print("="*60)
    else:
        print("\n[FAILED] Could not obtain unlock code")
        print("\nTROUBLESHOOTING:")
        print("  1. Make sure the remote is powered on and advertising")
        print("  2. Make sure no other device is connected to the remote")
        print("  3. Try moving closer to the remote")
        print("  4. Try scanning first with: python src/scan.py")
        sys.exit(1)


if __name__ == "__main__":
    main()
