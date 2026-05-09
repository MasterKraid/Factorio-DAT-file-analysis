import sys
import os
import time
import json
import hashlib
from pathlib import Path

# Add parent directory to path so we can import the core decoder/encoder module
sys.path.append(str(Path(__file__).resolve().parent.parent))

from factorio_mod_settings_decoder_encoder import (
    BinaryReader,
    BinaryWriter,
    decode_node,
    encode_node,
    validate_settings,
)

# ANSI terminal colors
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
WHITE_BG_BLACK_TEXT = "\033[107m\033[30m"
CYAN_BG_BLACK_TEXT = "\033[46m\033[30m"

def clear_terminal():
    os.system('cls' if os.name == 'nt' else 'clear')

def print_test_banner():
    print(f"{CYAN_BG_BLACK_TEXT}{BOLD}        FACTORIO BINARY ENCODE/DECODE INTEGRITY SANDBOX        {RESET}")
    print(f"{CYAN}📂 Sandboxed Folder: test/  |  Input: test/mod-settings.dat  |  Output: test/test.dat{RESET}")
    print("─" * 80)

def draw_loading_bar(label: str, percent: float, width: int = 40, extra_info: str = ""):
    filled = int(width * percent / 100)
    bar = "█" * filled + "░" * (width - filled)
    sys.stdout.write(f"\r{BOLD}{label:<22}{RESET} [{bar}] {percent:5.1f}%  {YELLOW}{extra_info}{RESET}")
    sys.stdout.flush()

def simulate_progress(label: str, steps: int = 20, delay: float = 0.02, extra_info_func=None):
    for i in range(steps + 1):
        percent = (i / steps) * 100
        info = extra_info_func(percent) if extra_info_func else ""
        draw_loading_bar(label, percent, extra_info=info)
        time.sleep(delay)
    print()

def decode_sandbox():
    clear_terminal()
    print_test_banner()
    print(f"{BOLD}STAGE 1: BINARY DECODING{RESET}\n")
    
    input_path = Path(__file__).parent / "mod-settings.dat"
    output_path = Path(__file__).parent / "test_decoded.json"
    
    if not input_path.exists():
        print(f"{RED}[ERROR] Input file '{input_path.name}' is missing in the test/ folder!{RESET}")
        print(f"Please copy a mod-settings.dat file into the test/ directory first.")
        input("\nPress [Enter] to return...")
        return
        
    print(f"{GREEN}[INFO]{RESET} Found user mod-settings.dat ({input_path.stat().st_size} bytes).")
    print(f"{GREEN}[INFO]{RESET} Initializing binary decompression stream...")
    time.sleep(0.4)
    
    # Run parsing and capture details for logging
    try:
        data = input_path.read_bytes()
        reader = BinaryReader(data)
        
        print(f"{GREEN}[INFO]{RESET} Reading 8-byte version header details...")
        major = reader.u16()
        minor = reader.u16()
        patch = reader.u16()
        build = reader.u16()
        version_str = f"{major}.{minor}.{patch}.{build}"
        print(f"       » Version: {version_str}")
        
        header_bool_flag = reader.u8()
        print(f"       » Header Flag: {header_bool_flag}")
        time.sleep(0.3)
        
        print(f"{GREEN}[INFO]{RESET} Loading recursive PropertyTree root node...")
        root_type = reader.u8()
        root_flag = reader.u8()
        root_count = reader.u32()
        print(f"       » Root Container Type: DICTIONARY (ID 5)")
        print(f"       » Root Sections Count: {root_count}")
        time.sleep(0.3)
        
        settings = {}
        metadata = {}
        
        for idx in range(root_count):
            section_name = reader.string()
            sec_type = reader.u8()
            sec_flag = reader.u8()
            sec_count = reader.u32()
            
            print(f"       » Parsing Section [{idx+1}/{root_count}]: '{section_name}' ({sec_count} elements)...")
            
            section_settings = {}
            section_metadata = {}
            
            for s_idx in range(sec_count):
                # Animate a fast loading bar for each section load
                if s_idx % max(1, sec_count // 5) == 0:
                    pct = (s_idx / sec_count) * 100
                    draw_loading_bar(f"  Parsing '{section_name}'", pct, width=30, extra_info=f"{s_idx}/{sec_count} keys")
                    time.sleep(0.05)
                    
                setting_name = reader.string()
                entry_type = reader.u8()
                entry_flag = reader.u8()
                entry_count = reader.u32()
                
                entry_dict = {}
                entry_meta = {}
                for _ in range(entry_count):
                    k = reader.string()
                    val, meta = decode_node(reader)
                    entry_dict[k] = val
                    entry_meta[k] = meta
                    
                section_settings[setting_name] = entry_dict["value"]
                section_metadata[setting_name] = entry_meta["value"]
                
            draw_loading_bar(f"  Parsing '{section_name}'", 100.0, width=30, extra_info="Done")
            print()
            
            settings[section_name] = section_settings
            metadata[section_name] = section_metadata
            
        payload = {
            "factorio_version": version_str,
            "header_bool_flag": header_bool_flag,
            "settings": settings,
            "metadata": metadata,
        }
        
        # Simulating clean save progress bar
        simulate_progress(
            "Saving JSON to Disk", 
            steps=15, 
            delay=0.03, 
            extra_info_func=lambda p: f"Writing test_decoded.json..."
        )
        
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f"\n{GREEN}[SUCCESS] File decoded successfully to: test/test_decoded.json{RESET}")
        
    except Exception as e:
        print(f"\n{RED}[ERROR] Decoding failed: {e}{RESET}")
        
    input("\nPress [Enter] to return...")

def edit_sandbox():
    clear_terminal()
    print_test_banner()
    print(f"{BOLD}STAGE 2: OPTIONAL SETTINGS EDITING{RESET}\n")
    
    json_path = Path(__file__).parent / "test_decoded.json"
    if not json_path.exists():
        print(f"{RED}[ERROR] No 'test_decoded.json' found! Please decode the .dat file first (Option 1).{RESET}")
        input("\nPress [Enter] to return...")
        return
        
    decoded_data = json.loads(json_path.read_text(encoding='utf-8'))
    settings = decoded_data.get("settings", {})
    
    # List active settings available
    print(f"{BOLD}Choose a section to browse/edit:{RESET}")
    sections = ["startup", "runtime-global", "runtime-per-user"]
    for i, sec in enumerate(sections):
        print(f"  [{i+1}] {sec} ({len(settings.get(sec, {}))} settings)")
    print("  [0] Go back")
    
    choice = input(f"\nSelect an option [0-3]: ").strip()
    if choice not in ('1', '2', '3'):
        return
        
    sec_name = sections[int(choice) - 1]
    sec_dict = settings.get(sec_name, {})
    
    clear_terminal()
    print_test_banner()
    print(f"{BOLD}Browse section: '{sec_name}'{RESET}\n")
    
    keys = list(sec_dict.keys())
    for idx, k in enumerate(keys[:20]):
        print(f"  [{idx+1:2d}] {BOLD}{k:<50}{RESET} = {GREEN}{sec_dict[k]}{RESET}")
    if len(keys) > 20:
        print(f"  ... and {len(keys) - 20} more keys.")
        
    edit_idx_str = input(f"\nEnter the number of the setting to edit (1-{min(len(keys), 20)}), or press [Enter] to cancel: ").strip()
    if not edit_idx_str.isdigit():
        return
        
    edit_idx = int(edit_idx_str) - 1
    if edit_idx < 0 or edit_idx >= min(len(keys), 20):
        print(f"{RED}Invalid selection.{RESET}")
        time.sleep(1)
        return
        
    key_to_edit = keys[edit_idx]
    current_val = sec_dict[key_to_edit]
    
    print(f"\nEditing: {BOLD}{key_to_edit}{RESET}")
    print(f"Current Value: {GREEN}{current_val} (Type: {type(current_val).__name__}){RESET}")
    
    new_val_str = input("Enter new value: ").strip()
    if not new_val_str:
        return
        
    # Automatic type conversion based on current type
    converted_val = None
    if isinstance(current_val, bool):
        converted_val = new_val_str.lower() in ("true", "t", "1", "yes", "y")
    elif isinstance(current_val, int):
        try:
            converted_val = int(new_val_str)
        except ValueError:
            print(f"{RED}Error: Expected an integer number.{RESET}")
            time.sleep(1.5)
            return
    elif isinstance(current_val, float):
        try:
            converted_val = float(new_val_str)
        except ValueError:
            print(f"{RED}Error: Expected a decimal number.{RESET}")
            time.sleep(1.5)
            return
    else:
        converted_val = new_val_str
        
    sec_dict[key_to_edit] = converted_val
    decoded_data["settings"][sec_name] = sec_dict
    
    # Save back
    json_path.write_text(json.dumps(decoded_data, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"\n{GREEN}[SUCCESS] Updated '{key_to_edit}' to: {converted_val}{RESET}")
    time.sleep(1.5)

def encode_sandbox():
    clear_terminal()
    print_test_banner()
    print(f"{BOLD}STAGE 3: COMPILING AND ENCODING BINARY{RESET}\n")
    
    json_path = Path(__file__).parent / "test_decoded.json"
    output_dat_path = Path(__file__).parent / "test.dat"
    
    if not json_path.exists():
        print(f"{RED}[ERROR] No 'test_decoded.json' found! Please decode first (Option 1).{RESET}")
        input("\nPress [Enter] to return...")
        return
        
    try:
        print(f"{GREEN}[INFO]{RESET} Loading test/test_decoded.json...")
        payload = json.loads(json_path.read_text(encoding='utf-8'))
        time.sleep(0.3)
        
        print(f"{GREEN}[INFO]{RESET} Initializing BinaryWriter allocation...")
        writer = BinaryWriter()
        time.sleep(0.3)
        
        version_str = payload["factorio_version"]
        parts = [int(p) for p in version_str.split(".")]
        major, minor, patch, build = parts
        
        print(f"{GREEN}[INFO]{RESET} Serializing 9-byte version header... ({version_str})")
        writer.u16(major)
        writer.u16(minor)
        writer.u16(patch)
        writer.u16(build)
        writer.u8(payload["header_bool_flag"])
        time.sleep(0.3)
        
        print(f"{GREEN}[INFO]{RESET} Constructing PropertyTree binary layout...")
        writer.u8(5) # ROOT DICTIONARY
        writer.u8(0)
        
        settings = payload["settings"]
        metadata = payload.get("metadata", {})
        writer.u32(len(settings))
        
        for s_idx, (section_name, section_dict) in enumerate(settings.items()):
            print(f"       » Compiling Section '{section_name}' ({len(section_dict)} keys)...")
            writer.string(section_name)
            
            writer.u8(5)
            writer.u8(0)
            writer.u32(len(section_dict))
            
            section_meta = metadata.get(section_name, {})
            keys = list(section_dict.keys())
            for idx, k in enumerate(keys):
                # Animate compile loading bar
                if idx % max(1, len(keys) // 5) == 0:
                    pct = (idx / len(keys)) * 100
                    draw_loading_bar(f"  Compiling '{section_name}'", pct, width=30, extra_info=f"{idx}/{len(keys)} keys")
                    time.sleep(0.04)
                    
                writer.string(k)
                writer.u8(5)
                writer.u8(0)
                writer.u32(1) # Contains key "value"
                
                writer.string("value")
                val = section_dict[k]
                meta = section_meta.get(k)
                encode_node(writer, val, meta)
                
            draw_loading_bar(f"  Compiling '{section_name}'", 100.0, width=30, extra_info="Done")
            print()
            
        simulate_progress(
            "Writing test.dat", 
            steps=15, 
            delay=0.03, 
            extra_info_func=lambda p: f"Saving {writer.tell()} compiled bytes..."
        )
        
        output_dat_path.write_bytes(writer.bytes())
        print(f"\n{GREEN}[SUCCESS] Compiled successfully: test/test.dat ({len(writer.bytes())} bytes){RESET}")
        
    except Exception as e:
        print(f"\n{RED}[ERROR] Encoding failed: {e}{RESET}")
        
    input("\nPress [Enter] to return...")

def matching_sandbox():
    clear_terminal()
    print_test_banner()
    print(f"{BOLD}STAGE 4: MANUAL CLONING VERIFICATION PANEL{RESET}\n")
    
    orig_path = Path(__file__).parent / "mod-settings.dat"
    test_path = Path(__file__).parent / "test.dat"
    
    if not orig_path.exists() or not test_path.exists():
        print(f"{RED}[ERROR] Required files to perform matching are missing!{RESET}")
        print(f"  Ensure both 'test/mod-settings.dat' and 'test/test.dat' exist.")
        input("\nPress [Enter] to return...")
        return
        
    print(f"{GREEN}[INFO]{RESET} Commencing cryptographic checksum comparison...")
    time.sleep(0.4)
    
    orig_bytes = orig_path.read_bytes()
    test_bytes = test_path.read_bytes()
    
    # MD5
    draw_loading_bar("Computing MD5", 30.0, extra_info="Hashing mod-settings.dat...")
    time.sleep(0.3)
    orig_md5 = hashlib.md5(orig_bytes).hexdigest()
    draw_loading_bar("Computing MD5", 70.0, extra_info="Hashing test.dat...")
    time.sleep(0.3)
    test_md5 = hashlib.md5(test_bytes).hexdigest()
    draw_loading_bar("Computing MD5", 100.0, extra_info="Done")
    print()
    
    # SHA256
    draw_loading_bar("Computing SHA256", 30.0, extra_info="Hashing mod-settings.dat...")
    time.sleep(0.3)
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()
    draw_loading_bar("Computing SHA256", 70.0, extra_info="Hashing test.dat...")
    time.sleep(0.3)
    test_sha = hashlib.sha256(test_bytes).hexdigest()
    draw_loading_bar("Computing SHA256", 100.0, extra_info="Done")
    print()
    
    # Byte-by-byte visual diff search
    mismatches = []
    min_len = min(len(orig_bytes), len(test_bytes))
    
    print(f"\n{GREEN}[INFO]{RESET} Comparing binary stream layout byte-by-byte...")
    for idx in range(min_len):
        if idx % max(1, min_len // 10) == 0:
            pct = (idx / min_len) * 100
            draw_loading_bar("Byte Scanning", pct, extra_info=f"Offset {idx}/{min_len}")
            time.sleep(0.04)
        if orig_bytes[idx] != test_bytes[idx]:
            mismatches.append((idx, orig_bytes[idx], test_bytes[idx]))
            if len(mismatches) > 10:
                break
                
    draw_loading_bar("Byte Scanning", 100.0, extra_info="Complete")
    print()
    
    # Layout Panel Results
    print("\n" + "═"*78)
    print(f" {BOLD}{'COMPARISON KEY':<25} │ {'mod-settings.dat (ORIGINAL)':<22} │ {'test.dat (COMPILED)':<22}{RESET}")
    print("─"*78)
    
    # File Size match check
    sz_color = GREEN if len(orig_bytes) == len(test_bytes) else RED
    print(f" File Size (Bytes)       │ {sz_color}{len(orig_bytes):<27}{RESET} │ {sz_color}{len(test_bytes):<27}{RESET}")
    
    # MD5 Hash match check
    md5_color = GREEN if orig_md5 == test_md5 else RED
    print(f" Cryptographic MD5       │ {md5_color}{orig_md5:<27}{RESET} │ {md5_color}{test_md5:<27}{RESET}")
    
    # SHA256 Hash match check
    sha_color = GREEN if orig_sha == test_sha else RED
    print(f" Cryptographic SHA256    │ {sha_color}{orig_sha[:24]}...{RESET} │ {sha_color}{test_sha[:24]}...{RESET}")
    
    # Complete match status
    byte_color = GREEN if len(mismatches) == 0 and len(orig_bytes) == len(test_bytes) else RED
    status_str = "MATCHED (100% BIT-PERFECT)" if len(mismatches) == 0 and len(orig_bytes) == len(test_bytes) else "MISMATCHED / DIFFERENT"
    print(f" Byte-by-Byte Alignment  │ {byte_color}{status_str:<56}{RESET}")
    print("═"*78)
    
    if len(mismatches) > 0:
        print(f"\n{RED}[WARNING] Found {len(mismatches)} mismatches (first 10 shown):{RESET}")
        for offset, b_orig, b_test in mismatches:
            print(f"  Offset: {hex(offset)} ({offset}) -> Original: {hex(b_orig)} ({b_orig}), Recompiled: {hex(b_test)} ({b_test})")
    elif len(orig_bytes) != len(test_bytes):
        print(f"\n{RED}[WARNING] File sizes differ. Original: {len(orig_bytes)}, Recompiled: {len(test_bytes)}{RESET}")
    else:
        print(f"\n{GREEN}🏆 EXCELLENT! Cryptographic roundtrip is complete and flawless. Perfect match.{RESET}")
        
    input("\nPress [Enter] to return...")

def main():
    while True:
        clear_terminal()
        print_test_banner()
        
        # Check active sandboxed files
        input_file = Path(__file__).parent / "mod-settings.dat"
        decoded_file = Path(__file__).parent / "test_decoded.json"
        compiled_file = Path(__file__).parent / "test.dat"
        
        print(f"{BOLD}SANDBOX FILE STATES:{RESET}")
        print(f"  1. Input 'mod-settings.dat' : {'[FOUND]' if input_file.exists() else '[MISSING]'}")
        print(f"  2. Decoded JSON config      : {'[FOUND]' if decoded_file.exists() else '[NOT DECODED YET]'}")
        print(f"  3. Compiled 'test.dat'      : {'[FOUND]' if compiled_file.exists() else '[NOT COMPILED YET]'}\n")
        
        print(f"{BOLD}ACTIONS:{RESET}")
        print(f"  {CYAN}[1]{RESET} Decode 'mod-settings.dat' -> 'test_decoded.json'")
        print(f"  {CYAN}[2]{RESET} Optional Parameter Editing (Interactive Sandbox)")
        print(f"  {CYAN}[3]{RESET} Encode and Compile 'test_decoded.json' -> 'test.dat'")
        print(f"  {CYAN}[4]{RESET} Match Verification (Manually verify checksums and bytes)")
        print(f"  {RED}[0]{RESET} Exit Sandbox Menu")
        
        choice = input(f"\n{BOLD}Select option: {RESET}").strip()
        
        if choice == '1':
            decode_sandbox()
        elif choice == '2':
            edit_sandbox()
        elif choice == '3':
            encode_sandbox()
        elif choice == '4':
            matching_sandbox()
        elif choice == '0':
            print(f"\n{GREEN}Exited sandbox utility.{RESET}\n")
            break
        else:
            print(f"{RED}Invalid choice.{RESET}")
            time.sleep(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{GREEN}Exited sandbox successfully.{RESET}\n")
