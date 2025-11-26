# Levolor Bluetooth Pairing and Configuration Protocol

Reverse-engineered Bluetooth Low Energy (BLE) pairing and configuration protocol for Levolor blind remotes.
This document describes the pairing process, configuration reading, and remote discovery for building a Home Assistant integration.

---

## Overview

The Levolor remote pairing process involves:

1. **Discovery** - Scanning for and selecting a remote by advertised name
2. **Connection** - Connecting to the remote via BLE
3. **Unlock Code Retrieval** - Obtaining unlock code (null-write method recommended, no button press needed)
4. **Configuration Reading** - Reading remote name, group configurations, and scene configurations

No pairing, bonding, or encryption is required.

**Note:** The original pairing method required pressing the "All" button, but a community discovery found that writing a null value to the unlock characteristic achieves the same result without user interaction.

---

## BLE Connection

- The remote advertises using a **random BLE address** that can change between power cycles
- BLE roles:
  - **Remote:** Peripheral
  - **App/Controller:** Central (phone/computer)
- No bonding or security required
- Discovery is done by **advertised name** (not by address)

---

## Service Overview

The remote exposes a custom GATT service with UUID pattern:
- Service UUID: `a03481aa-1e7f-d3b4-3a48-1053-009152ab` (reversed byte order)
- All characteristics use the same base UUID with different byte 12-13 values

---

## GATT Characteristics Summary

| Handle | UUID (bytes 12-13) | Full UUID                                       | Purpose           | Properties   | Data Type    |
|--------|--------------------|-------------------------------------------------|-------------------|--------------|--------------|
| 0x0021 | 91:01              | ab:52:91:01:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Unlock            | Write/Notify | Notification |
| 0x002d | 93:02              | ab:52:93:02:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | ???               | Read         | 4 bytes      |
| 0x0030 | 93:03              | ab:52:93:03:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Group count       | Read         | 1 byte       |
| 0x0034 | 93:05              | ab:52:93:05:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Remote name       | Read         | String       |
| 0x0036 | 93:06              | ab:52:93:06:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Scene/config info | Read         | 3 bytes      |
| 0x0038 | 93:11              | ab:52:93:11:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Command request   | Write        | Variable     |
| 0x003a | 93:12              | ab:52:93:12:53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Command response  | Read         | Variable     |
| 0x0049 |                    | ab:52:     :53:10:48:3a:b4:d3:7f:1e:aa:81:34:a0 | Set Time          | Write        | 10 bytes     |

---

## Pairing Workflow

### 1. Discovery Phase

Scan for BLE devices and filter by advertised name.

```python
# Pseudo-code
devices = await scanner.discover(timeout=10.0)
levolor_remotes = [d for d in devices if d.name and "LEVOLOR" in d.name.upper()]
```

**Notes:**
- Remotes typically advertise as "LEVOLOR" or similar
- User may have renamed the remote (e.g., "Living Room")
- Use case-insensitive partial match for better UX

---

### 2. Connection and Service Discovery

```python
async with BleakClient(remote_address) as client:
    # Services are automatically discovered on connection (Bleak 2.x)
    services = client.services
```

---

### 3. Unlock Code Retrieval

The remote requires an unlock code before it will accept configuration read commands.
There are two methods to obtain the unlock code:

#### Method 1: Null-Write (Recommended - No Button Press)

**Community Discovery:** Writing a null (zero-length) value to the button characteristic unlocks the remote and allows reading the unlock code programmatically.

```python
# UUID for button/unlock characteristic
UNLOCK_UUID = "ab529101-5310-483a-b4d3-7f1eaa8134a0"

# Write null value to unlock
await client.write_gatt_char(UNLOCK_UUID, bytearray(), response=True)

# Read unlock code back
unlock_code = await client.read_gatt_char(UNLOCK_UUID)
# Example: bytes([0xb0, 0x72])
```

**Advantages:**
- No user interaction required
- Works immediately on every connection
- More reliable for automated systems

#### Method 2: Button Press Notification (Original Method)

The original pairing method requires the user to **long-press the "All" button** on the physical remote.

```python
unlock_code = None
unlock_event = asyncio.Event()

async def on_button_press(sender, data):
    nonlocal unlock_code
    unlock_code = bytes(data)
    unlock_event.set()
    print(f"Unlock code received: {data.hex()}")

# Subscribe to notifications
await client.start_notify(UNLOCK_UUID, on_button_press)

# Prompt user to press button
print("Please long-press the 'All' button on the remote...")

# Wait for notification
await asyncio.wait_for(unlock_event.wait(), timeout=30.0)
```

**Button Press Value:**
- Handle: `0x0021`
- Value: Typically `b0:72` (2 bytes, device-specific)
- This value is sent via notification when "All" button is long-pressed

**When to Use:**
- Only needed for initial discovery/debugging
- Official app uses this during first-time pairing
- Null-write method is preferred for all automated use cases

---

### 4. Read Basic Configuration

After detecting the button press, read basic remote information:

#### a) Read Remote Name

**Handle:** `0x0034`
**Operation:** Read
**Response:** UTF-8 string (e.g., `"Living Room"`)

```python
remote_name_bytes = await client.read_gatt_char(0x0034)
remote_name = remote_name_bytes.decode('utf-8')
# Example: "Living Room"
```

---

#### b) Read Group Count

**Handle:** `0x0030`
**Operation:** Read
**Response:** 1 byte (0x00 - 0x06)

```python
group_count_bytes = await client.read_gatt_char(0x0030)
group_count = group_count_bytes[0]
# Example: 0x06 = 6 groups configured
```

**Note:** The value indicates how many groups have shades configured (not necessarily all 6).

---

#### c) Read Hardware/Firmware Info (Optional)

**Handle:** `0x002d`
**Operation:** Read
**Response:** 4 bytes

```python
hw_info = await client.read_gatt_char(0x002d)
# Example: bytes([0xd2, 0x00, 0x00, 0x00])
```

**Purpose:** Unclear - may be firmware version, hardware revision, or device ID.

---

#### d) Read Scene/Config Info (Optional)

**Handle:** `0x0036`
**Operation:** Read
**Response:** 3 bytes

```python
scene_info = await client.read_gatt_char(0x0036)
# Example: bytes([0x07, 0x00, 0x00])
```

**Purpose:** May indicate scene count or configuration version.

---

### 5. Read Group Configurations

To read each configured group's name and details:

1. **Write a group query command** to handle `0x0038`
2. **Read the response** from handle `0x003a`

#### Group Query Command Format

Write to handle `0x0038`:

```
f0 f4 XX
```

Where:
- `f0` = Command prefix
- `f4` = Group query command
- `XX` = Group mask (01, 02, 04, 08, 10, 20)

#### Group Masks

| Group | Mask (Hex) | Binary     |
|-------|------------|------------|
| 1     | 0x01       | 00000001   |
| 2     | 0x02       | 00000010   |
| 3     | 0x04       | 00000100   |
| 4     | 0x08       | 00001000   |
| 5     | 0x10       | 00010000   |
| 6     | 0x20       | 00100000   |

#### Group Response Format

Read from handle `0x003a` after writing query:

```
f0 01 XX 00 LL [NAME_BYTES]
```

Where:
- `f0` = Response prefix
- `01` = Response type (group info)
- `XX` = Group mask (echoed from query)
- `00` = Flags (purpose unclear, typically 0x00)
- `LL` = Name length in bytes
- `[NAME_BYTES]` = UTF-8 encoded group/shade name

#### Example: Reading Group 1

```python
# Query group 1
query = bytes([0xf0, 0xf4, 0x01])
await client.write_gatt_char(0x0038, query, response=True)

# Read response
response = await client.read_gatt_char(0x003a)
# Example response: f0:01:01:00:0c:46:72:6f:6e:74:20:57:69:6e:64:6f:77
# Decodes to: "Front Window"

if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
    group_mask = response[2]
    name_length = response[4]
    name_bytes = response[5:5+name_length]
    group_name = name_bytes.decode('utf-8')
    print(f"Group {group_mask:02x}: {group_name}")
```

#### Iterating All Groups

```python
groups = {}
for group_mask in [0x01, 0x02, 0x04, 0x08, 0x10, 0x20]:
    # Write query
    query = bytes([0xf0, 0xf4, group_mask])
    await client.write_gatt_char(0x0038, query, response=True)

    # Read response
    response = await client.read_gatt_char(0x003a)

    if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
        name_length = response[4]
        if name_length > 0:
            name = response[5:5+name_length].decode('utf-8').strip()
            groups[group_mask] = name

# Result: {0x01: "Front Window", 0x02: "Side Window", ...}
```

**Note:** Groups without configured shades may return empty names or error responses. Check `name_length` before decoding.

---

### 6. Read Scene Configurations (Optional)

Scenes are preset positions for multiple shades. The protocol supports reading scene names and configurations.

#### Scene Query Command Format

Write to handle `0x0038`:

```
f0 f6 XX
```

Where:
- `f0` = Command prefix
- `f6` = Scene query command
- `XX` = Scene index (00, 01, 02, ...)

#### Scene Response Format

Read from handle `0x003a`:

```
f0 01 XX 00 LL [NAME_BYTES]
```

Same format as group responses, but `XX` is the scene index instead of a bitmask.

#### Example: Reading Scene 0

```python
# Query scene 0
query = bytes([0xf0, 0xf6, 0x00])
await client.write_gatt_char(0x0038, query, response=True)

# Read response
response = await client.read_gatt_char(0x003a)
# Example: f0:01:00:00:07:4d:6f:72:6e:69:6e:67
# Decodes to: "Morning"

if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
    scene_index = response[2]
    name_length = response[4]
    scene_name = response[5:5+name_length].decode('utf-8')
    print(f"Scene {scene_index}: {scene_name}")
```

#### Common Scene Indices

Based on captured data, scenes are indexed 0-2, but this may vary:

| Index | Example Name    |
|-------|-----------------|
| 0     | Morning         |
| 1     | Evening         |
| 2     | Morning - half  |

---

### 7. Read Scene Configuration Data (Advanced)

For advanced integrations, you can read detailed scene configuration:

#### Command

Write to handle `0x0038`:

```
f0 f2 14
```

#### Response

Read from handle `0x003a`:
```
f0 02 14 [CONFIGURATION_DATA]
```

Example response:
```
f0:02:14:80:01:0f:06:1e:7f:05:0f:11:2d:7f:05:10:07:0f:7f:00:00:...
```

**Format:** The configuration data encodes positions and settings for each scene. Detailed parsing is complex and may require further reverse engineering for your specific use case.

---

### 8. Read Device ID (Optional)

There's another command that returns what appears to be a device ID or timestamp:

#### Command

Write to handle `0x0038`:

```
f0 fa 00
```

#### Response

Read from handle `0x003a`:

```
f0 04 00 00 [5_BYTES]
```

Example:
```
f0:04:00:00:ed:ca:60:e5:35
```

**Purpose:** Unclear - may be a unique device identifier, manufacturing timestamp, or session token.

---

## Complete Pairing Example (Python + Bleak)

```python
from bleak import BleakClient, BleakScanner
import asyncio

async def pair_and_read_config(remote_address):
    """
    Pair with a Levolor remote and read its configuration.

    Args:
        remote_address: BLE address or UUID of the remote
    """
    # UUIDs
    UNLOCK_UUID = "ab529101-5310-483a-b4d3-7f1eaa8134a0"
    REMOTE_NAME_UUID = "ab529305-5310-483a-b4d3-7f1eaa8134a0"
    GROUP_COUNT_UUID = "ab529303-5310-483a-b4d3-7f1eaa8134a0"
    CMD_REQUEST_UUID = "ab529311-5310-483a-b4d3-7f1eaa8134a0"
    CMD_RESPONSE_UUID = "ab529312-5310-483a-b4d3-7f1eaa8134a0"

    async with BleakClient(remote_address) as client:
        print(f"Connected to {remote_address}")

        # 1. Get unlock code using null-write method (no button press!)
        print("Getting unlock code...")
        await client.write_gatt_char(UNLOCK_UUID, bytearray(), response=True)
        unlock_code = await client.read_gatt_char(UNLOCK_UUID)
        print(f"Unlock code: {unlock_code.hex()}")

        # 2. Read remote name
        remote_name_bytes = await client.read_gatt_char(0x0034)
        remote_name = remote_name_bytes.decode('utf-8')
        print(f"Remote name: {remote_name}")

        # 3. Read group count
        group_count_bytes = await client.read_gatt_char(0x0030)
        group_count = group_count_bytes[0]
        print(f"Configured groups: {group_count}")

        # 4. Read all groups
        groups = {}
        for group_mask in [0x01, 0x02, 0x04, 0x08, 0x10, 0x20]:
            # Write query
            query = bytes([0xf0, 0xf4, group_mask])
            await client.write_gatt_char(0x0038, query, response=True)

            # Small delay to ensure response is ready
            await asyncio.sleep(0.1)

            # Read response
            response = await client.read_gatt_char(0x003a)

            if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
                name_length = response[4]
                if name_length > 0:
                    name = response[5:5+name_length].decode('utf-8').strip()
                    if name:  # Only add non-empty names
                        groups[group_mask] = name
                        print(f"  Group 0x{group_mask:02x}: {name}")

        # 5. Read scenes
        scenes = {}
        for scene_idx in range(3):  # Typically 0-2
            # Write query
            query = bytes([0xf0, 0xf6, scene_idx])
            await client.write_gatt_char(0x0038, query, response=True)

            await asyncio.sleep(0.1)

            # Read response
            response = await client.read_gatt_char(0x003a)

            if len(response) >= 5 and response[0] == 0xf0 and response[1] == 0x01:
                name_length = response[4]
                if name_length > 0:
                    name = response[5:5+name_length].decode('utf-8').strip()
                    if name:
                        scenes[scene_idx] = name
                        print(f"  Scene {scene_idx}: {name}")

        return {
            "remote_name": remote_name,
            "group_count": group_count,
            "groups": groups,
            "scenes": scenes
        }

# Usage
async def main():
    # First, scan for remotes
    print("Scanning for Levolor remotes...")
    devices = await BleakScanner.discover(timeout=10.0)

    levolor_remotes = [d for d in devices if d.name and "LEVOLOR" in d.name.upper()]

    if not levolor_remotes:
        print("No Levolor remotes found")
        return

    print(f"Found {len(levolor_remotes)} remote(s):")
    for i, remote in enumerate(levolor_remotes):
        print(f"  {i+1}. {remote.name} [{remote.address}]")

    # Connect to first remote
    config = await pair_and_read_config(levolor_remotes[0].address)
    print("\nConfiguration:")
    print(config)

asyncio.run(main())
```

---

## Error Handling

### Common Issues

1. **Button press timeout:** User doesn't press button in time
   - Solution: Implement a timeout and re-prompt the user

2. **Empty group responses:** Not all 6 groups may be configured
   - Solution: Check `name_length` and skip groups with empty names

3. **Connection drops during read:** BLE connection lost
   - Solution: Implement retry logic and reconnection

4. **Incorrect handle addresses:** Firmware updates may change handles
   - Solution: Discover characteristics by UUID instead of hardcoded handles

---

## Using UUIDs Instead of Handles

For more robust code, discover characteristics by UUID:

```python
# Find characteristic by UUID
def find_char_by_uuid(services, target_uuid):
    for service in services:
        for char in service.characteristics:
            if char.uuid.lower() == target_uuid.lower():
                return char
    return None

# Example: Find remote name characteristic
remote_name_uuid = "ab529305-5310-483a-b4d3-7f1eaa8134a0"
char = find_char_by_uuid(client.services, remote_name_uuid)
if char:
    remote_name = await client.read_gatt_char(char, response=True)
```

---

## Protocol Notes

- **No encryption:** All data is transmitted in cleartext
- **No authentication:** Any device can connect and read configuration
- **Session handling:** Button press may create a temporary pairing session
- **Timing:** Small delays (100ms) between write and read operations improve reliability
- **String encoding:** All names are UTF-8 encoded
- **Response validation:** Always check response prefix (0xf0) and type before parsing

---

## Home Assistant Integration Tips

1. **Discovery:** Use BLE advertisement scanning to discover remotes
2. **Pairing flow:** Guide user through button press with UI notifications
3. **Entity creation:** Create cover entities for each configured group
4. **Scene support:** Create scene entities for preset positions
5. **Polling:** Re-read configuration periodically to detect changes
6. **Caching:** Store configuration locally to avoid repeated BLE reads
7. **Control:** Use the control protocol (see `levolor_control_spec.md`) for shade movement

---

## Related Documents

- `levolor_control_spec.md` - Control protocol for moving shades
- `levolor_pairing_packets.json` - Raw packet capture of pairing process
- `levolor_pairing_btsnoop_hci.pcap` - HCI snoop log of pairing