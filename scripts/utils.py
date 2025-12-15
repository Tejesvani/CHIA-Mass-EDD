#!/usr/bin/env python3
"""
utils.py

Shared utilities for CHIA EDD Snowflake ingestion pipelines.

This file contains:
- Configuration loading
- Environment validation
- S3 helpers
- Snowflake connection helper
- Naming helpers

Intended to be imported by:
- create_bronze_tables.py
- ingest_into_bronze_tables.py
(and future Silver / Gold scripts)
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from typing import List, Optional

import boto3
import snowflake.connector
from botocore.config import Config as BotoConfig



# Logging (shared)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


# Config
@dataclass(frozen=True)
class AppConfig:
    # S3
    s3_bucket: str
    s3_prefix: str
    table_prefix: str

    # Snowflake
    sf_account: str
    sf_user: str
    sf_password: str
    sf_role: Optional[str]
    sf_warehouse: str
    sf_database: str
    sf_schema: str
    sf_host: Optional[str]

    # Snowflake objects
    stage_name: str
    file_format_name: str


def must_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_config() -> AppConfig:
    """
    Load application configuration from environment variables.
    """
    return AppConfig(
        # S3
        s3_bucket=os.getenv("S3_BUCKET", "chia-mass-edd-s3-data-bucket"),
        s3_prefix=os.getenv("S3_PREFIX", "data/extracted/"),
        table_prefix=os.getenv("TABLE_PREFIX", "raw_"),

        # Snowflake
        sf_account=must_env("SNOWFLAKE_ACCOUNT"),
        sf_user=must_env("SNOWFLAKE_USER"),
        sf_password=must_env("SNOWFLAKE_PASSWORD"),
        sf_role=os.getenv("SNOWFLAKE_ROLE"),
        sf_warehouse=must_env("SNOWFLAKE_WAREHOUSE"),
        sf_database=os.getenv("SNOWFLAKE_DATABASE", "CHIA_EDD"),
        sf_schema=os.getenv("SNOWFLAKE_SCHEMA", "BRONZE"),
        sf_host=os.getenv("SNOWFLAKE_HOST"),

        # Snowflake objects (hard references)
        stage_name="chia_edd_stage",
        file_format_name="chia_edd_csv",
    )



# S3 helpers
def s3_client():
    """
    Create a boto3 S3 client with retry configuration.
    """
    return boto3.client(
        "s3",
        config=BotoConfig(retries={"max_attempts": 10, "mode": "standard"}),
    )


def list_csv_keys(bucket: str, prefix: str) -> List[str]:
    """
    List all CSV object keys under an S3 prefix (recursively).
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
            key = obj["Key"]
            if key.lower().endswith(".csv"):
                keys.append(key)

        if resp.get("IsTruncated"):
            token = resp.get("NextContinuationToken")
        else:
            break

    return keys


# Naming helpers
def table_name_from_s3_key(key: str, table_prefix: str) -> str:
    """
    Convert an S3 CSV key into a Snowflake table name.

    Example:
    data/extracted/excess_length_of_stay_tab_vii-7.csv
    -> raw_excess_length_of_stay_tab_vii_7
    """
    filename = key.split("/")[-1].replace(".csv", "")
    cleaned = re.sub(r"[^\w]+", "_", filename.lower()).strip("_")
    return f"{table_prefix}{cleaned}"


# Snowflake helpers
def sf_connect(cfg: AppConfig):
    """
    Create a Snowflake connection.
    Supports optional explicit host override.
    """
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

    logger.info("Connecting to Snowflake account: %s", cfg.sf_account)
    return snowflake.connector.connect(**kwargs)
