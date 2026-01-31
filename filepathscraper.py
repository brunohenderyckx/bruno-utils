import os
import json

def generate_manifest(root_dir, output_file):
    manifest = []

    # os.walk yields a 3-tuple (dirpath, dirnames, filenames)
    for dirpath, dirnames, filenames in os.walk(root_dir):
        
        # Process directories
        for dirname in dirnames:
            full_path = os.path.join(dirpath, dirname)
            manifest.append({
                "name": dirname,
                "path": full_path,
                "type": "directory"
            })
            
        # Process files
        for filename in filenames:
            full_path = os.path.join(dirpath, filename)
            manifest.append({
                "name": filename,
                "path": full_path,
                "type": "file"
            })

    # Write to JSON file
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=4)
        print(f"Success. Data written to {output_file}")
    except IOError as e:
        print(f"Error writing file: {e}")

# Configuration
target_directory = r'\\192.168.1.11\Documents' # Change this to your path
output_filename = 'manifest.json'

if __name__ == "__main__":
    generate_manifest(target_directory, output_filename)