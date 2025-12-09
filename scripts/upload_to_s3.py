import os
import boto3
from botocore.exceptions import ClientError


def upload_file_to_s3(local_path, bucket, s3_key):
    """
    Upload a single file to S3.
    """
    s3_client = boto3.client("s3")

    try:
        print(f"Uploading {local_path} -> s3://{bucket}/{s3_key}")
        s3_client.upload_file(local_path, bucket, s3_key)
    except ClientError as e:
        print(f"Failed to upload {local_path}: {e}")


def upload_extracted_data(bucket):
    base_dir = "/opt/airflow/data/extracted"

    # Walk through category folders
    for category in os.listdir(base_dir):
        category_path = os.path.join(base_dir, category)

        if not os.path.isdir(category_path):
            continue

        # Upload each CSV inside the category
        for filename in os.listdir(category_path):
            if not filename.endswith(".csv"):
                continue

            sheet_name = filename.replace(".csv", "").strip()
            local_file_path = os.path.join(category_path, filename)

            # New S3 naming: category_sheet.csv
            s3_key = f"data/extracted/{category}_{sheet_name}.csv"

            upload_file_to_s3(local_file_path, bucket, s3_key)


def upload_metadata(bucket):
    metadata_dir = "/opt/airflow/data/metadata"
    metadata_file = os.path.join(metadata_dir, "sections.json")

    if os.path.exists(metadata_file):
        s3_key = "data/metadata/sections.json"
        upload_file_to_s3(metadata_file, bucket, s3_key)
    else:
        print("sections.json not found in metadata directory")


def main_upload_s3():
    bucket = os.getenv("EDD_DATA_BUCKET")
    if not bucket:
        raise ValueError("Missing environment variable: EDD_DATA_BUCKET")

    print("Uploading extracted data...")
    upload_extracted_data(bucket)

    print("Uploading metadata...")
    upload_metadata(bucket)

    print("Upload to S3 completed successfully.")


if __name__ == "__main__":
    main_upload_s3()
