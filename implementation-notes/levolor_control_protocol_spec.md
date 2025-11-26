# Levolor Bluetooth Control Protocol

Reverse-engineered Bluetooth Low Energy (BLE) control protocol for Levolor blind remotes.
This document describes how to issue movement commands to control shades programmatically for a Home Assistant integration.

---

## Overview

The Levolor remote uses a simple two-step command protocol:

1. **Unlock** - Send device-specific unlock code to activate control session
2. **Control** - Send movement command to one or more shade groups

All commands are sent via BLE GATT Write operations. No pairing, bonding, or encryption is required.

---

## BLE Connection

- The remote advertises using a **random BLE address** that may change between power cycles
- BLE roles:
  - **Remote:** Peripheral
  - **Controller:** Central (phone/app/computer)
- No bonding or security required
- All commands use **ATT Write Request** packets (write with response)
- Discovery is done by advertised name, not address

---

## Service and Characteristics

### Service UUID

Custom service: `a03481aa-1e7f-d3b4-3a48-1053-009152ab` (reversed byte order in UUID format: `ab529100-5310-483a-b4d3-7f1eaa8134a0`)

### Control Characteristics Summary

| Handle | UUID (bytes 12-13) | Full UUID | Purpose | Properties |
|--------|-------------------|-----------|---------|------------|
| 0x0021 | 91:01 | ab:52:91:01:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Unlock session | Write |
| 0x0025 | 91:02 | ab:52:91:02:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Control command | Write / WriteWithoutResponse |

**Note:** While UUIDs are provided for robustness, handle-based access (0x0021 and 0x0025) works reliably across devices.

---

## 1. Unlock Characteristic

**Handle:** `0x0021`
**UUID:** `ab:52:91:01:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0`
**Properties:** Write
**Description:** Activates a short-lived control session. **Must be sent before every movement command.**

### Unlock Write Format

```
Write to handle 0x0021: <unlock_code>
```

The unlock code is a **device-specific byte sequence** (typically 8-16 bytes) that must be discovered via:
- Android HCI snoop log (Developer Options → Enable Bluetooth HCI snoop log)
- BLE packet sniffer (e.g., Wireshark, nRF Sniffer, Ubertooth)
- Packet captures from official mobile app

### Discovering Your Unlock Code

1. **Enable Android HCI logging:**
   - Settings → Developer Options → Enable Bluetooth HCI snoop log
   - Use official Levolor app to control a shade
   - Retrieve log: `/sdcard/Android/data/btsnoop_hci.log`

2. **Open in Wireshark:**
   - Filter: `bthci_acl && btatt`
   - Look for writes to handle `0x0021` immediately before control commands

3. **Extract unlock code:**
   - Find write packet to handle `0x0021`
   - Copy the value bytes (typically 8-16 bytes)
   - Example: `8a:7f:23:91:d4:45:a1:b7`

### Example Unlock Codes

**Note:** Unlock codes are unique per remote! These are examples only:

```
Remote 1: 8a:7f:23:91:d4:45:a1:b7
Remote 2: 3c:5e:12:aa:bb:cc:dd:ee:ff:11
```

### Python Example

```python
from bleak import BleakClient

UNLOCK_HANDLE = 0x0021
unlock_bytes = bytes.fromhex("8a7f2391d445a1b7")  # Your unlock code here

async with BleakClient(device_address) as client:
    await client.write_gatt_char(UNLOCK_HANDLE, unlock_bytes, response=True)
    print("Unlocked")
```

---

## 2. Control Command Characteristic

**Handle:** `0x0025`
**UUID:** `ab:52:91:02:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0`
**Properties:** Write / WriteWithoutResponse
**Description:** Issues a movement command to one or more shade groups.

### Control Frame Structure

All control commands have a 3-byte format:

```
f1 XX YY
```

Where:

| Byte | Name                  | Description |
|------|-----------------------|-------------|
| `f1` | Command prefix        | Always `0xf1` |
| `XX` | Movement command code | Movement type (up, down, open, close, etc.) |
| `YY` | Group bitmask         | Which shade groups to control |

---

## Movement Command Codes (`XX`)

| Action            | Code (Hex) | Decimal | Description |
|-------------------|------------|---------|-------------|
| Up                | `0x01`     | 1       | Move shade(s) up |
| Down              | `0x02`     | 2       | Move shade(s) down |
| Close shade       | `0x03`     | 3       | Close shade(s) (tilt closed for venetian blinds) |
| Open shade        | `0x04`     | 4       | Open shade(s) (tilt open for venetian blinds) |
| Favorite position | `0x05`     | 5       | Move to preset favorite position |
| Stop              | `0x06`     | 6       | Stop current movement |

### Movement Behavior

- **Up (0x01):** Raises the shade fully or until stopped
- **Down (0x02):** Lowers the shade fully or until stopped
- **Close (0x03):** For blinds with tilt, closes the slats; for shades, may close fully
- **Open (0x04):** For blinds with tilt, opens the slats; for shades, may open fully
- **Favorite (0x05):** Moves to user-programmed favorite position (set via physical remote)
- **Stop (0x06):** Immediately stops any ongoing movement

**Note:** The exact behavior of Open/Close vs Up/Down may vary by shade type (roller shade, cellular shade, venetian blind, etc.).

---

## Group Mask (`YY`)

The group mask is a **bitmask** where each bit corresponds to one of the 6 groups (buttons) on the remote.

### Bit Assignment

| Group | Bit Position | Binary     | Hex Value |
|-------|--------------|------------|-----------|
| 1     | Bit 0        | 00000001   | `0x01`    |
| 2     | Bit 1        | 00000010   | `0x02`    |
| 3     | Bit 2        | 00000100   | `0x04`    |
| 4     | Bit 3        | 00001000   | `0x08`    |
| 5     | Bit 4        | 00010000   | `0x10`    |
| 6     | Bit 5        | 00100000   | `0x20`    |
| **All** | Bits 0-5   | 00111111   | `0x3f`    |

### Controlling Multiple Groups

To control multiple groups simultaneously, **OR the bit values together**.

#### Examples

| Groups to Control | Calculation | Binary     | Hex Value |
|-------------------|-------------|------------|-----------|
| Group 1 only      | 0x01        | 00000001   | `0x01`    |
| Group 2 only      | 0x02        | 00000010   | `0x02`    |
| Groups 1 + 2      | 0x01 \| 0x02 | 00000011   | `0x03`    |
| Groups 1 + 3 + 6  | 0x01 \| 0x04 \| 0x20 | 00100101 | `0x25` |
| All groups        | 0x3f        | 00111111   | `0x3f`    |

#### Python Helper Function

```python
def groups_to_mask(groups: list[int]) -> int:
    """
    Convert list of group numbers (1-6) to bitmask.

    Args:
        groups: List of group numbers, e.g., [1, 3, 6]

    Returns:
        Bitmask value, e.g., 0x25
    """
    mask = 0
    for group in groups:
        if 1 <= group <= 6:
            mask |= (1 << (group - 1))
    return mask

# Examples
groups_to_mask([1])          # 0x01
groups_to_mask([1, 2])       # 0x03
groups_to_mask([1, 3, 6])    # 0x25
groups_to_mask([1,2,3,4,5,6]) # 0x3f
```

---

## Command Examples

### Move All Shades Down

```
Handle: 0x0025
Value:  f1 02 3f
```

- `f1` = Command prefix
- `02` = Down
- `3f` = All groups

### Move Group 1 Up

```
Handle: 0x0025
Value:  f1 01 01
```

- `f1` = Command prefix
- `01` = Up
- `01` = Group 1

### Move Groups 1, 3, and 6 to Favorite Position

```
Handle: 0x0025
Value:  f1 05 25
```

- `f1` = Command prefix
- `05` = Favorite position
- `25` = Groups 1, 3, 6 (0x01 | 0x04 | 0x20)

### Stop Group 2

```
Handle: 0x0025
Value:  f1 06 02
```

- `f1` = Command prefix
- `06` = Stop
- `02` = Group 2

---

## Required Command Sequence

**CRITICAL:** Every control command requires the following two-step sequence:

### Step 1: Send Unlock

```
Write to 0x0021: <unlock_code>
```

### Step 2: Send Control Command

```
Write to 0x0025: f1 XX YY
```

**Timing:** The unlock and control command must be sent in close succession. If too much time passes (typically > 5-10 seconds), the session expires and the unlock must be resent.

---

## Complete Python Example (Bleak)

### Basic Example

```python
from bleak import BleakClient

UNLOCK_HANDLE = 0x0021
COMMAND_HANDLE = 0x0025

# Your device-specific unlock code (discover using packet capture)
UNLOCK_CODE = bytes.fromhex("8a7f2391d445a1b7")

async def control_shade(device_address, direction, group_mask):
    """
    Control Levolor shade(s).

    Args:
        device_address: BLE address/UUID of the remote
        direction: Movement code (0x01-0x06)
        group_mask: Group bitmask (0x01-0x3f)
    """
    command_bytes = bytes([0xf1, direction, group_mask])

    async with BleakClient(device_address) as client:
        # Step 1: Unlock
        await client.write_gatt_char(UNLOCK_HANDLE, UNLOCK_CODE, response=True)

        # Step 2: Send command
        await client.write_gatt_char(COMMAND_HANDLE, command_bytes, response=True)

        print(f"Sent command: {command_bytes.hex()}")

# Usage examples
import asyncio

# Move all shades down
asyncio.run(control_shade("AA:BB:CC:DD:EE:FF", 0x02, 0x3f))

# Move group 1 up
asyncio.run(control_shade("AA:BB:CC:DD:EE:FF", 0x01, 0x01))

# Stop group 2
asyncio.run(control_shade("AA:BB:CC:DD:EE:FF", 0x06, 0x02))
```

### Advanced Example with Command Mapping

```python
from bleak import BleakClient, BleakScanner
from enum import IntEnum
from typing import List

class Direction(IntEnum):
    UP = 0x01
    DOWN = 0x02
    CLOSE = 0x03
    OPEN = 0x04
    FAVORITE = 0x05
    STOP = 0x06

class LevolorRemote:
    """Controller for Levolor BLE remote."""

    UNLOCK_HANDLE = 0x0021
    COMMAND_HANDLE = 0x0025

    def __init__(self, address: str, unlock_code: bytes):
        """
        Initialize remote controller.

        Args:
            address: BLE address of the remote
            unlock_code: Device-specific unlock code (8-16 bytes)
        """
        self.address = address
        self.unlock_code = unlock_code

    @staticmethod
    def groups_to_mask(groups: List[int]) -> int:
        """Convert group numbers to bitmask."""
        mask = 0
        for group in groups:
            if 1 <= group <= 6:
                mask |= (1 << (group - 1))
        return mask

    async def send_command(self, direction: Direction, groups: List[int]):
        """
        Send movement command to shade(s).

        Args:
            direction: Direction enum value
            groups: List of group numbers (1-6)
        """
        group_mask = self.groups_to_mask(groups)
        command = bytes([0xf1, direction, group_mask])

        async with BleakClient(self.address) as client:
            # Unlock
            await client.write_gatt_char(
                self.UNLOCK_HANDLE,
                self.unlock_code,
                response=True
            )

            # Send command
            await client.write_gatt_char(
                self.COMMAND_HANDLE,
                command,
                response=True
            )

    async def up(self, groups: List[int]):
        """Move shade(s) up."""
        await self.send_command(Direction.UP, groups)

    async def down(self, groups: List[int]):
        """Move shade(s) down."""
        await self.send_command(Direction.DOWN, groups)

    async def stop(self, groups: List[int]):
        """Stop shade(s)."""
        await self.send_command(Direction.STOP, groups)

    async def favorite(self, groups: List[int]):
        """Move shade(s) to favorite position."""
        await self.send_command(Direction.FAVORITE, groups)

    async def close(self, groups: List[int]):
        """Close shade(s) (tilt closed for blinds)."""
        await self.send_command(Direction.CLOSE, groups)

    async def open(self, groups: List[int]):
        """Open shade(s) (tilt open for blinds)."""
        await self.send_command(Direction.OPEN, groups)

# Usage
async def main():
    # Initialize remote
    unlock_code = bytes.fromhex("8a7f2391d445a1b7")
    remote = LevolorRemote("AA:BB:CC:DD:EE:FF", unlock_code)

    # Control shades
    await remote.down([1, 2])        # Lower shades 1 and 2
    await asyncio.sleep(3)
    await remote.stop([1, 2])        # Stop them
    await asyncio.sleep(1)
    await remote.up([1])             # Raise shade 1
    await asyncio.sleep(2)
    await remote.favorite([1, 2, 3]) # Move to favorite position

asyncio.run(main())
```

---

## Connection Management

### Single Command

For one-off commands, connect, send command, and disconnect:

```python
async def send_single_command(address, unlock_code, direction, groups):
    async with BleakClient(address) as client:
        await client.write_gatt_char(0x0021, unlock_code, response=True)
        command = bytes([0xf1, direction, groups_to_mask(groups)])
        await client.write_gatt_char(0x0025, command, response=True)
```

### Multiple Commands (Persistent Connection)

For multiple commands in quick succession, maintain the connection:

```python
async def send_multiple_commands(address, unlock_code, commands):
    """
    Send multiple commands using a single connection.

    Args:
        address: BLE address
        unlock_code: Unlock bytes
        commands: List of (direction, groups) tuples
    """
    async with BleakClient(address) as client:
        for direction, groups in commands:
            # Send unlock before each command
            await client.write_gatt_char(0x0021, unlock_code, response=True)

            # Send command
            command = bytes([0xf1, direction, groups_to_mask(groups)])
            await client.write_gatt_char(0x0025, command, response=True)

            # Small delay between commands
            await asyncio.sleep(0.5)

# Usage
commands = [
    (Direction.DOWN, [1, 2]),     # Lower shades 1 and 2
    (Direction.STOP, [1, 2]),     # Stop them
    (Direction.UP, [1]),          # Raise shade 1
]
await send_multiple_commands(address, unlock_code, commands)
```

---

## Error Handling and Best Practices

### 1. Verify Connection

```python
async with BleakClient(address) as client:
    if not client.is_connected:
        raise RuntimeError("Failed to connect to remote")
    # ... send commands
```

### 2. Handle Disconnections

```python
from bleak.exc import BleakError

try:
    async with BleakClient(address, timeout=10.0) as client:
        await send_command(client, unlock_code, direction, groups)
except BleakError as e:
    print(f"BLE error: {e}")
    # Retry or alert user
```

### 3. Retry Logic

```python
async def send_command_with_retry(address, unlock_code, direction, groups, max_retries=3):
    for attempt in range(max_retries):
        try:
            async with BleakClient(address, timeout=10.0) as client:
                await client.write_gatt_char(0x0021, unlock_code, response=True)
                command = bytes([0xf1, direction, groups_to_mask(groups)])
                await client.write_gatt_char(0x0025, command, response=True)
                return  # Success
        except BleakError as e:
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(1)
```

### 4. Validate Inputs

```python
def validate_direction(direction: int):
    if not (0x01 <= direction <= 0x06):
        raise ValueError(f"Invalid direction: 0x{direction:02x}")

def validate_groups(groups: List[int]):
    if not all(1 <= g <= 6 for g in groups):
        raise ValueError(f"Groups must be 1-6, got: {groups}")
```

### 5. Timing Considerations

- **Unlock timeout:** Session expires after ~5-10 seconds of inactivity
- **Command spacing:** Wait 100-500ms between consecutive commands
- **Movement time:** Shades may take 10-30 seconds to complete full travel
- **Connection timeout:** Set reasonable timeout (10-15 seconds) for connection

---

## Home Assistant Integration Tips

### 1. Cover Entity

Map Levolor groups to Home Assistant cover entities:

```python
# Pseudo-code for HA integration
class LevolorCover(CoverEntity):
    async def async_open_cover(self):
        await self.remote.up([self.group])

    async def async_close_cover(self):
        await self.remote.down([self.group])

    async def async_stop_cover(self):
        await self.remote.stop([self.group])
```

### 2. Position Tracking

Levolor remotes do not report position. You must:
- Track position in software (time-based estimation)
- Use favorite position as a known reference point
- Mark as "unknown" after manual button presses

### 3. Group Control

Create:
- Individual cover entities for each group
- Group entities for controlling multiple shades
- Scene entities for favorite positions

### 4. Discovery

Use BLE advertisement name from pairing process:
- Remote name: "Living Room"
- Group names: "Front Window", "Side Window", etc.

### 5. Connection Pooling

Avoid excessive connections:
- Queue commands and batch them
- Maintain connection during active control
- Disconnect after idle timeout

---

## Troubleshooting

### Problem: Command doesn't work

**Causes:**
- Incorrect unlock code
- Unlock session expired
- Remote is off or out of range

**Solutions:**
- Re-capture unlock code from packet log
- Send unlock immediately before command
- Check battery and BLE range

### Problem: Intermittent failures

**Causes:**
- BLE interference
- Weak signal
- Multiple simultaneous connections

**Solutions:**
- Move closer to remote
- Avoid 2.4GHz WiFi interference
- Ensure only one controller at a time

### Problem: Wrong shades move

**Causes:**
- Incorrect group mask calculation
- Groups not configured as expected

**Solutions:**
- Verify group mask bits
- Re-read configuration (see pairing spec)
- Test each group individually

---

## Protocol Reverse Engineering Notes

- **No encryption:** All commands sent in cleartext
- **No authentication:** Unlock code is static, not cryptographically secure
- **No state reporting:** Remote does not report shade position or movement status
- **No acknowledgment:** Commands are fire-and-forget (no success/failure response)
- **Discovery method:** Android HCI snoop log is the most reliable method for finding unlock codes

---

## Related Documents

- `levolor_pairing_spec.md` - Pairing and configuration reading protocol
- `levolor_control_packets.json` - Raw packet capture of control commands
- `levolor_control_btsnoop_hci.pcap` - HCI snoop log of control session

---

## Appendix: ATT Opcodes

For reference, the ATT opcodes used in the protocol:

| Opcode | Name | Description |
|--------|------|-------------|
| 0x12   | Write Request | Write with response (used for unlock and commands) |
| 0x13   | Write Response | Acknowledgment from remote |
| 0x52   | Write Command | Write without response (alternative for commands) |

**Recommended:** Use Write Request (0x12) for reliability, even though Write Command (0x52) is faster.