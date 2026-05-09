from __future__ import annotations

import json
import struct
import sys
from io import BytesIO
from pathlib import Path
from typing import Any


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


# Recursive decoder that returns (value, metadata)
def decode_node(reader: BinaryReader) -> tuple[Any, Any]:
    type_names = {
        0: "none",
        1: "bool",
        2: "number",
        3: "string",
        4: "list",
        5: "dictionary",
        6: "signed_int",
        7: "unsigned_int",
    }

    node_type = reader.u8()
    any_flag = reader.u8()  # Ignored for flat structure (assumed 0 on write)

    type_str = type_names.get(node_type, "unknown")

    if node_type == 0:  # NONE
        return None, type_str
    elif node_type == 1:  # BOOL
        return bool(reader.u8()), type_str
    elif node_type == 2:  # NUMBER
        return reader.f64(), type_str
    elif node_type == 3:  # STRING
        return reader.string(), type_str
    elif node_type == 4:  # LIST
        count = reader.u32()
        res_val = []
        res_meta = []
        for _ in range(count):
            val, meta = decode_node(reader)
            res_val.append(val)
            res_meta.append(meta)
        return res_val, {"_type": "list", "elements": res_meta}
    elif node_type == 5:  # DICTIONARY
        count = reader.u32()
        res_val = {}
        res_meta = {}
        for _ in range(count):
            key = reader.string()
            val, meta = decode_node(reader)
            res_val[key] = val
            res_meta[key] = meta
        return res_val, {"_type": "dictionary", "keys": res_meta}
    elif node_type == 6:  # SIGNED INTEGER
        return reader.i64(), type_str
    elif node_type == 7:  # UNSIGNED INTEGER
        return reader.u64(), type_str
    else:
        raise ValueError(f"Unknown PropertyTree type ID {node_type} at offset {reader.tell() - 2}")


# Recursive encoder using metadata for strict type selection
def encode_node(writer: BinaryWriter, value: Any, meta: Any):
    type_codes = {
        "none": 0,
        "bool": 1,
        "number": 2,
        "string": 3,
        "list": 4,
        "dictionary": 5,
        "signed_int": 6,
        "unsigned_int": 7,
    }

    # Determine type code
    type_str = ""
    if isinstance(meta, str):
        type_str = meta
    elif isinstance(meta, dict):
        type_str = meta.get("_type", "dictionary")

    type_int = type_codes.get(type_str)
    if type_int is None:
        # Fallback to inference if metadata is missing
        if value is None:
            type_int = 0
        elif isinstance(value, bool):
            type_int = 1
        elif isinstance(value, float):
            type_int = 2
        elif isinstance(value, str):
            type_int = 3
        elif isinstance(value, list):
            type_int = 4
        elif isinstance(value, dict):
            type_int = 5
        elif isinstance(value, int):
            type_int = 6
        else:
            raise ValueError(f"Cannot infer type for value {value}")

    writer.u8(type_int)
    writer.u8(0)  # flag is always 0 on write

    if type_int == 0:  # NONE
        pass
    elif type_int == 1:  # BOOL
        writer.u8(1 if value else 0)
    elif type_int == 2:  # NUMBER
        writer.f64(float(value))
    elif type_int == 3:  # STRING
        writer.string(str(value))
    elif type_int == 4:  # LIST
        writer.u32(len(value))
        elem_meta_list = meta.get("elements", []) if isinstance(meta, dict) else []
        for i, item in enumerate(value):
            elem_meta = elem_meta_list[i] if i < len(elem_meta_list) else None
            encode_node(writer, item, elem_meta)
    elif type_int == 5:  # DICTIONARY
        writer.u32(len(value))
        keys_meta = meta.get("keys", {}) if isinstance(meta, dict) else {}
        for k, v in value.items():
            writer.string(k)
            encode_node(writer, v, keys_meta.get(k))
    elif type_int == 6:  # SIGNED INTEGER
        writer.i64(int(value))
    elif type_int == 7:  # UNSIGNED INTEGER
        writer.u64(int(value))


def decode_mod_settings(input_path: str | Path, output_path: str | Path):
    """Decodes a binary mod-settings.dat file into pretty-printed flat JSON."""
    data = Path(input_path).read_bytes()
    reader = BinaryReader(data)

    # Decode 8-byte version
    major = reader.u16()
    minor = reader.u16()
    patch = reader.u16()
    build = reader.u16()
    version_str = f"{major}.{minor}.{patch}.{build}"

    # Decode 1-byte header boolean flag
    header_bool_flag = reader.u8()

    # The root node in mod-settings.dat is always a DICTIONARY
    root_type = reader.u8()
    root_flag = reader.u8()
    if root_type != 5:
        raise ValueError(f"Expected root DICTIONARY (type 5), got type ID {root_type}")

    root_count = reader.u32()
    settings = {}
    metadata = {}

    for _ in range(root_count):
        section_name = reader.string()

        # Each section (startup, etc.) is a DICTIONARY
        sec_type = reader.u8()
        sec_flag = reader.u8()
        if sec_type != 5:
            raise ValueError(f"Expected section DICTIONARY (type 5), got type ID {sec_type}")

        sec_count = reader.u32()
        section_settings = {}
        section_metadata = {}

        for _ in range(sec_count):
            setting_name = reader.string()

            # Each setting entry is a DICTIONARY containing a single "value" key
            entry_type = reader.u8()
            entry_flag = reader.u8()
            if entry_type != 5:
                raise ValueError(f"Expected entry DICTIONARY (type 5), got type ID {entry_type}")

            entry_count = reader.u32()
            entry_dict = {}
            entry_meta = {}
            for _ in range(entry_count):
                k = reader.string()
                val, meta = decode_node(reader)
                entry_dict[k] = val
                entry_meta[k] = meta

            # Store the contents of "value"
            section_settings[setting_name] = entry_dict["value"]
            section_metadata[setting_name] = entry_meta["value"]

        settings[section_name] = section_settings
        metadata[section_name] = section_metadata

    # Check for trailing bytes
    remaining = len(data) - reader.tell()
    if remaining > 0:
        print(f"Warning: Decoded successfully, but {remaining} unparsed bytes remain at end of file.")

    payload = {
        "factorio_version": version_str,
        "header_bool_flag": header_bool_flag,
        "settings": settings,
        "metadata": metadata,
    }

    Path(output_path).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"OK: Decoded successfully: {input_path} -> {output_path}")


def encode_mod_settings(input_path: str | Path, output_path: str | Path):
    """Encodes flat settings JSON back into a binary mod-settings.dat file."""
    payload = json.loads(Path(input_path).read_text(encoding="utf-8"))

    # Parse version
    version_str = payload["factorio_version"]
    parts = [int(p) for p in version_str.split(".")]
    if len(parts) != 4:
        raise ValueError(f"Invalid factorio_version format '{version_str}'")

    major, minor, patch, build = parts
    header_bool_flag = int(payload["header_bool_flag"])
    settings = payload["settings"]
    metadata = payload.get("metadata", {})

    writer = BinaryWriter()

    # Write Header
    writer.u16(major)
    writer.u16(minor)
    writer.u16(patch)
    writer.u16(build)
    writer.u8(header_bool_flag)

    # Write root DICTIONARY
    writer.u8(5)  # TYPE DICTIONARY
    writer.u8(0)  # flag
    writer.u32(len(settings))

    for section_name, section_dict in settings.items():
        writer.string(section_name)

        # Write section DICTIONARY
        writer.u8(5)
        writer.u8(0)
        writer.u32(len(section_dict))

        section_meta = metadata.get(section_name, {})
        for setting_name, setting_val in section_dict.items():
            writer.string(setting_name)

            # Write setting entry DICTIONARY
            writer.u8(5)
            writer.u8(0)
            writer.u32(1)  # Only contains a single key "value"

            writer.string("value")
            setting_meta = section_meta.get(setting_name)
            encode_node(writer, setting_val, setting_meta)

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
