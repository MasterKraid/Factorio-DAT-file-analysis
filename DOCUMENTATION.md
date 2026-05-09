# Technical Documentation: Factorio Mod Settings Binary Parser & Manager

This document serves as a comprehensive technical reference for the Factorio `mod-settings.dat` binary format, the prototype schema extraction, and the validation engine. It is designed to assist you and your backend developers in maintaining, integrating, or extending this utility in the future.

---

## 1. The `mod-settings.dat` Binary Format

Factorio saves its mod configurations in a customized serialization of its C++ `PropertyTree` class. It is a typed, recursive node tree written in little-endian binary format.

### 1.1 File Header Layout
The binary stream starts with a static 9-byte header:

| Offset | Size (Bytes) | Data Type | Description |
|---|---|---|---|
| `0x00` | 2 | `uint16` | Factorio Version Major (e.g., `2` for 2.0) |
| `0x02` | 2 | `uint16` | Factorio Version Minor (e.g., `0` for 2.0) |
| `0x04` | 2 | `uint16` | Factorio Version Patch (e.g., `76` for 2.0.76) |
| `0x06` | 2 | `uint16` | Factorio Version Build/Developer (usually `0`) |
| `0x08` | 1 | `uint8` | Header Boolean Flag (usually `0x00` / `False`) |

---

### 1.2 PropertyTree Typed Nodes
Immediately following the header is the root node of the PropertyTree. Every node is serialized with a consistent 2-byte type-and-flag signature followed by its typed payload:

| Signature Byte | Size (Bytes) | Type Name | Payload Format |
|---|---|---|---|
| `0` | 2 | `none` | No payload (null value). |
| `1` | 2 | `bool` | `uint8` (boolean: `1` for true, `0` for false). |
| `2` | 2 | `number` | `float64` (double-precision float). |
| `3` | 2 | `string` | Space-optimized Factorio String (see section 1.3). |
| `4` | 2 | `list` | `uint32` (count) followed by `count` PropertyTree nodes. |
| `5` | 2 | `dictionary` | `uint32` (count) followed by `count` key-value entries. |
| `6` | 2 | `signed_int` | `int64` (signed 64-bit integer). |
| `7` | 2 | `unsigned_int`| `uint64` (unsigned 64-bit integer). |

> [!NOTE]
> The second byte in each typed node signature is an `any_flag` properties byte. In `mod-settings.dat`, this byte is always `0x00` on write.

---

### 1.3 Space-Optimized String Deserialization
Every string in Factorio begins with a **1-byte optional/nullability flag**. This layout is critical to preventing loop alignment desyncs:

1.  **Read Nullability (`uint8`)**:
    *   `0x01` -> The string is null/empty. No further bytes are read. The string is returned as `""`.
    *   `0x00` -> The string is non-null/valid. Proceed to length reading.
2.  **Read Space-Optimized Length**:
    *   Read `length_byte` (`uint8`).
    *   If `length_byte < 0xFF`, `length = length_byte`.
    *   If `length_byte == 0xFF`, read next `uint32` to get the `length`.
3.  **Read Content**:
    *   Read `length` bytes from the stream and decode as UTF-8.

---

### 1.4 Tree Hierarchy Layout
The logical structure of `mod-settings.dat` is represented as follows:

```mermaid
graph TD
    A[Root Node: Dictionary] --> B["'startup' (Dictionary Node)"]
    A --> C["'runtime-global' (Dictionary Node)"]
    A --> D["'runtime-per-user' (Dictionary Node)"]
    
    B --> B1["'setting-key-1' (Dictionary Node)"]
    B1 --> B2["'value' (Typed Leaf Node)"]
    
    C --> C1["'setting-key-2' (Dictionary Node)"]
    C1 --> C2["'value' (Typed Leaf Node)"]
```

Every setting key maps to a Dictionary containing a single entry with the key `"value"`. The value of `"value"` is the actual typed PropertyTree node representing the setting value.

---

## 2. Dynamic Parallel Metadata Layout (The JSON Design)

To make editing completely clean and intuitive, the decoder flattens the nested structures into two clean top-level JSON fields:

1.  **`settings`**:
    A completely flat structure showing plain JSON configurations.
    ```json
    "settings": {
      "startup": {
        "aircraft-sound-setting": true,
        "fuel-consumption-multiplier": 10.0
      }
    }
    ```
2.  **`metadata`**:
    A hidden, parallel mapping tracking the exact underlying PropertyTree types so they can be compiled back into binary bit-per-bit correctly.
    ```json
    "metadata": {
      "startup": {
        "aircraft-sound-setting": "bool",
        "fuel-consumption-multiplier": "number"
      }
    }
    ```

If you add a setting manually to the `"settings"` block that does not exist in the `"metadata"` block, the encoder uses **type inference** (mapping JSON booleans to `bool`, ints to `signed_int`, floats to `number`, strings to `string`, and objects to `dictionary`).

---

## 3. The Factorio Settings Stage Loading Lifecycle

Factorio processes setting prototypes during the first phase of its loading cycle. To build a robust validation schema, our script simulates the loading behavior of the game engine itself.

Factorio executes settings in three consecutive files across all loaded mods to ensure dependencies and overrides are handled:

1.  **`settings.lua`**: Executed first across all mods. Mods define their initial setting prototypes.
2.  **`settings-updates.lua`**: Executed second. Mods can adjust, inject, or modify settings defined in the initial phase.
3.  **`settings-final-fixes.lua`**: Executed last. This is the final stage where mods perform overrides and locking adjustments.

Our CLI command `schema` mimics this cycle recursively by scanning folders for all three files, running the Lua lexical tokenizer, and **sequentially updating** the setting structures in load order so that the generated JSON represents the exact final constraints enforced by the mods.

---

## 4. Usage Manual

### 4.1 CLI Commands Reference

*   **Decode Binary `.dat` to Clean Flat JSON:**
    ```powershell
    python factorio_mod_settings_decoder_encoder.py decode mod-settings.dat decoded_settings.json
    ```
*   **Compile JSON back to Binary `.dat`:**
    ```powershell
    python factorio_mod_settings_decoder_encoder.py encode decoded_settings.json mod-settings.dat
    ```
*   **Generate Validation Schema from Mods Directory:**
    ```powershell
    python factorio_mod_settings_decoder_encoder.py schema <mods_folder_path> mods_settings_schema.json
    ```
*   **Validate Flat Settings against Extracted Schema:**
    ```powershell
    python factorio_mod_settings_decoder_encoder.py validate decoded_settings.json mods_settings_schema.json
    ```

---

### 4.2 Using the Interactive TUI Utility

An interactive Python TUI utility has been created in [factorio_tui.py](file:///d:/Projects/Scratch/dat%20decode%20encode/factorio_tui.py). You can use this to quickly test editing, validation, and encoding in real-time.

To launch the TUI menu, simply run:
```powershell
python factorio_tui.py
```

This presents a terminal dashboard displaying the current settings state (Factorio version, schema loading status) and an option menu to perform view, interactive schema editing, full validation, and cryptographic hash verification!
