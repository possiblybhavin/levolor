#!/usr/bin/env python3
import asyncio
import json
import sys
from typing import Any, Dict, List

from bleak import BleakClient


async def dump_gatt(address: str) -> List[Dict[str, Any]]:
    """
    Connect to a BLE peripheral and dump its full GATT table.

    Compatible with bleak 2.0.0: we do NOT call client.get_services(),
    and instead rely on client.services being populated after connect.
    """

    async with BleakClient(address) as client:
        if not client.is_connected:
            raise RuntimeError(f"Failed to connect to device {address}")

        print(f"Connected to {address}")

        # In bleak 2.x, services are discovered automatically on connect
        services = client.services
        if services is None:
            raise RuntimeError(
                "BleakClient.services is None – service discovery seems to have failed."
            )

        gatt_table: List[Dict[str, Any]] = []

        for service in services:
            svc_entry: Dict[str, Any] = {
                "handle": getattr(service, "handle", None),
                "end_handle": getattr(service, "end_handle", None),
                "type": "service",
                "uuid": str(service.uuid),
            }
            gatt_table.append(svc_entry)

            for char in service.characteristics:
                char_entry: Dict[str, Any] = {
                    "handle": getattr(char, "handle", None),
                    "type": "characteristic",
                    "uuid": str(char.uuid),
                    "properties": list(char.properties),
                    "service_uuid": str(service.uuid),
                }
                gatt_table.append(char_entry)

                for desc in char.descriptors:
                    desc_entry: Dict[str, Any] = {
                        "handle": getattr(desc, "handle", None),
                        "type": "descriptor",
                        "uuid": str(desc.uuid),
                        "service_uuid": str(service.uuid),
                        "characteristic_uuid": str(char.uuid),
                    }
                    gatt_table.append(desc_entry)

        return gatt_table


def pretty_print_gatt(gatt_table: List[Dict[str, Any]]) -> None:
    print("\n=== Full GATT Table ===")
    print(f"{'Handle':<8} {'Type':<15} {'Properties':<25} {'UUID'}")
    print("-" * 80)

    for entry in gatt_table:
        handle = entry.get("handle")
        handle_str = f"0x{handle:04x}" if isinstance(handle, int) else "  -   "
        etype = entry["type"]
        uuid = entry["uuid"]

        if etype == "characteristic":
            props = ",".join(entry.get("properties", []))
        else:
            props = ""

        print(f"{handle_str:<8} {etype:<15} {props:<25} {uuid}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python dump_gatt.py <DEVICE_ID>")
        print("Example (macOS): python dump_gatt.py 0932F3A2-DF45-49D1-A90A-72C873C0EB58")
        sys.exit(1)

    address = sys.argv[1]

    gatt_table = asyncio.run(dump_gatt(address))
    pretty_print_gatt(gatt_table)

    with open("gatt_table.json", "w") as f:
        json.dump(gatt_table, f, indent=2)

    print("\nSaved GATT table to gatt_table.json")


if __name__ == "__main__":
    main()
