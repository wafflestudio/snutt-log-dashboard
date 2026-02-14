"""BigQuery에서 screen_view 이벤트를 로컬 Parquet으로 다운로드하고 S3에 업로드."""

from __future__ import annotations

import argparse
import os

import boto3
import pandas as pd
from google.cloud import bigquery

from config import (
    DATA_DIR, EVENTS_FILE, PROJECT_ID, DATASET_ID, TABLE_PREFIX,
    S3_BUCKET, S3_KEY,
)

FULL_TABLE = f"`{PROJECT_ID}.{DATASET_ID}.{TABLE_PREFIX}*`"


def _s3_download():
    """S3에서 기존 Parquet 파일을 다운로드. 없으면 무시."""
    s3 = boto3.client("s3")
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        s3.download_file(S3_BUCKET, S3_KEY, EVENTS_FILE)
        print(f"Downloaded existing data from s3://{S3_BUCKET}/{S3_KEY}")
    except s3.exceptions.ClientError as e:
        if e.response["Error"]["Code"] == "404":
            print("No existing data in S3, starting fresh.")
        else:
            raise


def _s3_upload():
    """로컬 Parquet 파일을 S3에 업로드."""
    s3 = boto3.client("s3")
    s3.upload_file(EVENTS_FILE, S3_BUCKET, S3_KEY)
    print(f"Uploaded to s3://{S3_BUCKET}/{S3_KEY}")


def _get_last_date() -> str | None:
    """기존 Parquet 파일이 있으면 마지막 event_date를 반환."""
    if not os.path.exists(EVENTS_FILE):
        return None
    df = pd.read_parquet(EVENTS_FILE, columns=["event_date"])
    if df.empty:
        return None
    return df["event_date"].max()


def sync(start_date: str | None = None):
    # S3에서 기존 데이터 가져오기
    _s3_download()

    client = bigquery.Client(project=PROJECT_ID)

    if start_date is None:
        last = _get_last_date()
        if last is not None:
            start_date = last
            print(f"Incremental sync from {start_date}")
        else:
            start_date = "20200101"
            print(f"Full sync from {start_date}")
    else:
        print(f"Sync from {start_date}")

    sql = f"""
    SELECT
      user_pseudo_id,
      event_date,
      event_timestamp,
      (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'firebase_screen') AS screen_name
    FROM {FULL_TABLE}
    WHERE _TABLE_SUFFIX >= @start_date
      AND event_name = 'screen_view'
    """

    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("start_date", "STRING", start_date),
        ]
    )

    print("Querying BigQuery...")
    new_df = client.query(sql, job_config=job_config).to_dataframe()
    print(f"Downloaded {len(new_df)} rows")

    if new_df.empty:
        print("No new data.")
        return

    os.makedirs(DATA_DIR, exist_ok=True)

    # 기존 파일이 있으면 새 데이터와 병합 (중복 제거)
    if os.path.exists(EVENTS_FILE):
        existing_df = pd.read_parquet(EVENTS_FILE)
        # start_date 이후 데이터를 새로 받았으므로 기존에서 해당 날짜 이후 제거
        existing_df = existing_df[existing_df["event_date"] < start_date]
        combined = pd.concat([existing_df, new_df], ignore_index=True)
    else:
        combined = new_df

    combined.to_parquet(EVENTS_FILE, index=False)
    print(f"Saved {len(combined)} total rows to {EVENTS_FILE}")

    # S3에 업로드
    _s3_upload()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync BigQuery events to local Parquet")
    parser.add_argument("--start", type=str, default=None, help="Start date (YYYYMMDD)")
    args = parser.parse_args()
    sync(start_date=args.start)
