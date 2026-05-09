from __future__ import annotations

import json
import re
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


class LuaTableParser:
    """A parser for declarative Lua tables found in Factorio settings.lua files."""

    def __init__(self, text: str):
        text = re.sub(r'--\[\[.*?\]\]', '', text, flags=re.DOTALL)
        text = re.sub(r'--.*?\n', '\n', text)
        self.text = text
        self.tokens = []
        self._tokenize()

    def _tokenize(self):
        token_specification = [
            ('STRING_DOUBLE', r'"(?:[^"\\]|\\.)*"'),
            ('STRING_SINGLE', r"'(?:[^'\\]|\\.)*'"),
            ('STRING_LONG',   r'\[\[.*?\]\]'),
            ('NUMBER',        r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'),
            ('BOOL',          r'\b(?:true|false)\b'),
            ('IDENT',         r'\b[a-zA-Z_][a-zA-Z0-9_-]*\b'),
            ('CHAR',          r'[{}=,;\[\]]'),
            ('SKIP',          r'[ \t\r\n]+'),
            ('MISMATCH',      r'.'),
        ]
        tok_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in token_specification)
        for mo in re.finditer(tok_regex, self.text, re.DOTALL):
            kind = mo.lastgroup
            value = mo.group(kind)
            if kind == 'SKIP' or kind == 'MISMATCH':
                continue
            self.tokens.append((kind, value))

    def parse(self) -> list:
        settings = []
        i = 0
        while i < len(self.tokens):
            if self.tokens[i][1] == '{':
                try:
                    val, next_idx = self._parse_table(i)
                    if isinstance(val, dict) and "type" in val and "name" in val:
                        settings.append(val)
                    elif isinstance(val, list):
                        for item in val:
                            if isinstance(item, dict) and "type" in item and "name" in item:
                                settings.append(item)
                    i = next_idx
                except Exception:
                    i += 1
            else:
                i += 1
        return settings

    def _parse_table(self, idx: int) -> tuple[any, int]:
        idx += 1
        table_dict = {}
        table_list = []
        is_dict = False
        while idx < len(self.tokens):
            token_type, token_val = self.tokens[idx]
            if token_val == '}':
                idx += 1
                return (table_dict if is_dict else (table_list if table_list else {})), idx
            if token_val in (',', ';'):
                idx += 1
                continue
            has_explicit_key = False
            key_name = None
            if token_type == 'IDENT' and idx + 1 < len(self.tokens) and self.tokens[idx+1][1] == '=':
                key_name = token_val
                idx += 2
                has_explicit_key = True
                is_dict = True
            elif token_val == '[' and idx + 3 < len(self.tokens) and self.tokens[idx+2][1] == ']' and self.tokens[idx+3][1] == '=':
                key_tok_type, key_tok_val = self.tokens[idx+1]
                if key_tok_type in ('STRING_DOUBLE', 'STRING_SINGLE'):
                    key_name = key_tok_val[1:-1]
                else:
                    key_name = key_tok_val
                idx += 4
                has_explicit_key = True
                is_dict = True
            val_type, val_str = self.tokens[idx]
            val = None
            next_idx = idx
            if val_str == '{':
                val, next_idx = self._parse_table(idx)
            elif val_type in ('STRING_DOUBLE', 'STRING_SINGLE'):
                val = val_str[1:-1]
                next_idx += 1
            elif val_type == 'STRING_LONG':
                val = val_str[2:-2]
                next_idx += 1
            elif val_type == 'NUMBER':
                val = float(val_str) if '.' in val_str else int(val_str)
                next_idx += 1
            elif val_type == 'BOOL':
                val = (val_str == 'true')
                next_idx += 1
            else:
                val = val_str
                next_idx += 1
            if has_explicit_key:
                table_dict[key_name] = val
            else:
                table_list.append(val)
            idx = next_idx
        return (table_dict if is_dict else table_list), idx


def generate_schema(mods_dir_path: str | Path, output_schema_path: str | Path):
    """Scans mods_dir_path recursively for settings files, parses them, and saves a schema."""
    root = Path(mods_dir_path)
    schema = {}
    
    # Factorio settings stage files in exact load order
    target_filenames = ["settings.lua", "settings-updates.lua", "settings-final-fixes.lua"]
    
    for mod_dir in root.iterdir():
        if mod_dir.is_dir() and not mod_dir.name.startswith('.'):
            mod_prototypes = []
            for fname in target_filenames:
                p = mod_dir / fname
                if p.exists():
                    try:
                        text = p.read_text(encoding='utf-8', errors='replace')
                        parser = LuaTableParser(text)
                        prototypes = parser.parse()
                        if prototypes:
                            mod_prototypes.extend(prototypes)
                    except Exception as e:
                        print(f"Warning: Failed to parse {fname} for mod '{mod_dir.name}': {e}")
            if mod_prototypes:
                # Deduplicate and update in load order
                unique_protos = []
                seen_names = set()
                for proto in mod_prototypes:
                    name = proto.get("name")
                    if name:
                        if name not in seen_names:
                            seen_names.add(name)
                            unique_protos.append(proto)
                        else:
                            # Update existing prototype fields with values from later stage files (overrides)
                            for idx, existing in enumerate(unique_protos):
                                if existing.get("name") == name:
                                    unique_protos[idx].update(proto)
                schema[mod_dir.name] = unique_protos

    Path(output_schema_path).write_text(
        json.dumps(schema, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"OK: Schema generated successfully: {mods_dir_path} -> {output_schema_path}")


def validate_settings(settings_path: str | Path, schema_path: str | Path):
    """Validates settings JSON against mod-settings-schema JSON."""
    raw_schema = json.loads(Path(schema_path).read_text(encoding='utf-8'))
    
    # Flatten schema by setting name
    flat_schema = {}
    for mod_name, prototypes in raw_schema.items():
        for proto in prototypes:
            setting_name = proto.get("name")
            if setting_name:
                flat_schema[setting_name] = proto

    decoded = json.loads(Path(settings_path).read_text(encoding='utf-8'))
    settings = decoded.get("settings", {})
    
    errors = []
    warnings = []
    
    for section_name in ["startup", "runtime-global", "runtime-per-user"]:
        section_dict = settings.get(section_name, {})
        for setting_name, val in section_dict.items():
            proto = flat_schema.get(setting_name)
            if not proto:
                warnings.append(f"Setting '{setting_name}' exists in JSON, but is not defined in the loaded mods schema.")
                continue
                
            expected_sec = proto.get("setting_type")
            if expected_sec and expected_sec != section_name:
                errors.append(f"Setting '{setting_name}' is in section '{section_name}', but mod specifies it belongs to '{expected_sec}'.")
                
            proto_type = proto.get("type")
            if proto_type == "bool-setting":
                if not isinstance(val, bool):
                    errors.append(f"Setting '{setting_name}' must be a boolean, but got {type(val).__name__} ({val}).")
            elif proto_type == "string-setting":
                if not isinstance(val, str):
                    errors.append(f"Setting '{setting_name}' must be a string, but got {type(val).__name__} ({val}).")
                allowed = proto.get("allowed_values")
                if allowed and val not in allowed:
                    errors.append(f"Setting '{setting_name}' value '{val}' is invalid. Allowed: {allowed}.")
            elif proto_type in ("int-setting", "double-setting"):
                if not isinstance(val, (int, float)):
                    errors.append(f"Setting '{setting_name}' must be a number, but got {type(val).__name__} ({val}).")
                else:
                    min_val = proto.get("minimum_value")
                    max_val = proto.get("maximum_value")
                    if min_val is not None and val < min_val:
                        errors.append(f"Setting '{setting_name}' value {val} is below minimum allowed: {min_val}.")
                    if max_val is not None and val > max_val:
                        errors.append(f"Setting '{setting_name}' value {val} is above maximum allowed: {max_val}.")
                        
    print("=== Validation Results ===")
    print(f"Errors (Invalid values): {len(errors)}")
    print(f"Warnings (Other mods settings): {len(warnings)}")
    
    if errors:
        print("\nErrors:")
        for err in errors:
            print(f"  [ERROR] {err}")
        sys.exit(1)
    else:
        print("\nOK: All settings match the schema perfectly!")


def main():
    if len(sys.argv) < 4:
        print("Usage:")
        print("  python factorio_mod_settings_decoder_encoder.py decode <input_dat> <output_json>")
        print("  python factorio_mod_settings_decoder_encoder.py encode <input_json> <output_dat>")
        print("  python factorio_mod_settings_decoder_encoder.py schema <mods_dir> <output_schema_json>")
        print("  python factorio_mod_settings_decoder_encoder.py validate <settings_json> <schema_json>")
        return

    command = sys.argv[1].lower()
    arg1 = sys.argv[2]
    arg2 = sys.argv[3]

    try:
        if command == "decode":
            decode_mod_settings(arg1, arg2)
        elif command == "encode":
            encode_mod_settings(arg1, arg2)
        elif command == "schema":
            generate_schema(arg1, arg2)
        elif command == "validate":
            validate_settings(arg1, arg2)
        else:
            print(f"Unknown command: {command}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
