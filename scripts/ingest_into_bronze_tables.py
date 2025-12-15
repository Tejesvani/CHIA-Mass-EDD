#!/usr/bin/env python3
"""
ingest_into_bronze_tables.py

Loads CSV files from S3 into existing Snowflake Bronze tables
using Snowflake COPY INTO.

Responsibilities:
- Append raw data into Bronze tables
- One CSV → one Bronze table
- Idempotent (safe to re-run)
- No transformations

Assumes:
- Bronze tables already exist
- Snowflake stage + file format already exist
"""

import logging

from snowflake.connector.cursor import SnowflakeCursor

# 🔹 Shared utilities
from utils import (
    load_config,
    list_csv_keys,
    sf_connect,
    table_name_from_s3_key,
)

logger = logging.getLogger(__name__)


# COPY INTO logic (Bronze-specific)
def copy_into_bronze(
    cur: SnowflakeCursor,
    database: str,
    schema: str,
    stage_name: str,
    file_format_name: str,
    table_name: str,
    file_name: str,
):
    sql = f"""
    COPY INTO {database}.{schema}.{table_name}
    FROM @{stage_name}/{file_name}
    FILE_FORMAT = (FORMAT_NAME = {file_format_name})
    MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
    ON_ERROR = CONTINUE;
    """
    logger.info("COPY INTO %s ← %s", table_name, file_name)
    cur.execute(sql)
    return cur.fetchall()



# Main
def ingest_bronze_main() -> int:
    cfg = load_config()

    logger.info(
        "Starting Bronze ingestion from s3://%s/%s",
        cfg.s3_bucket,
        cfg.s3_prefix,
    )

    csv_keys = list_csv_keys(cfg.s3_bucket, cfg.s3_prefix)
    if not csv_keys:
        logger.warning("No CSV files found. Exiting.")
        return 0

    logger.info("Found %d CSV files", len(csv_keys))

    conn = sf_connect(cfg)
    try:
        cur = conn.cursor()
        try:
            # Ensure correct context
            cur.execute(f"USE DATABASE {cfg.sf_database}")
            cur.execute(f"USE SCHEMA {cfg.sf_schema}")
            cur.execute(f"USE WAREHOUSE {cfg.sf_warehouse}")

            processed = 0
            for key in csv_keys:
                file_name = key.split("/")[-1]
                table_name = table_name_from_s3_key(key, cfg.table_prefix)

                try:
                    copy_into_bronze(
                        cur=cur,
                        database=cfg.sf_database,
                        schema=cfg.sf_schema,
                        stage_name=cfg.stage_name,
                        file_format_name=cfg.file_format_name,
                        table_name=table_name,
                        file_name=file_name,
                    )
                    processed += 1
                except Exception:
                    logger.exception(
                        "Failed to load file %s into table %s",
                        file_name,
                        table_name,
                    )

            logger.info(
                "Bronze ingestion complete. Files processed=%d",
                processed,
            )

        finally:
            cur.close()
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(ingest_bronze_main())

