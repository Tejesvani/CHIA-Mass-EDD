#!/usr/bin/env python3
"""
create_bronze_tables.py

Dynamically infers CSV headers from S3 and creates Snowflake Bronze tables
with meaningful column names using CREATE TABLE IF NOT EXISTS.

This script:
- Assumes CSVs already exist in S3
- Creates one Bronze table per CSV
- Does NOT ingest data (DDL only)
"""

import csv
import io
import logging
import os
import re
from typing import List

from botocore.exceptions import ClientError
from snowflake.connector.cursor import SnowflakeCursor

# 🔹 Import shared utilities
from utils import (
    AppConfig,
    load_config,
    list_csv_keys,
    sf_connect,
    table_name_from_s3_key,
)


# Logging
logger = logging.getLogger(__name__)


# Identifier sanitization (Bronze-specific → stays here)
_SF_RESERVED = {
    "select", "from", "where", "group", "order", "by", "table", "schema",
    "database", "insert", "update", "delete", "create", "drop", "alter",
    "null", "and", "or",
}


# S3 CSV header reader (Bronze-specific)
def read_csv_header(bucket: str, key: str, sample_bytes: int) -> List[str]:
    import boto3
    from botocore.config import Config as BotoConfig

    client = boto3.client(
        "s3",
        config=BotoConfig(retries={"max_attempts": 10, "mode": "standard"}),
    )

    try:
        resp = client.get_object(
            Bucket=bucket,
            Key=key,
            Range=f"bytes=0-{sample_bytes - 1}",
        )
        raw_bytes = resp["Body"].read()
    except ClientError as e:
        raise RuntimeError(f"Failed to read header from s3://{bucket}/{key}: {e}")

    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)

    if not header:
        raise RuntimeError(f"Empty or invalid CSV: s3://{bucket}/{key}")

    return [h.strip() for h in header]



# Snowflake helpers (Bronze-specific)
def ensure_db_schema(cur: SnowflakeCursor, cfg: AppConfig) -> None:
    cur.execute(f"CREATE DATABASE IF NOT EXISTS {cfg.sf_database}")
    cur.execute(f"CREATE SCHEMA IF NOT EXISTS {cfg.sf_database}.{cfg.sf_schema}")
    cur.execute(f"USE DATABASE {cfg.sf_database}")
    cur.execute(f"USE SCHEMA {cfg.sf_schema}")
    cur.execute(f"USE WAREHOUSE {cfg.sf_warehouse}")


def table_exists(cur: SnowflakeCursor, cfg: AppConfig, table_name: str) -> bool:
    sql = """
        SELECT 1
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_CATALOG = %s
          AND TABLE_SCHEMA = %s
          AND TABLE_NAME = %s
        LIMIT 1
    """
    cur.execute(
        sql,
        (
            cfg.sf_database.upper(),
            cfg.sf_schema.upper(),
            table_name.upper(),
        ),
    )
    return cur.fetchone() is not None


def create_table_if_not_exists(
    cur: SnowflakeCursor,
    cfg: AppConfig,
    table_name: str,
    columns: List[str],
) -> None:
    if len(columns) > 500:
        raise RuntimeError(f"Too many columns ({len(columns)}) in {table_name}")

    col_defs = ",\n  ".join(f"{c} STRING" for c in columns)

    sql = f"""
    CREATE TABLE IF NOT EXISTS {cfg.sf_database}.{cfg.sf_schema}.{table_name} (
      {col_defs},
      source_filename STRING,
      load_ts TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
    );
    """
    cur.execute(sql)



# Main
def create_bronze_tables_main() -> int:
    cfg = load_config()

    logger.info(
        "Starting Bronze table creation for s3://%s/%s",
        cfg.s3_bucket,
        cfg.s3_prefix,
    )

    keys = list_csv_keys(cfg.s3_bucket, cfg.s3_prefix)
    if not keys:
        logger.warning("No CSV files found. Exiting.")
        return 0

    conn = sf_connect(cfg)
    try:
        cur = conn.cursor()
        try:
            ensure_db_schema(cur, cfg)

            created, skipped = 0, 0
            for key in keys:
                table_name = table_name_from_s3_key(key, cfg.table_prefix)

                if table_exists(cur, cfg, table_name):
                    skipped += 1
                    logger.info("SKIP (exists): %s", table_name)
                    continue

                raw_header = read_csv_header(
                    cfg.s3_bucket, key, sample_bytes=512 * 1024
                )

                cols = [c.strip() for c in raw_header]

                # Fail fast if extraction produced bad headers
                if len(cols) != len(set(cols)):
                    raise RuntimeError(
                        f"Duplicate column names found in {key}. "
                        "Fix extract_excel.py before proceeding."
                    )

                # Guard against collision with Bronze metadata columns
                reserved = {"source_filename", "load_ts"}
                if reserved.intersection(cols):
                    raise RuntimeError(
                        f"Column name collision in {key}: {reserved.intersection(cols)}"
                    )

                create_table_if_not_exists(cur, cfg, table_name, cols)
                created += 1
                logger.info("CREATED: %s", table_name)

            logger.info(
                "Bronze table creation complete. created=%d skipped=%d",
                created,
                skipped,
            )
        finally:
            cur.close()
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(create_bronze_tables_main())
