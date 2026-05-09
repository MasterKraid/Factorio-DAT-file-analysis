from __future__ import annotations

import json
import struct
import sys
from io import BytesIO
from pathlib import Path
from typing import Any

# Factorio PropertyTree Type Mappings
TYPE_MAP_INT_TO_STR = {
    0: "none",
    1: "bool",
    2: "number",
    3: "string",
    4: "list",
    5: "dictionary",
    6: "signed_int",
    7: "unsigned_int",
}

TYPE_MAP_STR_TO_INT = {v: k for k, v in TYPE_MAP_INT_TO_STR.items()}


class BinaryReader:
    """Helper class to read structured binary data in little-endian format."""

    def __init__(self, data: bytes):
        self.buffer = BytesIO(data)

    def tell(self) -> int:
        return self.buffer.tell()

    def read(self, n: int) -> bytes:
        data = self.buffer.read(n)
        if len(data) != n:
            raise EOFError(f"Unexpected end of file at offset {self.tell()}")
        return data

    def u8(self) -> int:
        return struct.unpack("<B", self.read(1))[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.read(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.read(8))[0]

    def i64(self) -> int:
        return struct.unpack("<q", self.read(8))[0]

    def f64(self) -> float:
        return struct.unpack("<d", self.read(8))[0]

    def string(self) -> str:
        # A Factorio string is prefixed with an optional/nullability flag.
        # 0x00 indicates a non-null string, while 0x01 indicates a null/empty string.
        is_empty = self.u8()
        if is_empty == 1:
            return ""
        elif is_empty == 0:
            length_byte = self.u8()
            if length_byte == 0xFF:
                length = self.u32()
            else:
                length = length_byte
            return self.read(length).decode("utf-8", errors="replace")
        else:
            raise ValueError(f"Invalid string nullability flag {is_empty} at offset {self.tell() - 1}")


class BinaryWriter:
    """Helper class to write structured binary data in little-endian format."""

    def __init__(self):
        self.buffer = BytesIO()

    def tell(self) -> int:
        return self.buffer.tell()

    def write(self, data: bytes):
        self.buffer.write(data)

    def u8(self, value: int):
        self.buffer.write(struct.pack("<B", value))

    def u16(self, value: int):
        self.buffer.write(struct.pack("<H", value))

    def u32(self, value: int):
        self.buffer.write(struct.pack("<I", value))

    def u64(self, value: int):
        self.buffer.write(struct.pack("<Q", value))

    def i64(self, value: int):
        self.buffer.write(struct.pack("<q", value))

    def f64(self, value: float):
        self.buffer.write(struct.pack("<d", value))

    def string(self, value: str):
        # Always output non-null prefix (0x00) for valid strings (including empty strings).
        self.u8(0)
        encoded = value.encode("utf-8")
        length = len(encoded)
        if length < 0xFF:
            self.u8(length)
        else:
            self.u8(0xFF)
            self.u32(length)
        self.write(encoded)

    def bytes(self) -> bytes:
        return self.buffer.getvalue()


def read_property_tree(reader: BinaryReader) -> dict[str, Any]:
    """Reads a typed PropertyTree value and returns a clean, self-describing dictionary structure."""
    node_type_int = reader.u8()
    any_flag = reader.u8()

    node_type_str = TYPE_MAP_INT_TO_STR.get(node_type_int)
    if not node_type_str:
        raise ValueError(f"Unknown PropertyTree type byte {node_type_int} at offset {reader.tell() - 2}")

    # Parse value according to its type
    if node_type_int == 0:  # NONE
        value = None
    elif node_type_int == 1:  # BOOL
        value = bool(reader.u8())
    elif node_type_int == 2:  # NUMBER (float64)
        value = reader.f64()
    elif node_type_int == 3:  # STRING
        value = reader.string()
    elif node_type_int == 4:  # LIST
        count = reader.u32()
        value = []
        for _ in range(count):
            value.append(read_property_tree(reader))
    elif node_type_int == 5:  # DICTIONARY
        count = reader.u32()
        value = {}
        for _ in range(count):
            key = reader.string()
            value[key] = read_property_tree(reader)
    elif node_type_int == 6:  # SIGNED INTEGER
        value = reader.i64()
    elif node_type_int == 7:  # UNSIGNED INTEGER
        value = reader.u64()
    else:
        raise ValueError(f"Unhandled PropertyTree type {node_type_str}")

    return {
        "_type": node_type_str,
        "_flag": any_flag,
        "value": value,
    }


def write_property_tree(writer: BinaryWriter, node: dict[str, Any]):
    """Writes a self-describing PropertyTree dictionary structure back into its binary stream."""
    node_type_str = node["_type"]
    any_flag = node["_flag"]
    value = node["value"]

    node_type_int = TYPE_MAP_STR_TO_INT.get(node_type_str)
    if node_type_int is None:
        raise ValueError(f"Unknown PropertyTree type string '{node_type_str}'")

    writer.u8(node_type_int)
    writer.u8(any_flag)

    if node_type_int == 0:  # NONE
        pass
    elif node_type_int == 1:  # BOOL
        writer.u8(1 if value else 0)
    elif node_type_int == 2:  # NUMBER
        writer.f64(float(value))
    elif node_type_int == 3:  # STRING
        writer.string(str(value))
    elif node_type_int == 4:  # LIST
        writer.u32(len(value))
        for item in value:
            write_property_tree(writer, item)
    elif node_type_int == 5:  # DICTIONARY
        writer.u32(len(value))
        for key, item in value.items():
            writer.string(key)
            write_property_tree(writer, item)
    elif node_type_int == 6:  # SIGNED INTEGER
        writer.i64(int(value))
    elif node_type_int == 7:  # UNSIGNED INTEGER
        writer.u64(int(value))
    else:
        raise ValueError(f"Unhandled type: {node_type_str}")


def decode_mod_settings(input_path: str | Path, output_path: str | Path):
    """Decodes a binary mod-settings.dat file into pretty-printed, self-describing JSON."""
    data = Path(input_path).read_bytes()
    reader = BinaryReader(data)

    # Decode 8-byte version representation (four uint16s: major, minor, patch, developer)
    major = reader.u16()
    minor = reader.u16()
    patch = reader.u16()
    build = reader.u16()
    version_str = f"{major}.{minor}.{patch}.{build}"

    # Decode 1-byte header boolean flag
    header_bool_flag = reader.u8()

    # Decode PropertyTree payload
    root_node = read_property_tree(reader)

    # Double check that we reached the end of the file
    remaining = len(data) - reader.tell()
    if remaining > 0:
        print(f"Warning: Decoded successfully but {remaining} extra trailing bytes remain unparsed.")

    payload = {
        "factorio_version": version_str,
        "header_bool_flag": header_bool_flag,
        "settings": root_node,
    }

    Path(output_path).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"OK: Decoded successfully: {input_path} -> {output_path}")


def encode_mod_settings(input_path: str | Path, output_path: str | Path):
    """Encodes a self-describing JSON file back into a binary mod-settings.dat file."""
    payload = json.loads(Path(input_path).read_text(encoding="utf-8"))

    # Parse version
    version_str = payload["factorio_version"]
    parts = [int(p) for p in version_str.split(".")]
    if len(parts) != 4:
        raise ValueError(f"Invalid factorio_version format '{version_str}', expected format: major.minor.patch.build")

    major, minor, patch, build = parts
    header_bool_flag = int(payload["header_bool_flag"])
    root_node = payload["settings"]

    writer = BinaryWriter()

    # Write 8-byte version
    writer.u16(major)
    writer.u16(minor)
    writer.u16(patch)
    writer.u16(build)

    # Write 1-byte header flag
    writer.u8(header_bool_flag)

    # Write PropertyTree recursive data
    write_property_tree(writer, root_node)

    Path(output_path).write_bytes(writer.bytes())
    print(f"OK: Encoded successfully: {input_path} -> {output_path}")


def main():
    if len(sys.argv) < 4:
        print("Usage:")
        print("  python factorio_mod_settings_decoder_encoder.py decode <input_dat> <output_json>")
        print("  python factorio_mod_settings_decoder_encoder.py encode <input_json> <output_dat>")
        return

    command = sys.argv[1].lower()
    input_file = sys.argv[2]
    output_file = sys.argv[3]

    try:
        if command == "decode":
            decode_mod_settings(input_file, output_file)
        elif command == "encode":
            encode_mod_settings(input_file, output_file)
        else:
            print(f"Unknown command: {command}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
