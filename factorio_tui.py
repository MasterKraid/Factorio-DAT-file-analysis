import json
import os
import sys
import hashlib
from pathlib import Path
from factorio_mod_settings_decoder_encoder import (
    decode_mod_settings,
    encode_mod_settings,
    validate_settings,
)

# ANSI terminal styling codes
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
WHITE_BG_BLACK_TEXT = "\033[107m\033[30m"

def clear_terminal():
    os.system('cls' if os.name == 'nt' else 'clear')

def get_flat_schema() -> dict:
    schema_path = Path("mods_settings_schema.json")
    if not schema_path.exists():
        return {}
    raw_schema = json.loads(schema_path.read_text(encoding='utf-8'))
    flat_schema = {}
    for mod_name, prototypes in raw_schema.items():
        for proto in prototypes:
            setting_name = proto.get("name")
            if setting_name:
                flat_schema[setting_name] = proto
    return flat_schema

def print_banner():
    print(f"{CYAN}{BOLD}")
    print("┌──────────────────────────────────────────────────────────────┐")
    print("│         FACTORIO MOD SETTINGS INTERACTIVE TUI UTILITY        │")
    print("└──────────────────────────────────────────────────────────────┘")
    print(f"{RESET}")

def view_settings(decoded_data: dict, flat_schema: dict):
    settings = decoded_data.get("settings", {})
    clear_terminal()
    print_banner()
    print(f"{BOLD}CURRENT CONFIGURATION SECTIONS:{RESET}\n")
    
    for section_name in ["startup", "runtime-global", "runtime-per-user"]:
        section_dict = settings.get(section_name, {})
        print(f"{CYAN}{BOLD}▸ Section: '{section_name}' ({len(section_dict)} settings){RESET}")
        print("─" * 60)
        
        # Show first 8 settings as a preview
        keys = list(section_dict.keys())
        for k in keys[:8]:
            val = section_dict[k]
            proto = flat_schema.get(k)
            extra_info = ""
            if proto:
                if proto.get("allowed_values"):
                    extra_info = f" {YELLOW}[Choices: {proto.get('allowed_values')}]{RESET}"
                elif proto.get("minimum_value") is not None:
                    extra_info = f" {YELLOW}[Range: {proto.get('minimum_value')} to {proto.get('maximum_value')}]{RESET}"
            
            print(f"  {BOLD}{k}{RESET} = {GREEN}{val}{RESET}{extra_info}")
            
        if len(keys) > 8:
            print(f"  {YELLOW}... and {len(keys) - 8} more settings in this section.{RESET}")
        print()
        
    input(f"\n{BOLD}Press [Enter] to return to Main Menu...{RESET}")

def edit_setting(decoded_data: dict, flat_schema: dict):
    settings = decoded_data.get("settings", {})
    clear_terminal()
    print_banner()
    print(f"{BOLD}EDIT CONFIGURATION SETTING:{RESET}\n")
    
    setting_name = input("Enter setting name to edit (e.g. 'aai-loaders-mode' or 'oarc-mod-linked-chest-size'): ").strip()
    
    # Find which section it resides in
    section_found = None
    for sec in ["startup", "runtime-global", "runtime-per-user"]:
        if setting_name in settings.get(sec, {}):
            section_found = sec
            break
            
    if not section_found:
        print(f"\n{RED}[ERROR] Setting '{setting_name}' was not found in active settings.{RESET}")
        input(f"\nPress [Enter] to return...")
        return
        
    current_val = settings[section_found][setting_name]
    proto = flat_schema.get(setting_name)
    
    print(f"\nFound setting in section {BOLD}'{section_found}'{RESET}:")
    print(f"  Current value: {GREEN}{current_val}{RESET}")
    
    if proto:
        print(f"  Setting Type:  {CYAN}{proto.get('type')}{RESET}")
        if proto.get("allowed_values"):
            print(f"  Allowed options: {YELLOW}{proto.get('allowed_values')}{RESET}")
        if proto.get("minimum_value") is not None:
            print(f"  Bounds limits:   {YELLOW}{proto.get('minimum_value')} to {proto.get('maximum_value')}{RESET}")
    else:
        print(f"  {YELLOW}[Warning] No schema constraints found for this setting. Type inference will be used.{RESET}")
        
    new_val_str = input(f"\nEnter new value for '{setting_name}': ").strip()
    if not new_val_str:
        print(f"\n{YELLOW}Edit cancelled.{RESET}")
        input(f"\nPress [Enter] to return...")
        return
        
    # Validate and convert type
    # If schema exists, convert to exact schema type
    converted_val = None
    if proto:
        p_type = proto.get("type")
        if p_type == "bool-setting":
            if new_val_str.lower() in ("true", "t", "1", "yes", "y"):
                converted_val = True
            elif new_val_str.lower() in ("false", "f", "0", "no", "n"):
                converted_val = False
            else:
                print(f"\n{RED}[ERROR] Expected boolean value, but got '{new_val_str}'.{RESET}")
                input(f"\nPress [Enter] to try again...")
                return
        elif p_type == "string-setting":
            converted_val = new_val_str
            allowed = proto.get("allowed_values")
            if allowed and converted_val not in allowed:
                print(f"\n{RED}[ERROR] Value '{converted_val}' is invalid. Allowed: {allowed}{RESET}")
                input(f"\nPress [Enter] to try again...")
                return
        elif p_type in ("int-setting", "double-setting"):
            try:
                converted_val = float(new_val_str) if '.' in new_val_str or p_type == "double-setting" else int(new_val_str)
            except ValueError:
                print(f"\n{RED}[ERROR] Value '{new_val_str}' is not a valid number.{RESET}")
                input(f"\nPress [Enter] to try again...")
                return
            min_val = proto.get("minimum_value")
            max_val = proto.get("maximum_value")
            if min_val is not None and converted_val < min_val:
                print(f"\n{RED}[ERROR] Value {converted_val} is below minimum allowed: {min_val}{RESET}")
                input(f"\nPress [Enter] to try again...")
                return
            if max_val is not None and converted_val > max_val:
                print(f"\n{RED}[ERROR] Value {converted_val} is above maximum allowed: {max_val}{RESET}")
                input(f"\nPress [Enter] to try again...")
                return
    else:
        # Fallback to smart type inference if schema is missing
        if new_val_str.lower() in ("true", "false"):
            converted_val = (new_val_str.lower() == "true")
        else:
            try:
                if '.' in new_val_str:
                    converted_val = float(new_val_str)
                else:
                    converted_val = int(new_val_str)
            except ValueError:
                converted_val = new_val_str
                
    # Update settings
    settings[section_found][setting_name] = converted_val
    print(f"\n{GREEN}[SUCCESS] Setting '{setting_name}' successfully updated to: {converted_val}{RESET}")
    input(f"\nPress [Enter] to save JSON and return to menu...")

def run_cryptographic_verification():
    orig_path = Path("mod-settings.dat")
    json_path = Path("decoded_settings.json")
    recon_path = Path("mod-settings.dat.reconstructed")
    
    clear_terminal()
    print_banner()
    print(f"{BOLD}RUNNING INTEGRITY CHECK ROUNDTRIP...{RESET}\n")
    
    if not orig_path.exists():
        print(f"{RED}[ERROR] Original 'mod-settings.dat' is missing!{RESET}")
        input("\nPress [Enter] to return...")
        return
        
    try:
        # Re-encode to test file
        encode_mod_settings(json_path, recon_path)
        
        orig_bytes = orig_path.read_bytes()
        recon_bytes = recon_path.read_bytes()
        
        orig_md5 = hashlib.md5(orig_bytes).hexdigest()
        recon_md5 = hashlib.md5(recon_bytes).hexdigest()
        
        orig_sha256 = hashlib.sha256(orig_bytes).hexdigest()
        recon_sha256 = hashlib.sha256(recon_bytes).hexdigest()
        
        print("\n" + "═"*50)
        print(f"  Original Binary Size:    {len(orig_bytes)} bytes")
        print(f"  Recompiled Binary Size:  {len(recon_bytes)} bytes")
        print(f"  Original MD5:            {orig_md5}")
        print(f"  Recompiled MD5:          {recon_md5}")
        print(f"  Original SHA256:         {orig_sha256[:32]}...")
        print(f"  Recompiled SHA256:       {recon_sha256[:32]}...")
        print("═"*50 + "\n")
        
        if orig_bytes == recon_bytes:
            print(f"{GREEN}{BOLD}[VERIFICATION PASSED] Files are 100% BIT-PERFECT MATCHES!{RESET}")
        else:
            print(f"{RED}{BOLD}[VERIFICATION FAILED] Files differ!{RESET}")
            
        # Clean up temp reconstructed file
        if recon_path.exists():
            recon_path.unlink()
            
    except Exception as e:
        print(f"{RED}[ERROR] Verification process crashed: {e}{RESET}")
        
    input(f"\nPress [Enter] to return to Main Menu...")

def main_loop():
    json_path = Path("decoded_settings.json")
    schema_path = Path("mods_settings_schema.json")
    
    if not json_path.exists():
        print(f"{YELLOW}No 'decoded_settings.json' found. Running decode of 'mod-settings.dat' first...{RESET}")
        try:
            decode_mod_settings("mod-settings.dat", "decoded_settings.json")
        except Exception as e:
            print(f"{RED}[ERROR] Failed to load 'mod-settings.dat': {e}{RESET}")
            sys.exit(1)
            
    while True:
        clear_terminal()
        print_banner()
        
        # Load fresh JSON content every loop
        decoded_data = json.loads(json_path.read_text(encoding='utf-8'))
        flat_schema = get_flat_schema()
        
        print(f"{BOLD}FACTORIO SETTINGS CURRENT STATE:{RESET}")
        print(f"  Version:   {GREEN}{decoded_data.get('factorio_version')}{RESET}")
        print(f"  Header Flag: {GREEN}{decoded_data.get('header_bool_flag')}{RESET}")
        print(f"  Schema:    {GREEN if flat_schema else RED}{'LOADED (' + str(len(flat_schema)) + ' active prototypes)' if flat_schema else 'NOT GENERATED (No mods validation rules loaded)'}{RESET}\n")
        
        print(f"{BOLD}AVAILABLE ACTIONS:{RESET}")
        print(f"  {CYAN}[1]{RESET} View Active Mod Settings (Section Preview)")
        print(f"  {CYAN}[2]{RESET} Edit a Mod Setting Interactively (Live Schema Check)")
        print(f"  {CYAN}[3]{RESET} Run JSON Configuration Schema Validation")
        print(f"  {CYAN}[4]{RESET} Encode JSON and Compile back to 'mod-settings.dat'")
        print(f"  {CYAN}[5]{RESET} Verify Roundtrip Cryptographic Match (MD5 Check)")
        print(f"  {RED}[0]{RESET} Exit Utility")
        
        choice = input(f"\n{BOLD}Select an option [0-5]: {RESET}").strip()
        
        if choice == '1':
            view_settings(decoded_data, flat_schema)
        elif choice == '2':
            edit_setting(decoded_data, flat_schema)
            # Write updated dict to json file
            json_path.write_text(json.dumps(decoded_data, indent=2, ensure_ascii=False), encoding='utf-8')
        elif choice == '3':
            clear_terminal()
            print_banner()
            print(f"{BOLD}RUNNING METADATA VALIDATION ENGINE:{RESET}\n")
            if not schema_path.exists():
                print(f"{RED}[ERROR] 'mods_settings_schema.json' is missing! Please generate a schema first.{RESET}")
            else:
                try:
                    validate_settings("decoded_settings.json", "mods_settings_schema.json")
                except Exception as e:
                    print(f"{RED}[ERROR] Validation failed: {e}{RESET}")
            input(f"\nPress [Enter] to return...")
        elif choice == '4':
            clear_terminal()
            print_banner()
            print(f"{BOLD}COMPILING JSON BACK TO BINARY FORMAT:{RESET}\n")
            try:
                encode_mod_settings("decoded_settings.json", "mod-settings.dat")
                print(f"\n{GREEN}[SUCCESS] Settings compiled successfully! 'mod-settings.dat' updated.{RESET}")
            except Exception as e:
                print(f"{RED}[ERROR] Binary Compilation Failed: {e}{RESET}")
            input(f"\nPress [Enter] to return to menu...")
        elif choice == '5':
            run_cryptographic_verification()
        elif choice == '0':
            clear_terminal()
            print(f"\n{GREEN}Goodbye! Happy Modding!{RESET}\n")
            break
        else:
            print(f"\n{RED}Invalid selection. Press [Enter] to try again...{RESET}")
            input()

if __name__ == "__main__":
    try:
        main_loop()
    except KeyboardInterrupt:
        print(f"\n\n{GREEN}Exited menu successfully.{RESET}\n")
