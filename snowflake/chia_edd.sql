-- Create your project database
CREATE DATABASE IF NOT EXISTS CHIA_EDD;

-- Create your schemas for medallion architecture
CREATE SCHEMA IF NOT EXISTS CHIA_EDD.BRONZE;
CREATE SCHEMA IF NOT EXISTS CHIA_EDD.SILVER;
CREATE SCHEMA IF NOT EXISTS CHIA_EDD.GOLD;

-- Create a warehouse (compute)
CREATE WAREHOUSE IF NOT EXISTS CHIA_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE;

-- Activate context
USE DATABASE CHIA_EDD;
USE SCHEMA BRONZE;
USE WAREHOUSE CHIA_WH;


-- Create Snowflake Storage  integration to connect Snowflake to S3
CREATE OR REPLACE STORAGE INTEGRATION chia_edd_s3_integration
  TYPE = EXTERNAL_STAGE
  STORAGE_PROVIDER = S3
  ENABLED = TRUE
  STORAGE_AWS_ROLE_ARN = 'arn:aws:iam::<AWS_Account_Number>:role/<AWS_Role_Name>'
  STORAGE_ALLOWED_LOCATIONS = ('s3://chia-mass-edd-s3-data-bucket/');

DESC INTEGRATION chia_edd_s3_integration;


-- File Format & Stage Setup
CREATE OR REPLACE FILE FORMAT chia_edd_csv
  TYPE = CSV
  PARSE_HEADER = TRUE
  FIELD_DELIMITER = ','
  FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  ERROR_ON_COLUMN_COUNT_MISMATCH = FALSE
  NULL_IF = ('', 'NULL', 'null');



CREATE OR REPLACE STAGE chia_edd_stage
  URL = 's3://chia-mass-edd-s3-data-bucket/data/extracted/'
  STORAGE_INTEGRATION = chia_edd_s3_integration
  FILE_FORMAT = chia_edd_csv;

LIST @chia_edd_stage;

SELECT CURRENT_ACCOUNT();
SELECT CURRENT_REGION();
SELECT CURRENT_USER();
SELECT CURRENT_ROLE();

SHOW WAREHOUSES;
SHOW TABLES;

