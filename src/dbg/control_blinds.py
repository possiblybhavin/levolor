#!/usr/bin/env python3
import argparse
import asyncio
from typing import Optional

from bleak import BleakClient, BleakScanner


# Handles from the reverse-engineered post
UNLOCK_HANDLE = 0x0021
COMMAND_HANDLE = 0x0025

# Movement mapping (XX byte in f1 XX YY)
DIRECTION_CODES = {
    "up": 0x01,
    "down": 0x02,
    "close": 0x03,
    "open": 0x04,
    "fav": 0x05,
    "favorite": 0x05,
    "stop": 0x06,
}


async def find_device_by_name(name: str, timeout: float = 10.0) -> Optional[str]:
    """Scan for a BLE device by advertised name and return its address/ID."""
    print(f"Scanning for BLE devices (looking for name: {name!r})...")
    devices = await BleakScanner.discover(timeout=timeout)
    for d in devices:
        # Case-insensitive exact match; tweak if you want "startswith" behavior
        if d.name and d.name.lower() == name.lower():
            print(f"Found device: {d.name} [{d.address}]")
            return d.address

    print("No matching device found.")
    return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Control Levolor blinds via BLE (unlock + command)."
    )

    parser.add_argument(
        "--device-name",
        required=True,
        help="Advertised BLE name of the remote (e.g. 'LEVOLOR')",
    )

    parser.add_argument(
        "--unlock-hex",
        required=True,
        help="Unlock code as a hex string (no spaces), e.g. '0123456789abcdef'",
    )

    parser.add_argument(
        "--direction",
        required=True,
        choices=sorted(DIRECTION_CODES.keys()),
        help="Movement direction (up, down, open, close, fav, stop)",
    )

    parser.add_argument(
        "--group-mask-hex",
        required=True,
        help=(
            "Group bitmask as 2-digit hex (YY). "
            "Example: '3f' for all groups, '01' for group 1, '25' for groups 1,3,6."
        ),
    )

    parser.add_argument(
        "--no-unlock",
        action="store_true",
        help="Skip sending unlock (for testing if the device is already unlocked).",
    )

    return parser.parse_args()


async def main_async() -> None:
    args = parse_args()

    # Convert unlock & group mask from hex
    try:
        unlock_bytes = bytes.fromhex(args.unlock_hex)
    except ValueError:
        raise SystemExit("ERROR: --unlock-hex must be valid hex (no spaces).")

    try:
        group_mask = int(args.group_mask_hex, 16)
    except ValueError:
        raise SystemExit("ERROR: --group-mask-hex must be a valid hex value, e.g. '3f'.")

    if not (0 <= group_mask <= 0x3F):
        print("WARNING: group mask typically uses only lower 6 bits (0x00–0x3F).")

    # Map direction to XX
    direction_key = args.direction.lower()
    direction_code = DIRECTION_CODES[direction_key]

    # Build command bytes: f1 XX YY
    command_bytes = bytes([0xF1, direction_code, group_mask])

    # Find device by name
    address = await find_device_by_name(args.device_name)
    if address is None:
        raise SystemExit("Could not find device with that name.")

    print(f"Connecting to {address}...")
    async with BleakClient(address) as client:
        if not client.is_connected:
            raise SystemExit("Failed to connect to device.")

        print("Connected.")

        # Optional: show services (debug)
        # for svc in client.services:
        #     print(svc)

        # 1) Send unlock (write-with-response)
        if not args.no_unlock:
            print(f"Writing unlock to handle 0x{UNLOCK_HANDLE:04x}: {unlock_bytes.hex()}")
            await client.write_gatt_char(
                UNLOCK_HANDLE,
                unlock_bytes,
                response=True,
            )
            print("Unlock write done.")

        # 2) Send movement command (write-with-response)
        print(
            f"Writing command to handle 0x{COMMAND_HANDLE:04x}: "
            f"{command_bytes.hex()} (direction={direction_key}, mask=0x{group_mask:02x})"
        )
        await client.write_gatt_char(
            COMMAND_HANDLE,
            command_bytes,
            response=True,
        )
        print("Command write done.")


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
