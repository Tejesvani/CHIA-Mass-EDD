

from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import sys
import os


# Add your project root to Python path (important for Docker!)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
#sys.path.insert(0, PROJECT_ROOT)

# Import your extraction function
from extract_excel import main_extraction

# Default parameters for the DAG
default_args = {
   "owner": "teja",
   "depends_on_past": False,
   "retries": 2,
   "retry_delay": timedelta(minutes=3),
}


# DAG Definition
with DAG(
   dag_id="chia_edd_data_extraction",
   default_args=default_args,
   description="Extracts metadata and sheet-level mapping from CHIA EDD Databook",
   start_date=datetime(2025, 1, 1),
   schedule_interval=None,       # Run manually for now
   catchup=False,
   max_active_runs=1,
   tags=["CHIA", "EDD", "extraction"],
) as dag:


   # Task 1: Run the extraction function
   extract_exceldata_task = PythonOperator(
       task_id="extract_exceldata",
       python_callable=main_extraction,   # Function call to extract_excel.py
   )


   extract_exceldata_task

