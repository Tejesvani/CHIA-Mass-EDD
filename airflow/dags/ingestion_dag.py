from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime, timedelta
import os
import sys


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from scripts.create_bronze_tables import create_bronze_tables_main
from scripts.ingest_into_bronze_tables import ingest_bronze_main

# Default arguments for the DAG
default_args = {
    "owner": "teja",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=3),
}


# DAG definition
with DAG(
    dag_id="chia_edd_bronze_ingestion",
    default_args=default_args,
    description="Ingest CHIA EDD CSVs from S3 into Snowflake Bronze layer",
    start_date=datetime(2025, 1, 1),
    schedule_interval=None,     # Manual for now
    catchup=False,
    max_active_runs=1,
    tags=["CHIA", "EDD", "bronze", "ingestion"],
) as dag:

    # Task 1: Create Bronze tables (DDL – safe & idempotent)
    create_bronze_tables = PythonOperator(
        task_id="create_bronze_tables",
        python_callable=create_bronze_tables_main,
    )

    # Task 2: Ingest data into Bronze tables (COPY INTO)
    ingest_bronze_data = PythonOperator(
        task_id="ingest_bronze_data",
        python_callable=ingest_bronze_main,
    )

    # Dependencies
    create_bronze_tables >> ingest_bronze_data
