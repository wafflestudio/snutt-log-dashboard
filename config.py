import os

# BigQuery
PROJECT_ID = "snutt-792f1"
DATASET_ID = "analytics_151365831"
TABLE_PREFIX = "events_"

# Local
DATA_DIR = "data"
EVENTS_FILE = "data/events.parquet"

# S3
S3_BUCKET = os.environ.get("S3_BUCKET", "snutt-log-dashboard")
S3_KEY = os.environ.get("S3_KEY", "events.parquet")
