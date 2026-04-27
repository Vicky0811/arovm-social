# Arovm Social - Configuration
# ─────────────────────────────────────────────────────────────────────────────
# All secrets are loaded from environment variables set by Terraform user_data.
# Never hardcode credentials here.
# ─────────────────────────────────────────────────────────────────────────────

import os

REGION     = os.environ.get("REGION",     "us-east-1")
S3_BUCKET  = os.environ.get("S3_BUCKET",  "arovm-social-storage")

# Database — read exclusively from environment variables
DB_HOST     = os.environ.get("DB_HOST",     "")
DB_NAME     = os.environ.get("DB_NAME",     "arovm_social_db")
DB_USER     = os.environ.get("DB_USER",     "admin")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
DB_PASS     = DB_PASSWORD   # legacy alias used in lambda_handler.py

if not DB_HOST or not DB_PASSWORD:
    raise RuntimeError(
        "DB_HOST and DB_PASSWORD environment variables must be set.\n"
        "These are automatically injected by Terraform into /opt/arovm/.env"
    )
