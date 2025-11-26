# Levolor Bluetooth Remote Control Interface
Reverse-engineered Bluetooth Low Energy (BLE) control protocol for Levolor blinds remotes.  
This document describes the BLE characteristics, command formats, and how to issue control commands programmatically.

`---

## Overview

The Levolor remote exposes a minimal BLE GATT interface consisting of:

1. A **write-only unlock characteristic**
2. A **write-only control command characteristic**

All control commands require sending an **unlock code** immediately prior to sending the movement command.  
No pairing or encryption is required.

---

## BLE Connection

- The remote advertises using a **random BLE address**
- BLE roles:  
  - **Remote:** Peripheral  
  - **Controller:** Central (phone/app/computer)
- No bonding or security required
- All commands use **ATT Write Request** packets

---

## Characteristics Summary

| Purpose         | Handle  | Properties        | Notes |
|-----------------|---------|-------------------|-------|
| Unlock session  | `0x0021` | Write             | Must be sent before every control command
| Control command | `0x0025` | Write / WriteWithoutResponse | Sends blind movement commands

UUIDs are device-specific and not required for handle-based access.

---

## 1. Unlock Characteristic

**Handle:** `0x0021`  
**Properties:** Write  
**Description:**  
Activates a short-lived control session. Required before sending any movement command.

### Unlock Write Format

**Handle:** `0x0021`
**Value:** `<unlock_code_hex>`

The unlock code is a device-specific byte sequence (typically 8–16 bytes), discovered via Android HCI snoop log or BLE sniffer.

Example:
```
8A7F2391D445...
```

---

## 2. Control Command Characteristic
**Handle:** `0x0025`  
**Properties:** Write / WriteWithoutResponse  
**Description:**  
Issues a movement command to one or more blind groups.

### Control Frame Structure

Where:


Where:

| Byte | Description |
|------|-------------|
| `f1` | Command prefix |
| `XX` | Movement command |
| `YY` | Blind group bitmask |

---

## Movement Codes (`XX`)

| Action           | Code |
|------------------|------|
| Up               | `01` |
| Down             | `02` |
| Close shade      | `03` |
| Open shade       | `04` |
| Favorite position| `05` |
| Stop             | `06` |

---

## Group Mask (`YY`)

`YY` selects which blind groups will move.  
Lower 6 bits correspond to groups 1–6.

| Group | Binary     | Hex |
|-------|------------|-----|
| 1     | 00000001   | `01` |
| 2     | 00000010   | `02` |
| 3     | 00000100   | `04` |
| 4     | 00001000   | `08` |
| 5     | 00010000   | `10` |
| 6     | 00100000   | `20` |
| All   | 00111111   | `3f` |

To control multiple groups, OR the bits together.

Example (groups 1 + 3 + 6):

```00100101 → 0x25```

---

## Command Examples

### Move all blinds down

```
Handle: 0x0025
Value: f1 02 3f
```

### Move group 1 up

```
f1 01 01
```


### Favorite position for groups 1, 3, 6

```
f1 05 25
```

---

## Required Command Sequence

Always send:

1. **Unlock**
```
Write to 0x0021: <unlock_code>
```


2. **Control command**
```
Write to 0x0025: f1 XX YY
```

If too much time passes between the unlock write and control write, the command may be ignored and the unlock must be resent.

---

## Example (Python + Bleak)

```python
from bleak import BleakClient

UNLOCK_HANDLE = 0x0021
COMMAND_HANDLE = 0x0025

unlock_bytes = bytes.fromhex("8a7f2391d445a1b7")
command_bytes = bytes([0xF1, 0x02, 0x3F])  # down, all groups

async def control(device_address):
 async with BleakClient(device_address) as client:
     await client.write_gatt_char(UNLOCK_HANDLE, unlock_bytes, response=True)
     await client.write_gatt_char(COMMAND_HANDLE, command_bytes, response=True)
```

## Notes ##

* No encryption or bonding is used 
* Commands must be sent promptly after unlock 
* Only two BLE attributes are required (0x0021 and 0x0025)
* Protocol discovery achieved using Android HCI snoop log