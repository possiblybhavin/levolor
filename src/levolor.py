#!/usr/bin/env python3
"""
Levolor Blind Control CLI

A command-line interface for discovering and controlling Levolor motorized blinds.

Commands:
    ls                          List all discoverable Levolor remotes
    ls <remote_name>            List groups configured on a specific remote
    <movement> <remote> <group> Control shade movements

Movements: up, down, open, close, fav, stop

Examples:
    python levolor.py ls
    python levolor.py ls "Living Room"
    python levolor.py down "Living Room" "Group 1"
    python levolor.py up "Living Room" "all"
    python levolor.py fav "Bedroom" "Group 2"
"""
import argparse
import asyncio
import sys
from typing import Optional, Dict, List, Tuple

from bleak import BleakClient, BleakScanner

# ============================================================================
# Protocol Constants
# ============================================================================

# Characteristic UUIDs
UNLOCK_UUID = "ab529101-5310-483a-b4d3-7f1eaa8134a0"
COMMAND_UUID = "ab529201-5310-483a-b4d3-7f1eaa8134a0"
REMOTE_NAME_UUID = "ab529305-5310-483a-b4d3-7f1eaa8134a0"
GROUP_COUNT_UUID = "ab529303-5310-483a-b4d3-7f1eaa8134a0"
CMD_REQUEST_UUID = "ab529311-5310-483a-b4d3-7f1eaa8134a0"
CMD_RESPONSE_UUID = "ab529312-5310-483a-b4d3-7f1eaa8134a0"

# Movement command codes
MOVEMENT_CODES = {
    'up': 0x01,
    'down': 0x02,
    'close': 0x03,
    'open': 0x04,
    'fav': 0x05,
    'stop': 0x06
}

# Group bitmasks
GROUP_MASKS = {
    1: 0x01,
    2: 0x02,
    3: 0x04,
    4: 0x08,
    5: 0x10,
    6: 0x20,
    'all': 0x3f
}


# ============================================================================
# Discovery Functions
# ============================================================================

async def scan_for_remotes(timeout: float = 10.0) -> List[Tuple[str, str]]:
    """
    Scan for Levolor BLE remotes.

    Args:
        timeout: How long to scan (seconds)

    Returns:
        List of (name, address) tuples
    """
    print(f"Scanning for Levolor remotes ({timeout}s)...")
    devices = await BleakScanner.discover(timeout=timeout)

    remotes = []
    for device in devices:
        if device.name:
            # Look for Levolor service or common names
            # Most Levolor remotes have custom names set by users
            remotes.append((device.name, device.address))

    return remotes


async def find_remote_by_name(name: str, timeout: float = 10.0):
    """
    Find a remote by its advertised name.

    Args:
        name: Remote name to search for
        timeout: Scan timeout

    Returns:
        BLEDevice object if found, None otherwise
    """
    print(f"Searching for remote '{name}'...")
    devices = await BleakScanner.discover(timeout=timeout)

    for device in devices:
        if device.name and device.name == name:
            return device

    return None


# ============================================================================
# Protocol Functions
# ============================================================================

async def get_unlock_code(client: BleakClient) -> bytes:
    """
    Get unlock code using null-write method.

    Args:
        client: Connected BleakClient

    Returns:
        Unlock code as bytes
    """
    # Write null value to unlock
    await client.write_gatt_char(UNLOCK_UUID, bytearray(), response=True)

    # Read unlock code back
    unlock_code = await client.read_gatt_char(UNLOCK_UUID)
    return bytes(unlock_code)


async def send_unlock(client: BleakClient, unlock_code: bytes):
    """
    Send unlock code to remote.

    Args:
        client: Connected BleakClient
        unlock_code: Unlock code bytes
    """
    await client.write_gatt_char(UNLOCK_UUID, unlock_code, response=True)


async def get_remote_info(client: BleakClient) -> Dict:
    """
    Read basic remote information.

    Args:
        client: Connected BleakClient

    Returns:
        Dict with remote_name and group_count
    """
    # Read remote name
    remote_name_bytes = await client.read_gatt_char(REMOTE_NAME_UUID)
    remote_name = remote_name_bytes.decode('utf-8').strip()

    # Read group count
    group_count_bytes = await client.read_gatt_char(GROUP_COUNT_UUID)
    group_count = group_count_bytes[0]

    return {
        'remote_name': remote_name,
        'group_count': group_count
    }


async def read_group_name(client: BleakClient, group_mask: int) -> Optional[str]:
    """
    Read the name of a specific group.

    Args:
        client: Connected BleakClient
        group_mask: Group bitmask (0x01, 0x02, 0x04, etc.)

    Returns:
        Group name or None if not configured
    """
    # Write group query command: f0 f4 XX
    query = bytes([0xf0, 0xf4, group_mask])
    await client.write_gatt_char(CMD_REQUEST_UUID, query, response=True)

    # Small delay to ensure response is ready
    await asyncio.sleep(0.1)

    # Read response: f0 01 XX 00 LL [NAME_BYTES]
    response = await client.read_gatt_char(CMD_RESPONSE_UUID)

    if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
        name_length = response[4]
        if name_length > 0:
            name = response[5:5+name_length].decode('utf-8').strip()
            return name if name else None

    return None


async def list_groups(client: BleakClient) -> Dict[int, str]:
    """
    List all configured groups on a remote.

    Args:
        client: Connected BleakClient

    Returns:
        Dict mapping group number to group name
    """
    groups = {}

    for group_num in range(1, 7):
        group_mask = GROUP_MASKS[group_num]
        name = await read_group_name(client, group_mask)
        if name:
            groups[group_num] = name

    return groups


async def send_movement_command(client: BleakClient, unlock_code: bytes,
                                direction: str, group_mask: int):
    """
    Send a movement command to the remote.

    Args:
        client: Connected BleakClient
        unlock_code: Unlock code bytes
        direction: Movement direction (up, down, open, close, fav, stop)
        group_mask: Group bitmask
    """
    # First send unlock code
    await send_unlock(client, unlock_code)

    # Small delay between unlock and command
    await asyncio.sleep(0.05)

    # Build movement command: f1 XX YY
    direction_code = MOVEMENT_CODES[direction]
    command = bytes([0xf1, direction_code, group_mask])

    # Send to command characteristic
    await client.write_gatt_char(COMMAND_UUID, command, response=True)


# ============================================================================
# CLI Command Handlers
# ============================================================================

async def cmd_list_remotes():
    """Handle 'ls' command - list all remotes."""
    remotes = await scan_for_remotes(timeout=10.0)

    if not remotes:
        print("\nNo remotes found.")
        print("\nTroubleshooting:")
        print("  - Make sure the remote is powered on")
        print("  - Try pressing a button on the remote to wake it up")
        print("  - Move closer to the remote")
        return 1

    print(f"\nFound {len(remotes)} remote(s):\n")
    for name, address in sorted(remotes):
        print(f"  {name}")
        print(f"    Address: {address}")
        print()

    return 0


async def cmd_list_groups(remote_name: str):
    """Handle 'ls <remote_name>' command - list groups on a remote."""
    # Find the remote
    device = await find_remote_by_name(remote_name, timeout=10.0)
    if not device:
        print(f"\nError: Remote '{remote_name}' not found")
        print("\nTry running: python levolor.py ls")
        return 1

    print(f"Found remote at {device.address}")
    print(f"Connecting...")

    # Connect and read groups
    async with BleakClient(device, timeout=15.0) as client:
        if not client.is_connected:
            print("Error: Failed to connect")
            return 1

        print("Connected")

        # Get unlock code
        print("Getting unlock code...")
        unlock_code = await get_unlock_code(client)

        # Read remote info
        info = await get_remote_info(client)
        print(f"Remote: {info['remote_name']}")
        print(f"Configured groups: {info['group_count']}\n")

        # Read all groups
        print("Reading groups...")
        groups = await list_groups(client)

        if not groups:
            print("  No groups configured")
            return 0

        print(f"\nGroups on '{remote_name}':\n")
        for group_num in sorted(groups.keys()):
            print(f"  Group {group_num}: {groups[group_num]}")

        print(f"\n  all: All groups")
        print()

    return 0


async def cmd_move_shades(movement: str, remote_name: str, group_name: str):
    """Handle movement command - control shades."""
    # Validate movement
    if movement not in MOVEMENT_CODES:
        print(f"Error: Invalid movement '{movement}'")
        print(f"Valid movements: {', '.join(MOVEMENT_CODES.keys())}")
        return 1

    # Find the remote
    device = await find_remote_by_name(remote_name, timeout=10.0)
    if not device:
        print(f"Error: Remote '{remote_name}' not found")
        print("\nTry running: python levolor.py ls")
        return 1

    print(f"Connecting to '{remote_name}'...")

    # Connect and send command
    async with BleakClient(device, timeout=15.0) as client:
        if not client.is_connected:
            print("Error: Failed to connect")
            return 1

        # Get unlock code
        unlock_code = await get_unlock_code(client)

        # Resolve group name to bitmask
        if group_name.lower() == 'all':
            group_mask = GROUP_MASKS['all']
            target_desc = "all groups"
        else:
            # Read groups to find the matching name
            groups = await list_groups(client)

            # Try to match by name
            group_num = None
            for num, name in groups.items():
                if name.lower() == group_name.lower():
                    group_num = num
                    break

            # Try to match by "Group X" format
            if group_num is None and group_name.lower().startswith('group '):
                try:
                    group_num = int(group_name.split()[1])
                    if group_num not in groups:
                        group_num = None
                except (IndexError, ValueError):
                    pass

            if group_num is None:
                print(f"Error: Group '{group_name}' not found")
                print(f"\nAvailable groups:")
                for num, name in sorted(groups.items()):
                    print(f"  Group {num}: {name}")
                print(f"  all")
                return 1

            group_mask = GROUP_MASKS[group_num]
            target_desc = f"'{groups[group_num]}' (Group {group_num})"

        # Send movement command
        print(f"Sending '{movement}' command to {target_desc}...")
        await send_movement_command(client, unlock_code, movement, group_mask)
        print("Command sent successfully")

    return 0


# ============================================================================
# Main CLI Entry Point
# ============================================================================

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Levolor Blind Control CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  ls                          List all discoverable Levolor remotes
  ls <remote_name>            List groups on a specific remote
  <movement> <remote> <group> Control shade movements

Movements:
  up, down, open, close, fav, stop

Examples:
  # List all remotes
  python levolor.py ls

  # List groups on a remote
  python levolor.py ls "Living Room"

  # Move shades
  python levolor.py down "Living Room" "Group 1"
  python levolor.py up "Living Room" "all"
  python levolor.py fav "Bedroom" "Front Window"
  python levolor.py stop "Living Room" "all"

Group Names:
  - Use exact group name from 'ls <remote>' output
  - Or use "Group 1", "Group 2", etc.
  - Or use "all" for all groups
"""
    )

    parser.add_argument('command', help='Command or movement type')
    parser.add_argument('arg1', nargs='?', help='Remote name (for ls) or remote name (for movements)')
    parser.add_argument('arg2', nargs='?', help='Group name (for movements)')

    args = parser.parse_args()

    # Parse command
    if args.command == 'ls':
        if args.arg1:
            # ls <remote_name> - list groups
            exit_code = asyncio.run(cmd_list_groups(args.arg1))
        else:
            # ls - list remotes
            exit_code = asyncio.run(cmd_list_remotes())
    elif args.command in MOVEMENT_CODES:
        # <movement> <remote> <group>
        if not args.arg1 or not args.arg2:
            parser.print_help()
            print(f"\nError: '{args.command}' command requires <remote> and <group> arguments")
            sys.exit(1)
        exit_code = asyncio.run(cmd_move_shades(args.command, args.arg1, args.arg2))
    else:
        parser.print_help()
        print(f"\nError: Unknown command or movement '{args.command}'")
        print(f"Valid movements: {', '.join(MOVEMENT_CODES.keys())}")
        sys.exit(1)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
