from __future__ import annotations

from enum import Enum


class IndustryType(str, Enum):
    BANKING_FINANCE = "banking_finance"
    HEALTHCARE = "healthcare"
    RETAIL_ECOMMERCE = "retail_ecommerce"
    MANUFACTURING = "manufacturing"
    EDUCATION = "education"
    LOGISTICS_SUPPLY_CHAIN = "logistics_supply_chain"
    IT_COMPANIES = "it_companies"
    TELECOMMUNICATIONS = "telecommunications"


class CompanyStatus(str, Enum):
    ONBOARDING = "onboarding"
    ACTIVE = "active"
    SUSPENDED = "suspended"


class RoleName(str, Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    MANAGER = "manager"
    ANALYST = "analyst"
    EMPLOYEE = "employee"


class SourceType(str, Enum):
    CSV_UPLOAD = "csv_upload"
    EXCEL_UPLOAD = "excel_upload"
    JSON_UPLOAD = "json_upload"
    POSTGRES = "postgres"
    MYSQL = "mysql"
    REST_API = "rest_api"
    KAFKA_STREAM = "kafka_stream"


class DatasetStatus(str, Enum):
    RAW = "raw"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class JobType(str, Enum):
    BATCH_CLEAN = "batch_clean"
    BATCH_AGGREGATE = "batch_aggregate"
    EXTERNAL_SYNC = "external_sync"
    STREAMING = "streaming"
    ML_TRAIN = "ml_train"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AnalysisType(str, Enum):
    DESCRIPTIVE = "descriptive"
    DIAGNOSTIC = "diagnostic"
    PREDICTIVE = "predictive"
    PRESCRIPTIVE = "prescriptive"
    CORRELATION = "correlation"
    TREND = "trend"
    COMPARATIVE = "comparative"


class MLTaskType(str, Enum):
    SALES_FORECAST = "sales_forecast"
    CHURN = "churn"
    FRAUD_ANOMALY = "fraud_anomaly"
    SEGMENTATION = "segmentation"
    DEMAND_FORECAST = "demand_forecast"
    RECOMMENDATION = "recommendation"
    EMPLOYEE_PERFORMANCE = "employee_performance"


class ReportType(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    ADHOC = "adhoc"


class ReportFormat(str, Enum):
    PDF = "pdf"
    XLSX = "xlsx"


class NotificationSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class NotificationCategory(str, Enum):
    JOB = "job"
    ANOMALY = "anomaly"
    REPORT = "report"
    SYSTEM = "system"
