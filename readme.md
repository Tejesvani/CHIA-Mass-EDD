# Massachusetts Acute Care Hospital Emergency Department Data Pipeline


## Overview
Data engineering pipeline that extracts Massachusetts Acute Care Hospital Quarterly Emergency Department data from the CHIA (Center for Health Information and Analysis) databook, loads it into Snowflake, and transforms it using dbt for analytics-ready insights.


## Project Structure
```plaintext
chia-mass-edd/
│
├── airflow/
│   ├── dags/                # All DAG definitions
│   └── logs/                # Auto-generated Airflow logs (ignored by git)
│
├── scripts/
│   └── extract_excel.py     # Core ETL logic for Excel → CSV extraction
│
├── data/
│   ├── raw/                 # Source XLSX files
│   ├── extracted/           # Generated CSV Tables (ignored by git)
│   └── metadata/            # Metadata JSON (ignored by git)
│
├── requirements.txt         # Python dependencies
├── Dockerfile               # Custom Airflow image
├── docker-compose.yaml      # Airflow cluster configuration
└── README.md
```

## About the Data
This project uses the **CMSR-EDD (Case Mix and Severity Report - Emergency Department Database) Quarterly Databook** from the Massachusetts Center for Health Information and Analysis (CHIA). The database consists of treat-and-release ED visits from all acute care hospitals in Massachusetts.

**Dataset Coverage**: October 2019 - March 2025

**Data Source**: [CHIA Emergency Department Database (EDD)](https://www.chiamass.gov/emergency-department-database-edd-reporting/)

The Emergency Department Database tracks:
- ED visit volumes and trends
- Patient demographics
- Discharge dispositions
- Visit characteristics by hospital and region
- Quarterly utilization patterns


## Tech Stack
- **Python**: Data extraction (pandas, openpyxl)
- **Snowflake**: Cloud data warehouse
- **dbt**: Data transformation and modeling
- **Git**: Version control


## Setup Instructions

### 1. Clone the repository
git clone <your-repo-url>
cd chia-mass-edd

### 2. Create and activate virtual environment
python -m venv venv
source venv/bin/activate    # On Windows: venv\Scripts\activate

### 3. Install dependencies
pip install -r requirements.txt

### 4. Add data file
Place `CMSR-EDD-Quarterly-Databook-10-01-2019-to-03-31-2025.xlsx` in the `data/raw/` directory.

### 5. Run data extraction
python scripts/extract_data.py

### 6. Configure Snowflake connection
Update `dbt/profiles.yml` with your Snowflake credentials (see dbt setup documentation).

### 7. Run dbt transformations
cd dbt
dbt run


## Project Phases

**Phase 1**: Project structure and Git initialization  
**Phase 2**: Data extraction from Excel to CSV  
**Phase 3**: Snowflake configuration and data loading  
**Phase 4**: dbt transformation models  
**Phase 5**: Analytics-ready datasets in Snowflake  


## Data Source Information
- **Organization**: Massachusetts Center for Health Information and Analysis (CHIA)
- **Dataset**: Emergency Department Database (EDD) - Quarterly Updates
- **Type**: Treat-and-release ED visits (excludes inpatient admissions and observation stays)
- **Coverage**: All acute care hospitals in Massachusetts
- **Update Frequency**: Quarterly



## Author
Tejesvani Muppara Vijayaram