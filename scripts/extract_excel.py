import os
import re
import json
import pandas as pd

RAW_FILE_PATH = "data/raw/CMSR-EDD-Quarterly-Databook-10-01-2019-to-03-31-2025.xlsx"
OUTPUT_BASE = "data/extracted"
METADATA_OUTPUT_PATH = "data/metadata/sections.json"

# Globals populated during extraction
SECTION_MAP = {}          # sheet → category (ex: "i-1" → "statewide_utilization")
FULL_SECTION_MAPPING = {} # section → { category, sheets }
SHEET_METADATA = {}       # sheet → metadata title extracted from sheet




def sanitize_filename(name: str) -> str:
    """Convert arbitrary sheet/category names into safe filesystem names."""
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(name).strip())
    return name.lower()


def detect_header_row(df: pd.DataFrame) -> int:
    """
    Detect the header row by choosing the first row with >=40% non-null columns.
    Returns -1 if no valid header found.
    """
    if df.empty:
        return -1

    threshold = max(2, int(df.shape[1] * 0.4))

    for idx, row in df.iterrows():
        if row.count() >= threshold:
            return idx

    return -1

def sanitize_column_name(col: str) -> str:
    """
    Convert Excel column headers into Snowflake-safe snake_case names.
    """
    col = str(col).strip().lower()

    col = col.replace("%", "pct")
    col = col.replace("&", "and")
    col = col.replace("#", "num")

    col = re.sub(r"[^\w]+", "_", col)
    col = re.sub(r"_+", "_", col).strip("_")

    if not col:
        col = "col"

    if col[0].isdigit():
        col = f"c_{col}"

    return col


def extract_data_table(df: pd.DataFrame, header_row: int) -> pd.DataFrame:
    """Convert detected header row to columns, then return table below it."""
    if header_row < 0 or header_row >= len(df):
        return pd.DataFrame()

    df = df.copy()
    raw_headers = df.iloc[header_row].astype(str)
    clean_headers = [sanitize_column_name(h) for h in raw_headers]
    df.columns = clean_headers

    table = df.iloc[header_row + 1:].copy()
    table = table.dropna(axis=1, how="all")
    table = table.dropna(how="all")

    return table.reset_index(drop=True)


# ----------------------------------------------------------
# Metadata Extraction
# ----------------------------------------------------------

def extract_sheet_metadata(df: pd.DataFrame) -> str:
    """
    Extract the metadata title from row 3 (index 2), col 1 (index 0).
    """
    try:
        title = str(df.iloc[2, 0]).strip()
        if title.lower() == "nan":
            return None
        return title
    except Exception:
        return None


# ----------------------------------------------------------
# Contents Parsing
# ----------------------------------------------------------

def parse_contents_row_for_sheets(row_text: str):
    """
    Parse occurrences of sheet refs like 'I-1', 'III-4', or 'I-1 to I-6'.
    Returns list of normalized sheet names (lowercase).
    """
    row_text = str(row_text)

    # Example: I-1 to I-6
    range_match = re.search(r'([IVX]+)-\s*(\d+)\s*(?:to|-|–)\s*([IVX]+)-\s*(\d+)', row_text, re.IGNORECASE)
    if range_match:
        prefix = range_match.group(1).lower()
        start = int(range_match.group(2))
        end = int(range_match.group(4))
        return [f"{prefix}-{i}" for i in range(start, end + 1)]

    # Single references
    singles = re.findall(r'([IVX]+)-\s*(\d+)', row_text, re.IGNORECASE)
    if singles:
        return [f"{s[0].lower()}-{int(s[1])}" for s in singles]

    return []


def extract_section_mapping(contents_df: pd.DataFrame):
    """
    Build structured mapping from Contents sheet:
    {
      "1": { "category": "...", "sheets": [...] },
      ...
    }
    """
    mapping = {}
    current_section = None

    for _, row in contents_df.iterrows():
        row_text = " ".join([str(x) for x in row if pd.notna(x)]).strip()
        if not row_text:
            continue

        # Section header rows: Section 1: Statewide Utilization
        sec_header = re.match(r"Section\s+(\d+)\s*:\s*(.+)", row_text, re.IGNORECASE)
        if sec_header:
            sec_num = sec_header.group(1)
            title = sec_header.group(2).strip()
            slug = sanitize_filename(title)

            mapping[sec_num] = {
                "category": slug,
                "sheets": []
            }
            current_section = sec_num

            # Check if sheet references also appear in header row
            sheets = parse_contents_row_for_sheets(row_text)
            if sheets:
                mapping[sec_num]["sheets"].extend(sheets)

            continue

        # Non-header row containing sheet codes
        if current_section:
            sheets = parse_contents_row_for_sheets(row_text)
            if sheets:
                mapping[current_section]["sheets"].extend(sheets)

    return mapping


def create_category_dirs(mapping):
    """Create directories for each category based on full mapping."""
    for sec_num, info in mapping.items():
        cat_dir = os.path.join(OUTPUT_BASE, info["category"])
        os.makedirs(cat_dir, exist_ok=True)


# ----------------------------------------------------------
# Build Final JSON Metadata File
# ----------------------------------------------------------

def build_metadata_json(section_map, sheet_metadata, full_section_mapping):
    """
    Save metadata in structure:
    {
        "I": {
            "category": "statewide_utilization",
            "sheets": {
                "i-1": "metadata title",
                ...
            }
        }
    }
    """
    final_output = {}

    # Convert full_section_mapping to Roman numeral keys
    for sec_num, info in full_section_mapping.items():
        sheet_list = info["sheets"]
        category = info["category"]

        # Convert "1" → "I"
        roman = convert_decimal_to_roman(int(sec_num))
        #roman = int(sec_num)

        final_output[roman] = {
            "category": category,
            "sheets": {}
        }

        for sheet_code in sheet_list:
            final_output[roman]["sheets"][sheet_code] = sheet_metadata.get(sheet_code, None)

    os.makedirs(os.path.dirname(METADATA_OUTPUT_PATH), exist_ok=True)

    with open(METADATA_OUTPUT_PATH, "w") as f:
        json.dump(final_output, f, indent=4)

    print(f"\n Metadata JSON saved to {METADATA_OUTPUT_PATH}\n")


def convert_decimal_to_roman(num: int) -> str:
    """
    Used for converting 1 → I, 2 → II, etc.
    """
    roman_map = [
        (1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'),
        (100, 'C'),  (90, 'XC'),  (50, 'L'),  (40, 'XL'),
        (10, 'X'),   (9, 'IX'),   (5, 'V'),   (4, 'IV'), (1, 'I')
    ]
    result = ""
    for (value, symbol) in roman_map:
        while num >= value:
            result += symbol
            num -= value
    return result


# ----------------------------------------------------------
# Core Sheet Processing
# ----------------------------------------------------------

def process_sheet(sheet_name: str, df: pd.DataFrame):
    global SECTION_MAP, FULL_SECTION_MAPPING, SHEET_METADATA

    print(f"\nProcessing sheet: {sheet_name}")

    # Skip Cover sheets
    if re.search(r'cover', sheet_name, re.IGNORECASE):
        print("  -> Skipping Cover sheet.")
        return

    # Contents sheet
    if re.search(r'content', sheet_name, re.IGNORECASE):
        print("  -> Parsing Contents sheet...")

        FULL_SECTION_MAPPING = extract_section_mapping(df)

        # Convert section mapping → sheet → category map
        for sec_num, info in FULL_SECTION_MAPPING.items():
            category = info["category"]
            for sheet_code in info["sheets"]:
                SECTION_MAP[sheet_code] = category

        #print(FULL_SECTION_MAPPING)
        create_category_dirs(FULL_SECTION_MAPPING)

        print(f"  -> Mapping created for {len(SECTION_MAP)} sheets.")
        return

    # Normalize sheet name to i-1, ii-1, iii-3, etc.
    lower = sheet_name.lower().strip()
    normalized = re.sub(r'[\s_]+', '-', lower)
    normalized = normalized.replace('–', '-').replace('—', '-')

    # Extract sheet-level metadata
    sheet_title = extract_sheet_metadata(df)
    SHEET_METADATA[normalized] = sheet_title
    #print(SHEET_METADATA)

    # Determine output folder based on section mapping
    category = SECTION_MAP.get(normalized, None)

    if category:
        out_dir = os.path.join(OUTPUT_BASE, category)
    else:
        out_dir = os.path.join(OUTPUT_BASE, sanitize_filename(sheet_name))

    os.makedirs(out_dir, exist_ok=True)

    # Detect header row
    header_row = detect_header_row(df)
    if header_row == -1:
        print(f"  -> No table detected. Skipping sheet '{sheet_name}'.")
        return

    flat_table = extract_data_table(df, header_row)
    if flat_table.empty:
        print(f"  -> Empty or non-tabular. Skipping '{sheet_name}'.")
        return

    # Save CSV
    csv_path = os.path.join(out_dir, f"{sanitize_filename(sheet_name)}.csv")
    flat_table.to_csv(csv_path, index=False)

    print(f"  -> Saved CSV: {csv_path}")


# ----------------------------------------------------------
# Main Execution
# ----------------------------------------------------------

def main_extraction():
    print("Reading Excel workbook...")
    xls = pd.ExcelFile(RAW_FILE_PATH)

    # First pass: find Contents and build mapping early
    for sheet in xls.sheet_names:
        if re.search(r'content', sheet, re.IGNORECASE):
            df = pd.read_excel(RAW_FILE_PATH, sheet_name=sheet, header=None)
            process_sheet(sheet, df)

    # Second pass: process all sheets normally
    for sheet in xls.sheet_names:
        df = pd.read_excel(RAW_FILE_PATH, sheet_name=sheet, header=None)
        process_sheet(sheet, df)

    # Build metadata JSON
    if SECTION_MAP:
        #print(SECTION_MAP)
        build_metadata_json(SECTION_MAP, SHEET_METADATA, FULL_SECTION_MAPPING)

    print("\n Extraction Complete.")


if __name__ == "__main__":
    main_extraction()
    
