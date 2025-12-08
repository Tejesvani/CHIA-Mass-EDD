import pandas as pd
import sys

def inspect_excel_structure(file_path):
    """
    Inspect the Excel file to understand its structure.
    This helps determine how many rows to skip for each sheet.
    """
    print("="*80)
    print("EXCEL FILE STRUCTURE INSPECTION")
    print("="*80)
    print(f"\nFile: {file_path}\n")
    
    try:
        # Load Excel file
        xl_file = pd.ExcelFile(file_path)
        sheet_names = xl_file.sheet_names
        
        print(f"✓ Successfully loaded Excel file")
        print(f"✓ Total number of sheets: {len(sheet_names)}\n")
        
        print("="*80)
        print("ALL SHEET NAMES:")
        print("="*80)
        
        for i, sheet in enumerate(sheet_names, 1):
            print(f"{i:3d}. {sheet}")
        
        # Inspect first few sheets in detail
        print("\n" + "="*80)
        print("DETAILED INSPECTION OF FIRST 5 SHEETS")
        print("="*80)
        
        for sheet_name in sheet_names[:5]:
            print(f"\n{'─'*80}")
            print(f"Sheet: {sheet_name}")
            print(f"{'─'*80}")
            
            # Read first 15 rows without header
            df_preview = pd.read_excel(
                file_path, 
                sheet_name=sheet_name, 
                header=None, 
                nrows=15
            )
            print(df_preview.to_string(index=True))
            
            # Get total row count
            df_full = pd.read_excel(file_path, sheet_name=sheet_name, header=None)
            print(f"\n✓ Total rows in this sheet: {len(df_full)}")
            print(f"✓ Total columns: {len(df_full.columns)}")
        
        print("\n" + "="*80)
        print("INSPECTION COMPLETE")
        print("="*80)
    
        return sheet_names
        
    except FileNotFoundError:
        print(f"✗ Error: File not found at '{file_path}'")
        print("Please ensure the Excel file is in the data/raw/ directory")
        return None
    except Exception as e:
        print(f"✗ Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return None


if __name__ == "__main__":
    # Path to your Excel file
    EXCEL_FILE = "data/raw/CMSR-EDD-Quarterly-Databook-10-01-2019-to-03-31-2025.xlsx"
    
    inspect_excel_structure(EXCEL_FILE)
