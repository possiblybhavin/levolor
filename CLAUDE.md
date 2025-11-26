# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Python-based Bluetooth Low Energy (BLE) controller for Levolor motorized blinds. The project implements a reverse-engineered BLE protocol that allows programmatic control of Levolor blind remotes **without pairing or encryption**.

The protocol was discovered via Android HCI snoop logging and packet analysis (see `implementation-notes/` directory for captures and specifications).

**Key Discovery:** A community-discovered "null-write" method allows obtaining unlock codes programmatically without requiring button presses, making this ideal for automation.

## Development Environment

### Setup
```bash
# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On macOS/Linux

# Install dependencies
pip install bleak>=2.0.0
```

### Dependencies
- **bleak 2.0.0+**: BLE library for Python (cross-platform)
- Python 3.7+ (async/await support required)

## Main CLI Tool

### levolor.py - User-Friendly Interface

The primary interface for controlling Levolor blinds. Automatically handles unlock codes and group resolution.

```bash
# List all discoverable remotes
python levolor.py ls

# List groups on a specific remote
python levolor.py ls "Living Room"

# Control shade movements
python levolor.py <movement> <remote_name> <group_name|all>
```

**Movements:** up, down, open, close, fav, stop

**Examples:**
```bash
# List all remotes
python levolor.py ls

# List groups on "Living Room" remote
python levolor.py ls "Living Room"
# Output:
#   Group 1: Front Window
#   Group 2: Side Window
#   all: All groups

# Control shades
python levolor.py down "Living Room" "Front Window"
python levolor.py up "Living Room" "Group 2"
python levolor.py stop "Living Room" "all"
python levolor.py fav "Bedroom" "all"
```

**Features:**
- ✅ No manual unlock codes required (obtained automatically)
- ✅ User-friendly group names ("Front Window" or "Group 1")
- ✅ Automatic device discovery
- ✅ All movement types supported
- ✅ Works with individual groups or "all"

## Architecture

The Levolor BLE protocol consists of two main parts:

### 1. Unlock Code Retrieval

**Two Methods Available:**

#### Method 1: Null-Write (Recommended - No Button Press)
**Community Discovery:** Writing a null (zero-length) value to the unlock characteristic allows reading the unlock code programmatically.

```python
# Write null value to unlock
await client.write_gatt_char(UNLOCK_UUID, bytearray(), response=True)

# Read unlock code back
unlock_code = await client.read_gatt_char(UNLOCK_UUID)
```

**Advantages:**
- No user interaction required
- Works on every connection
- Ideal for automation

#### Method 2: Button Press Notification (Original Method)
The original pairing method requires long-pressing the "All" button on the physical remote, which triggers a notification containing the unlock code. This is only needed for initial discovery/debugging.

**Characteristic UUID:** `ab529101-5310-483a-b4d3-7f1eaa8134a0`

### 2. Configuration Reading Protocol

**See:** `implementation-notes/levolor_pairing_spec.md`

Allows reading remote configuration:
- Remote name
- Group count and names
- Scene names

**Key Characteristics (UUIDs):**
- **Remote name:** `ab529305-5310-483a-b4d3-7f1eaa8134a0`
- **Group count:** `ab529303-5310-483a-b4d3-7f1eaa8134a0`
- **Command request:** `ab529311-5310-483a-b4d3-7f1eaa8134a0` (write queries)
- **Command response:** `ab529312-5310-483a-b4d3-7f1eaa8134a0` (read results)

**Group query format:**
- Write `f0:f4:XX` to command request (XX = group bitmask)
- Read response: `f0:01:XX:00:LL:[UTF-8 NAME]`

### 3. Control Protocol

**See:** `implementation-notes/levolor_control_protocol_spec.md`

Sends movement commands to shades.

**Key Characteristics (UUIDs):**
- **Unlock characteristic:** `ab529101-5310-483a-b4d3-7f1eaa8134a0` (write unlock code before commands)
- **Command characteristic:** `ab529201-5310-483a-b4d3-7f1eaa8134a0` (send movement commands)

**Movement command format:** `f1 XX YY`
- `XX`: Direction code
  - 0x01 = up
  - 0x02 = down
  - 0x03 = close
  - 0x04 = open
  - 0x05 = favorite
  - 0x06 = stop
- `YY`: Group bitmask
  - Group 1: 0x01
  - Group 2: 0x02
  - Group 3: 0x04
  - Group 4: 0x08
  - Group 5: 0x10
  - Group 6: 0x20
  - All: 0x3f

**Critical:** Send unlock code immediately before each movement command.

## Source Files

### Main Tools

- **`levolor.py`**: Primary CLI interface (recommended for all users)
  - User-friendly commands for discovery and control
  - Automatically handles unlock codes via null-write method
  - Resolves group names to bitmasks
  - Full error handling and troubleshooting hints

- **`src/get_unlock_code.py`**: Utility to obtain unlock code programmatically
  - Uses null-write method (no button press required)
  - Useful for debugging or manual unlock code retrieval
  - Returns unlock code in hex format

### Low-Level Tools

- **`src/control_blinds.py`**: Low-level control tool (legacy)
  - Requires manual unlock code input
  - Useful for testing with specific unlock codes
  - Direct handle-based access (may vary by platform)

- **`src/scan.py`**: Simple BLE scanner utility
  - Discovers all nearby BLE devices
  - Useful for finding device addresses

- **`src/dump_gatt.py`**: GATT table introspection tool
  - Dumps all services/characteristics/descriptors
  - Outputs to `gatt_table.json`
  - Useful for discovering UUIDs and handles on new devices

## Common Commands

### Using the Main CLI (Recommended)

```bash
# Discover remotes
python levolor.py ls

# List groups on a remote
python levolor.py ls "Living Room"

# Control shades
python levolor.py down "Living Room" "Front Window"
python levolor.py up "Living Room" "all"
python levolor.py stop "Living Room" "Group 2"
python levolor.py fav "Bedroom" "all"
```

### Getting Unlock Code (If Needed)

```bash
# Get unlock code programmatically (no button press)
python src/get_unlock_code.py --device-name "Living Room"

# Output: Hex: b072
```

### Low-Level Control (Advanced)

```bash
# Direct control with unlock code (if you already have it)
python src/control_blinds.py \
  --device-name "Living Room" \
  --unlock-hex "b072" \
  --direction down \
  --group-mask-hex "3f"
```

### Scanning and Debugging

```bash
# Scan for all BLE devices
python src/scan.py

# Dump GATT table (macOS UUID format)
python src/dump_gatt.py "308CA3A8-3EEF-7141-A399-ED8FF0AC257C"

# Dump GATT table (Linux MAC format)
python src/dump_gatt.py "AA:BB:CC:DD:EE:FF"
```

## Key Implementation Details

### Null-Write Unlock Method

The most important discovery for this project. Instead of requiring button presses or packet capture analysis:

```python
from bleak import BleakClient

UNLOCK_UUID = "ab529101-5310-483a-b4d3-7f1eaa8134a0"

async with BleakClient(device) as client:
    # Write null (empty) value to unlock characteristic
    await client.write_gatt_char(UNLOCK_UUID, bytearray(), response=True)

    # Read unlock code back
    unlock_code = await client.read_gatt_char(UNLOCK_UUID)
    print(f"Unlock code: {unlock_code.hex()}")
```

This works on every connection and requires no user interaction.

### Bleak 2.x Compatibility

The code is written for bleak 2.0.0+:
- Services are discovered automatically on connection (no need to call `get_services()`)
- Access `client.services` directly after connection
- Use UUIDs instead of handles for cross-platform compatibility
- Use BLEDevice objects (not just addresses) for reliable macOS connections

### Cross-Platform Considerations

**Handle Numbers:**
- Handle numbers **vary by platform** (Android vs macOS vs Linux)
- Android HCI captures show handle 0x0025 for commands
- macOS shows handle 0x0024 for commands
- **Always use UUIDs** for characteristics, not handle numbers

**Device Discovery:**
- Levolor remotes advertise with random BLE addresses that change
- Discovery is done by advertised name (e.g., "Living Room", "LEVOLOR")
- On macOS, use the BLEDevice object directly instead of just the address string

### Device Discovery

```python
from bleak import BleakScanner

# Scan for devices
devices = await BleakScanner.discover(timeout=10.0)

# Find by name
for device in devices:
    if device.name == "Living Room":
        # Use device object directly for connection (macOS)
        async with BleakClient(device) as client:
            # ...
```

### Group Mask Calculation

To control multiple groups simultaneously, OR the group bits:
- Group 1: 0x01
- Group 2: 0x02
- Group 3: 0x04
- Group 4: 0x08
- Group 5: 0x10
- Group 6: 0x20
- All: 0x3f (0x01 | 0x02 | 0x04 | 0x08 | 0x10 | 0x20)
- Groups 1+3+6: 0x25 (0x01 | 0x04 | 0x20)

## Testing Workflow

### Quick Test

```bash
# 1. Scan for remotes
python levolor.py ls

# 2. List groups on your remote
python levolor.py ls "Living Room"

# 3. Test a safe command (stop)
python levolor.py stop "Living Room" "all"

# 4. Try movement commands
python levolor.py up "Living Room" "Group 1"
```

### Debugging Connection Issues

1. **Device not found:**
   - Ensure device is powered and advertising
   - Try pressing a button on the remote to wake it up
   - Check device name matches exactly (case-sensitive)
   - Run `python src/scan.py` to see all devices

2. **Connection fails:**
   - Check that no other app/device is connected
   - BLE devices typically only accept one connection
   - Try disconnecting other apps (official Levolor app, etc.)

3. **Commands don't work:**
   - Verify unlock code is being obtained correctly
   - Check that correct characteristic UUIDs are used
   - Try running `python src/dump_gatt.py <address>` to verify GATT structure

4. **Group names not showing:**
   - Ensure remote has groups configured
   - Check group count with `python levolor.py ls "<remote>"`
   - Verify command/response characteristic UUIDs are correct

## Protocol Reverse Engineering Notes

The `implementation-notes/` directory contains comprehensive protocol documentation:

### Protocol Specifications

- **`levolor_pairing_spec.md`**: Complete pairing and configuration reading protocol
  - Two methods: null-write (recommended) and button press (original)
  - How to discover remotes
  - How to read remote name, group names, and scene names
  - Command/response format for querying configuration
  - Full Python examples for Home Assistant integration

- **`levolor_control_protocol_spec.md`**: Complete control protocol specification
  - Movement command format and codes
  - Group bitmask calculation
  - Unlock/command sequence
  - Connection management best practices
  - Full Python examples with error handling

- **`levolor_control_spec.md`**: Original simplified control spec (legacy)

### Packet Captures

- **`levolor_control_btsnoop_hci.pcap`**: HCI snoop capture of control commands (Android)
- **`levolor_pairing_btsnoop_hci.pcap`**: HCI snoop capture of pairing process (Android)
- **`levolor_control_packets.json`**: Exported packet data from control session
- **`levolor_pairing_packets.json`**: Exported packet data from pairing session

### Purpose

These files document the complete reverse engineering process and can be used to:
- Verify characteristic UUIDs on different firmware versions
- Understand the complete BLE interaction sequence
- Build Home Assistant integrations or other control software
- Debug protocol issues by comparing with known-good captures
- Port to other platforms or languages

## Important Notes

### No Pairing Required

The Levolor BLE protocol does **not** require traditional BLE pairing, bonding, or encryption. You can:
1. Discover the device by name
2. Connect directly
3. Obtain unlock code via null-write
4. Send commands immediately

### Unlock Codes

- Each remote has a unique, device-specific unlock code
- Unlock codes are typically 2 bytes (e.g., `b0:72`)
- The null-write method makes them easy to obtain programmatically
- No need for packet capture analysis anymore!

### Community Credit

The null-write unlock method was discovered by the community. Quote from the discovery:
> "One thing I found recently helps. Writing a null value (zero length) to the AB529101 characteristic also unlocks the remote. You can then read back the key value or simply unlock it each time you connect with the null write."

This discovery makes the entire protocol practical for automation without requiring physical interaction with the remote.
