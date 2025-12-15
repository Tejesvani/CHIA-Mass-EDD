#!/usr/bin/env python3
"""
create_bronze_tables.py

Dynamically infers CSV headers from S3 and creates Snowflake Bronze tables
with meaningful column names using CREATE TABLE IF NOT EXISTS.

Assumptions:
- CSVs are stored in: s3://<bucket>/data/extracted/*.csv
- Each CSV has a header row (first row is column names).
- You already created:
  - Snowflake STORAGE INTEGRATION
  - FILE FORMAT (CSV)
  - STAGE (optional for COPY; not needed for CREATE)
- Bronze schema exists (this script can also create DB/SCHEMA if configured to do so).

Environment variables required:
AWS:
  - AWS_REGION (optional)
  - AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY (if not using instance profile)
  - or AWS_PROFILE (if running locally via configured profile)

Snowflake:
  - SNOWFLAKE_ACCOUNT
  - SNOWFLAKE_USER
  - SNOWFLAKE_PASSWORD
  - SNOWFLAKE_ROLE (optional)
  - SNOWFLAKE_WAREHOUSE (optional but recommended)
  - SNOWFLAKE_DATABASE (default: CHIA_EDD)
  - SNOWFLAKE_SCHEMA (default: BRONZE)

Pipeline:
  - S3_BUCKET (default: chia-mass-edd-s3-data-bucket)
  - S3_PREFIX (default: data/extracted/)
  - TABLE_PREFIX (default: raw_)
"""


import csv
import io
import logging
import os
import re
import sys
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

import boto3
import snowflake.connector
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from snowflake.connector.cursor import SnowflakeCursor


# -----------------------------
# Logging
# -----------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


# -----------------------------
# Config
# -----------------------------
@dataclass(frozen=True)
class AppConfig:
    s3_bucket: str
    s3_prefix: str
    table_prefix: str

    sf_account: str
    sf_user: str
    sf_password: str
    sf_role: Optional[str]
    sf_warehouse: Optional[str]
    sf_database: str
    sf_schema: str
    sf_host: Optional[str]

    # Safety limits
    max_columns: int = 500  # guardrail
    sample_bytes: int = 512 * 1024  # read first 512KB to find header


def load_config() -> AppConfig:
    s3_bucket = os.getenv("S3_BUCKET")
    s3_prefix = os.getenv("S3_PREFIX")
    table_prefix = os.getenv("TABLE_PREFIX", "raw_")

    sf_account = must_env("SNOWFLAKE_ACCOUNT")
    sf_user = must_env("SNOWFLAKE_USER")
    sf_password = must_env("SNOWFLAKE_PASSWORD")
    sf_role = os.getenv("SNOWFLAKE_ROLE")
    sf_warehouse = os.getenv("SNOWFLAKE_WAREHOUSE")
    sf_database = os.getenv("SNOWFLAKE_DATABASE", "CHIA_EDD")
    sf_schema = os.getenv("SNOWFLAKE_SCHEMA", "BRONZE")
    sf_host = os.getenv("SNOWFLAKE_HOST")
    

    return AppConfig(
        s3_bucket=s3_bucket,
        s3_prefix=s3_prefix,
        table_prefix=table_prefix,
        sf_account=sf_account,
        sf_user=sf_user,
        sf_password=sf_password,
        sf_role=sf_role,
        sf_warehouse=sf_warehouse,
        sf_database=sf_database,
        sf_schema=sf_schema,
        sf_host=sf_host,
    )


def must_env(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return v


# -----------------------------
# Identifier sanitization
# -----------------------------
_SF_RESERVED = {
    # not exhaustive; we keep a small set and also guard with prefixes if needed
    "select", "from", "where", "group", "order", "by", "table", "schema",
    "database", "insert", "update", "delete", "create", "drop", "alter",
    "null", "and", "or",
}


def sanitize_identifier(raw: str) -> str:
    """
    Convert arbitrary column names to Snowflake-safe unquoted identifiers:
    - lower case
    - replace non-alphanumeric with underscore
    - collapse underscores
    - cannot start with digit
    - avoid reserved keywords
    """
    if raw is None:
        raw = ""

    s = raw.strip().lower()

    # Replace common symbols/phrases
    s = s.replace("%", "pct")
    s = s.replace("#", "num")
    s = s.replace("&", "and")

    # Replace all non-word chars with underscore
    s = re.sub(r"[^\w]+", "_", s, flags=re.UNICODE)
    s = re.sub(r"_+", "_", s).strip("_")

    if not s:
        s = "col"

    if s[0].isdigit():
        s = f"c_{s}"

    if s in _SF_RESERVED:
        s = f"{s}_col"

    return s


def dedupe_identifiers(cols: List[str]) -> List[str]:
    """
    Ensure unique column names after sanitization.
    If duplicates exist, suffix with _2, _3, ...
    """
    seen = {}
    out = []
    for c in cols:
        base = c
        if base not in seen:
            seen[base] = 1
            out.append(base)
        else:
            seen[base] += 1
            out.append(f"{base}_{seen[base]}")
    return out


def table_name_from_s3_key(key: str, table_prefix: str) -> str:
    """
    Convert filename (without .csv) into a table name:
    data/extracted/excess_length_of_stay_tab_vii-7.csv
    -> raw_excess_length_of_stay_tab_vii_7
    """
    filename = key.split("/")[-1]
    if filename.lower().endswith(".csv"):
        filename = filename[:-4]
    t = filename.lower()
    t = re.sub(r"[^\w]+", "_", t)
    t = re.sub(r"_+", "_", t).strip("_")
    if not t:
        t = "unknown"
    return f"{table_prefix}{t}"


# S3 helpers
def s3_client():
    region = os.getenv("AWS_REGION")
    cfg = BotoConfig(retries={"max_attempts": 10, "mode": "standard"})
    return boto3.client("s3", region_name=region, config=cfg)


def list_csv_keys(bucket: str, prefix: str) -> List[str]:
    """
    List all .csv keys under prefix (recursively).
    """
    client = s3_client()
    keys: List[str] = []
    token = None

    while True:
        kwargs = {"Bucket": bucket, "Prefix": prefix}
        if token:
            kwargs["ContinuationToken"] = token

        resp = client.list_objects_v2(**kwargs)
        for obj in resp.get("Contents", []):
            k = obj["Key"]
            if k.lower().endswith(".csv"):
                keys.append(k)

        if resp.get("IsTruncated"):
            token = resp.get("NextContinuationToken")
        else:
            break

    return keys


def read_csv_header(bucket: str, key: str, sample_bytes: int) -> List[str]:
    """
    Read only enough bytes from S3 to parse the first CSV row (header).
    Uses Range GET to avoid downloading full file.

    Returns list of raw column names exactly as in CSV.
    """
    client = s3_client()
    try:
        resp = client.get_object(
            Bucket=bucket,
            Key=key,
            Range=f"bytes=0-{sample_bytes - 1}",
        )
        raw_bytes = resp["Body"].read()
    except ClientError as e:
        raise RuntimeError(f"Failed to read header from s3://{bucket}/{key}: {e}") from e

    # Decode with utf-8-sig to gracefully handle BOM
    text = raw_bytes.decode("utf-8-sig", errors="replace")

    # Use csv reader for robust parsing
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        raise RuntimeError(f"Could not parse header from s3://{bucket}/{key} (empty or invalid CSV)")
    return [h.strip() for h in header]


# Snowflake helpers
def sf_connect(cfg: AppConfig):
    kwargs = dict(
        user=cfg.sf_user,
        password=cfg.sf_password,
        role=cfg.sf_role,
        warehouse=cfg.sf_warehouse,
        database=cfg.sf_database,
        schema=cfg.sf_schema,
    )

    if cfg.sf_host:
        kwargs["host"] = cfg.sf_host
        kwargs["account"] = cfg.sf_account
    else:
        kwargs["account"] = cfg.sf_account

    return snowflake.connector.connect(**kwargs)


def ensure_db_schema(cur: SnowflakeCursor, cfg: AppConfig) -> None:
    """
    Creates DB/Schema if they don't exist. Safe to run repeatedly.
    """
    cur.execute(f"CREATE DATABASE IF NOT EXISTS {cfg.sf_database}")
    cur.execute(f"CREATE SCHEMA IF NOT EXISTS {cfg.sf_database}.{cfg.sf_schema}")
    cur.execute(f"USE DATABASE {cfg.sf_database}")
    cur.execute(f"USE SCHEMA {cfg.sf_schema}")
    if cfg.sf_warehouse:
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
    cur.execute(sql, (cfg.sf_database.upper(), cfg.sf_schema.upper(), table_name.upper()))
    return cur.fetchone() is not None


def create_table_if_not_exists(
    cur: SnowflakeCursor,
    cfg: AppConfig,
    table_name: str,
    columns: List[str],
) -> None:
    """
    Creates a Bronze table with meaningful columns (all STRING) plus metadata columns.
    Uses CREATE TABLE IF NOT EXISTS to keep it idempotent.
    """
    if len(columns) > cfg.max_columns:
        raise RuntimeError(f"Refusing to create table {table_name}: too many columns ({len(columns)} > {cfg.max_columns})")

    col_defs = ",\n  ".join([f"{c} STRING" for c in columns])

    sql = f"""
    CREATE TABLE IF NOT EXISTS {cfg.sf_database}.{cfg.sf_schema}.{table_name} (
      {col_defs},
      source_filename STRING,
      load_ts TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
    );
    """
    cur.execute(sql)


# -----------------------------
# Main
# -----------------------------
def main() -> int:
    cfg = load_config()
    logger.info("Starting Bronze table auto-creation for s3://%s/%s", cfg.s3_bucket, cfg.s3_prefix)

    keys = list_csv_keys(cfg.s3_bucket, cfg.s3_prefix)
    if not keys:
        logger.warning("No CSV files found under s3://%s/%s", cfg.s3_bucket, cfg.s3_prefix)
        return 0

    logger.info("Found %d CSV files", len(keys))

    conn = sf_connect(cfg)
    try:
        cur = conn.cursor()
        try:
            ensure_db_schema(cur, cfg)

            created = 0
            skipped = 0
            for key in keys:
                table_name = table_name_from_s3_key(key, cfg.table_prefix)

                # Read header and sanitize
                raw_header = read_csv_header(cfg.s3_bucket, key, cfg.sample_bytes)
                sanitized_cols = [sanitize_identifier(c) for c in raw_header]
                sanitized_cols = dedupe_identifiers(sanitized_cols)

                # Avoid collisions with metadata columns
                sanitized_cols = [
                    ("src_filename" if c == "source_filename" else c) for c in sanitized_cols
                ]
                sanitized_cols = [
                    ("load_timestamp" if c == "load_ts" else c) for c in sanitized_cols
                ]

                if table_exists(cur, cfg, table_name):
                    skipped += 1
                    logger.info("SKIP (exists): %s  <-- %s", table_name, key)
                    continue

                create_table_if_not_exists(cur, cfg, table_name, sanitized_cols)
                created += 1
                logger.info("CREATED: %s  (%d cols)  <-- %s", table_name, len(sanitized_cols), key)

            logger.info("Done. created=%d skipped=%d total=%d", created, skipped, len(keys))
        finally:
            cur.close()
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        logger.exception("FAILED: %s", e)
        raise
