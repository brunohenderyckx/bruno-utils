import os
import shutil
import sys

# ================= CONFIGURATION =================
# 1. Set this to False when you are ready to actually move files
DRY_RUN = False 

# 2. Your NAS Path
TARGET_DIR = r"\\192.168.1.11\Documents"

# 3. New Directory Structure Names
NEW_DIRS = [
    "00_Inbox_Sort",
    "01_Identity_&_Immigration",
    "02_Finance_&_Assets",
    "03_Career_&_Knowledge",
    "04_Life_&_Leisure",
    "99_Archive"
]

# 4. The Move Map: "Existing Folder Name" -> "New Destination Path"
# Note: The destination path includes the new name you want the folder to have.
FOLDER_MOVES = {
    # Identity & Immigration
    "01. Personal Information": "01_Identity_&_Immigration/01_Personal_IDs",
    "04. Immigration": "01_Identity_&_Immigration/02_Canada_Immigration",
    "Electronic Diversity Visa Program": "01_Identity_&_Immigration/03_US_Immigration/Electronic Diversity Visa Program",
    
    # Finance
    "02. Tax Files": "02_Finance_&_Assets/01_Taxes",
    "02. Financial Information": "02_Finance_&_Assets/02_Banking_Investments",
    
    # Career
    "03. Work and Education": "03_Career_&_Knowledge",
    
    # Life & Leisure
    "06. Travel": "04_Life_&_Leisure/01_Travel_Adventures",
    "07. Hobby": "04_Life_&_Leisure/02_Hobbies",
    "05. Fun and personal": "04_Life_&_Leisure/03_Media_Archives",
    
    # Archive
    "#recycle": "99_Archive/Recycle_Bin_Backup" # Optional: Move recycle bin content if accessible
}
# =================================================

def safe_move(src, dst):
    """Moves src to dst, creating parent directories if needed."""
    
    # 1. Check if source exists
    if not os.path.exists(src):
        print(f"[SKIP] Source not found: {src}")
        return

    # 2. Check if destination already exists (Collision check)
    if os.path.exists(dst):
        print(f"[WARNING] Destination already exists: {dst}")
        print(f"          - Skipping move of {src} to prevent overwrite.")
        return

    # 3. Execute Move
    if DRY_RUN:
        print(f"[DRY RUN] Would move: '{src}' \n       -> To: '{dst}'")
    else:
        try:
            # Create parent folder of destination if it doesn't exist
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            print(f"[SUCCESS] Moved: {src}")
        except Exception as e:
            print(f"[ERROR] Failed to move {src}: {e}")

def organize_root_files(root_path):
    """Moves loose files. Checks specific list first, then defaults to Inbox."""
    print("\n--- Scanning for loose root files ---")
    
    # 1. Map specific filenames to their perfect destination
    SPECIFIC_MOVES = {
        "2017-2018 Rental Lease.pdf": "02_Finance_&_Assets/03_Housing_Leases",
        "Notice_of_assessment_2019_04_29_02_09_05_298488.pdf": "02_Finance_&_Assets/01_Taxes",
        "Additional Proof Common-law relationship v3.docx": "01_Identity_&_Immigration/04_Relationship_Proof",
        "Revised Proof of common-law relationship v3.docx": "01_Identity_&_Immigration/04_Relationship_Proof",
        "High Level Planning Toronto.xlsx": "04_Life_&_Leisure/01_Travel_Adventures"
    }

    ignore_list = ["organize_nas.py", "manifest.json", ".DS_Store", "Thumbs.db", "desktop.ini"]

    for item in os.listdir(root_path):
        item_path = os.path.join(root_path, item)
        
        if os.path.isfile(item_path) and item not in ignore_list:
            # Check if we have a specific rule for this file
            if item in SPECIFIC_MOVES:
                dest_rel_path = SPECIFIC_MOVES[item]
                dest_path = os.path.join(root_path, dest_rel_path, item) # Keep original filename
            else:
                # Default to Inbox
                dest_path = os.path.join(root_path, "00_Inbox_Sort", item)
            
            safe_move(item_path, dest_path)

def main():
    print(f"Starting Cleanup on: {TARGET_DIR}")
    if DRY_RUN:
        print("!!! DRY RUN MODE - NO FILES WILL BE MOVED !!!\n")

    # 1. Create the Pillar folders (only if not Dry Run)
    if not DRY_RUN:
        for folder in NEW_DIRS:
            path = os.path.join(TARGET_DIR, folder)
            os.makedirs(path, exist_ok=True)

    # 2. Execute Folder Moves
    print("--- Moving Folders ---")
    for old_name, new_rel_path in FOLDER_MOVES.items():
        src_full = os.path.join(TARGET_DIR, old_name)
        dst_full = os.path.join(TARGET_DIR, new_rel_path)
        safe_move(src_full, dst_full)

    # 3. Cleanup Loose Files
    organize_root_files(TARGET_DIR)

    print("\nDone.")

if __name__ == "__main__":
    main()