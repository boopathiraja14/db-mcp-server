"""
Database Registry Configuration
================================
Define every database the MCP server should expose.

Supported drivers:  sqlite | postgresql | mysql

Each entry:
  driver      – adapter type
  connection  – driver-specific connection info
  description – shown to agents
  tables      – per-table metadata (descriptions, column overrides)
"""

import os

DATABASE_REGISTRY: dict = {

    # ------------------------------------------------------------------
    # 1. Local SQLite – analytics warehouse (ships with the project)
    # ------------------------------------------------------------------
    "analytics": {
        "driver":      "sqlite",
        "connection":  {"database": "databases/analytics.db"},
        "description": "Product analytics events and user metrics.",
        "tables": {
            "events": {
                "description": "Raw product events (clicks, views, purchases).",
                "columns": {
                    "event_id":   "Unique event identifier (UUID).",
                    "user_id":    "Foreign key → users.user_id.",
                    "event_type": "Enum: click | view | purchase | signup.",
                    "properties": "JSON blob with event-specific payload.",
                    "occurred_at":"UTC timestamp when the event was recorded.",
                },
            },
            "users": {
                "description": "Registered user accounts.",
                "columns": {
                    "user_id":    "Unique user identifier (UUID).",
                    "email":      "User's email address (PII – restricted).",
                    "plan":       "Subscription tier: free | pro | enterprise.",
                    "created_at": "Account creation timestamp (UTC).",
                    "country":    "ISO-3166-1 alpha-2 country code.",
                },
            },
            "sessions": {
                "description": "Browser / app sessions.",
                "columns": {
                    "session_id": "Unique session identifier.",
                    "user_id":    "Foreign key → users.user_id.",
                    "started_at": "Session start timestamp (UTC).",
                    "ended_at":   "Session end timestamp (UTC), NULL if active.",
                    "device":     "Device type: desktop | mobile | tablet.",
                },
            },
        },
    },

    # ------------------------------------------------------------------
    # 2. PostgreSQL – transactional application database
    #    Set env vars or fill in connection details below.
    # ------------------------------------------------------------------
    "app_db": {
        "driver": "postgresql",
        "connection": {
            "host":     os.environ.get("APP_DB_HOST",     "localhost"),
            "port":     int(os.environ.get("APP_DB_PORT", "5432")),
            "database": os.environ.get("APP_DB_NAME",     "app"),
            "user":     os.environ.get("APP_DB_USER",     "readonly_user"),
            "password": os.environ.get("APP_DB_PASSWORD", ""),
        },
        "description": "Main application PostgreSQL database (orders, products, inventory).",
        "tables": {
            "orders": {
                "description": "Customer purchase orders.",
                "columns": {
                    "order_id":    "Primary key (serial).",
                    "customer_id": "Foreign key → customers.customer_id.",
                    "status":      "Order lifecycle state: pending | paid | shipped | delivered | cancelled.",
                    "total_cents": "Order total in USD cents.",
                    "created_at":  "Timestamp when order was placed.",
                },
            },
            "products": {
                "description": "Product catalogue.",
                "columns": {
                    "product_id":  "Primary key (serial).",
                    "sku":         "Stock-keeping unit code.",
                    "name":        "Human-readable product name.",
                    "price_cents": "Retail price in USD cents.",
                    "stock_qty":   "Units currently in stock.",
                    "category":    "Product category string.",
                },
            },
            "customers": {
                "description": "Registered customers (PII – restricted).",
                "columns": {
                    "customer_id": "Primary key (serial).",
                    "email":       "Customer email (PII).",
                    "first_name":  "First name (PII).",
                    "last_name":   "Last name (PII).",
                    "created_at":  "Account creation timestamp.",
                },
            },
        },
    },

    # ------------------------------------------------------------------
    # 3. MySQL – legacy reporting database
    # ------------------------------------------------------------------
    "reporting": {
        "driver": "mysql",
        "connection": {
            "host":     os.environ.get("REPORT_DB_HOST",     "localhost"),
            "port":     int(os.environ.get("REPORT_DB_PORT", "3306")),
            "database": os.environ.get("REPORT_DB_NAME",     "reporting"),
            "user":     os.environ.get("REPORT_DB_USER",     "readonly_user"),
            "password": os.environ.get("REPORT_DB_PASSWORD", ""),
        },
        "description": "Legacy MySQL reporting database (sales summaries, KPIs).",
        "tables": {
            "daily_sales": {
                "description": "Aggregated daily sales figures.",
                "columns": {
                    "date":          "Calendar date (YYYY-MM-DD).",
                    "revenue_cents": "Total revenue in USD cents.",
                    "order_count":   "Number of completed orders.",
                    "region":        "Sales region code.",
                },
            },
            "kpi_snapshots": {
                "description": "Weekly KPI snapshots for executive dashboards.",
                "columns": {
                    "snapshot_id":   "Primary key.",
                    "week_start":    "Monday of the reporting week.",
                    "metric_name":   "KPI name (e.g. 'churn_rate').",
                    "metric_value":  "Numeric value of the KPI.",
                    "unit":          "Unit string (%, $, count, …).",
                },
            },
        },
    },
}
