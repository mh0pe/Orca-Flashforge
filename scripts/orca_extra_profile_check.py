import os
import json
import argparse
from pathlib import Path

# Add helper function for duplicate key detection.
def no_duplicates_object_pairs_hook(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"Duplicate key detected: {key}")
        seen[key] = value
    return seen

def load_profile_documents(folder):
    """Read strict, uniquely named profile documents from one config scope."""
    profiles = {}
    errors = 0
    for file_path in sorted(Path(folder).rglob("*.json")):
        try:
            with file_path.open(encoding="utf-8") as fp:
                data = json.load(fp, object_pairs_hook=no_duplicates_object_pairs_hook)
            if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"]:
                raise ValueError("missing nonempty string name")
            # ConfigBase reads metadata into string values, and PresetBundle
            # accepts only these exact flags. Do not coerce JSON booleans or
            # normalize mixed-case strings that the native loader rejects.
            if "instantiation" in data:
                flag = data["instantiation"]
                if not isinstance(flag, str) or flag not in ("true", "false"):
                    raise ValueError('instantiation must be the exact string "true" or "false"')
            name = data["name"]
            if name in profiles:
                raise ValueError(f"duplicate filament name {name!r}")
            profiles[name] = (file_path, data)
        except (ValueError, OSError) as exc:
            print(f"Invalid filament profile in {file_path}: {exc}")
            errors += 1
    return profiles, errors


def check_filament_compatible_printers(vendor_folder):
    """
    Checks JSON files in the vendor folder for missing or empty 'compatible_printers'
    when 'instantiation' is flagged as true.

    Parameters:
        vendor_folder (str or Path): The directory to search for JSON profile files.

    Returns:
        int: The number of profiles with missing or empty 'compatible_printers'.
    """
    error = 0
    vendor_path = Path(vendor_folder)
    if not vendor_path.exists():
        return 0
    # PresetBundle applies a parent's config before the child's config. Checking
    # only the child JSON rejects valid sparse presets that inherit this field.
    profiles, error = load_profile_documents(vendor_path)
    library_folder = vendor_path.parent.parent / "OrcaFilamentLibrary" / "filament"
    base_profiles, base_errors = load_profile_documents(library_folder)
    error += base_errors

    for name, (file_path, data) in profiles.items():
        if data.get("instantiation") != "true":
            continue
        try:
            compatible_printers = inherited_profile_value(
                profiles, name, "compatible_printers", base_profiles)
            if not isinstance(compatible_printers, list) or not compatible_printers:
                raise ValueError("missing or empty compatible_printers")
            if any(not isinstance(p, str) or not p.strip() for p in compatible_printers):
                raise ValueError("compatible_printers must contain nonempty strings")
        except ValueError as exc:
            print(f"Invalid filament profile in {file_path}: {exc}")
            error += 1
    return error


def inherited_profile_value(profiles, name, key, base_profiles=None):
    """Resolve a sparse config field, retaining explicit empty child values.

    Validate the full parent chain even after finding a value: the native loader
    rejects a missing parent, and a cycle cannot be loaded in dependency order.
    """
    seen = set()
    missing = object()
    value = missing
    scope = profiles
    while name:
        if name not in scope and scope is profiles and base_profiles is not None:
            scope = base_profiles
        identity = (id(scope), name)
        if identity in seen:
            raise ValueError(f"inheritance cycle at {name!r}")
        seen.add(identity)
        if name not in scope:
            raise ValueError(f"missing inherited profile {name!r}")
        data = scope[name][1]
        if value is missing and key in data:
            value = data[key]
        name = data.get("inherits", "")
        if not isinstance(name, str):
            raise ValueError("inherits must be a string")
        if "inherits" in data and not name:
            raise ValueError("explicit inherits must not be empty")
    return None if value is missing else value

def load_available_filament_profiles(profiles_dir, vendor_name):
    """
    Load all available filament profiles from a vendor's directory.
    
    Parameters:
        profiles_dir (Path): The directory containing vendor profile directories
        vendor_name (str): The name of the vendor directory
        
    Returns:
        set: A set of filament profile names
    """
    profiles = set()
    vendor_path = profiles_dir / vendor_name / "filament"
    
    if not vendor_path.exists():
        return profiles
    
    for file_path in vendor_path.rglob("*.json"):
        try:
            with open(file_path, 'r') as fp:
                data = json.load(fp)
                if "name" in data:
                    profiles.add(data["name"])
        except Exception as e:
            print(f"Error loading filament profile {file_path}: {e}")
    
    return profiles

def check_machine_default_materials(profiles_dir, vendor_name):
    """
    Checks if default materials referenced in machine profiles exist in 
    the vendor's filament library or in the global OrcaFilamentLibrary.
    
    Parameters:
        profiles_dir (Path): The base profiles directory
        vendor_name (str): The vendor name to check
        
    Returns:
        int: Number of missing filament references found
    """
    error_count = 0
    machine_dir = profiles_dir / vendor_name / "machine"
    
    if not machine_dir.exists():
        print(f"No machine profiles found for vendor: {vendor_name}")
        return 0
        
    # Load available filament profiles
    vendor_filaments = load_available_filament_profiles(profiles_dir, vendor_name)
    global_filaments = load_available_filament_profiles(profiles_dir, "OrcaFilamentLibrary")
    all_available_filaments = vendor_filaments.union(global_filaments)
    
    # Check each machine profile
    for file_path in machine_dir.rglob("*.json"):
        try:
            with open(file_path, 'r') as fp:
                data = json.load(fp)
                
            default_materials = None
            if "default_materials" in data:
                default_materials = data["default_materials"]
            elif "default_filament_profile" in data:
                default_materials = data["default_filament_profile"]
                
            if default_materials:
                if isinstance(default_materials, list):
                    for material in default_materials:
                        if material not in all_available_filaments:
                            print(f"Missing filament profile: '{material}' referenced in {file_path.relative_to(profiles_dir)}")
                            error_count += 1
                else:
                    # Handle semicolon-separated list of materials in a string
                    if ";" in default_materials:
                        for material in default_materials.split(";"):
                            material = material.strip()
                            if material and material not in all_available_filaments:
                                print(f"Missing filament profile: '{material}' referenced in {file_path.relative_to(profiles_dir)}")
                                error_count += 1
                    else:
                        # Single material in a string
                        if default_materials not in all_available_filaments:
                            print(f"Missing filament profile: '{default_materials}' referenced in {file_path.relative_to(profiles_dir)}")
                            error_count += 1
                        
        except Exception as e:
            print(f"Error processing machine profile {file_path}: {e}")
            error_count += 1
            
    return error_count

def main():
    print("Checking compatible_printers ...")
    parser = argparse.ArgumentParser(description="Check profiles for issues")
    parser.add_argument("--vendor", type=str, required=False, help="Vendor name")
    parser.add_argument("--check-filaments", default=True, action="store_true", help="Check compatible_printers in filament profiles")
    parser.add_argument("--check-materials", action="store_true", help="Check default materials in machine profiles")
    args = parser.parse_args()
    
    script_dir = Path(__file__).resolve().parent
    profiles_dir = script_dir.parent / "resources" / "profiles"
    checked_vendor_count = 0
    errors_found = 0
    
    if args.vendor:
        if args.check_filaments or not (args.check_materials and not args.check_filaments):
            errors_found += check_filament_compatible_printers(profiles_dir / args.vendor / "filament")
        if args.check_materials:
            errors_found += check_machine_default_materials(profiles_dir, args.vendor)
        checked_vendor_count += 1
    else:
        for vendor_dir in profiles_dir.iterdir():
            # skip "OrcaFilamentLibrary" folder
            if vendor_dir.name == "OrcaFilamentLibrary":
                continue
            if vendor_dir.is_dir():
                if args.check_filaments or not (args.check_materials and not args.check_filaments):
                    errors_found += check_filament_compatible_printers(vendor_dir / "filament")
                if args.check_materials:
                    errors_found += check_machine_default_materials(profiles_dir, vendor_dir.name)
            checked_vendor_count += 1

    if errors_found > 0:
        print(f"Errors found in {errors_found} profile files")
        exit(-1)
    else:
        print(f"Checked {checked_vendor_count} vendor files")
        exit(0)


if __name__ == "__main__":
    main()
