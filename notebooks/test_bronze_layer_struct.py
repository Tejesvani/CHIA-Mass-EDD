#!/usr/bin/env python
"""
test_bronze_layer_struct.py

For each category folder in data/extracted, identify groups of CSV files
that share identical schemas (column names and order).
"""

import argparse
from pathlib import Path
from typing import Dict, List, Tuple
import pandas as pd


def get_extracted_base(custom_base: str = None) -> Path:
    """
    Determine the path to data/extracted.
    If custom_base is provided, treat that as project root.
    Otherwise assume this script lives in /notebooks under project root.
    """
    if custom_base:
        root = Path(custom_base).resolve()
    else:
        root = Path(__file__).resolve().parents[1]

    extracted = root / "data" / "extracted"
    if not extracted.exists():
        raise FileNotFoundError(f"Expected folder not found: {extracted}")
    return extracted


def read_csv_schema(csv_path: Path) -> Tuple[str]:
    """
    Read only the header and return a tuple of column names.
    Tuple is hashable and can be used as dictionary key for grouping.
    """
    df = pd.read_csv(csv_path, nrows=0)
    return tuple(df.columns)


def group_by_schema(category_dir: Path) -> Dict[Tuple[str], List[str]]:
    """
    For a given category directory, return a mapping:
        schema_tuple -> list_of_files_with_that_schema
    """
    groups: Dict[Tuple[str], List[str]] = {}

    csv_files = sorted(f for f in category_dir.glob("*.csv") if f.is_file())
    for csv_file in csv_files:
        try:
            schema = read_csv_schema(csv_file)
            groups.setdefault(schema, []).append(csv_file.name)
        except Exception as e:
            print(f"Error reading {csv_file}: {e}")

    return groups


def analyze_all_categories(extracted_base: Path) -> None:
    """
    For each category folder, print schema groups.
    """
    print(f"Analyzing base directory: {extracted_base}\n")

    category_dirs = sorted(d for d in extracted_base.iterdir() if d.is_dir())

    if not category_dirs:
        print("No category directories found under data/extracted.")
        return

    for category_dir in category_dirs:
        category_name = category_dir.name
        print(f"Category: {category_name}")

        schema_groups = group_by_schema(category_dir)

        if not schema_groups:
            print("  No CSV files found.\n")
            continue

        print(f"  Found {len(schema_groups)} distinct schema groups")

        for idx, (schema, files) in enumerate(schema_groups.items(), start=1):
            print(f"  Group {idx}:")
            print(f"    Columns ({len(schema)}): {list(schema)}")
            print(f"    Files: {files}")
            print()

        print("-" * 60)


from pathlib import Path
import pandas as pd


def print_column_types_for_category(category_path: str) -> None:
    """
    Print all column names with inferred data types for every CSV file
    in a given category folder.

    Args:
        category_path (str): Path to a category directory such as:
                             "data/extracted/behavioral_health_tab"
    """
    category_dir = Path(category_path)

    if not category_dir.exists():
        print(f"Category folder not found: {category_dir}")
        return

    csv_files = sorted(f for f in category_dir.glob("*.csv") if f.is_file())

    if not csv_files:
        print(f"No CSV files found in category: {category_dir}")
        return

    print(f"Category: {category_dir.name}")
    print(f"Found {len(csv_files)} CSV files\n")

    for csv_file in csv_files:
        print(f"File: {csv_file.name}")

        try:
            df = pd.read_csv(csv_file)
        except Exception as e:
            print(f"  Error reading {csv_file}: {e}\n")
            continue

        dtypes = df.dtypes.to_dict()

        for col, dtype in dtypes.items():
            print(f"  {col}: {dtype}")

        print()



def main():
    parser = argparse.ArgumentParser(
        description="Group CSVs inside each category based on identical schema."
    )
    parser.add_argument(
        "--project-root",
        type=str,
        default=None,
        help="Optional project root path. If not provided, infer root from script location.",
    )
    args = parser.parse_args()

    extracted_base = get_extracted_base(args.project_root)
    analyze_all_categories(extracted_base)


if __name__ == "__main__":
    print_column_types_for_category("data/extracted/excess_length_of_stay_tab")
    #main()
