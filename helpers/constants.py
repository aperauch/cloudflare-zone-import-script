"""Constants used throughout the Cloudflare zone automation script."""

# Bulk redirect hardcoded settings
BULK_REDIRECT_TARGET = "https://www.transmedics.com/"
BULK_REDIRECT_SETTINGS = {
    "status_code": 301,
    "preserve_query_string": False,
    "include_subdomains": True,
    "subpath_matching": True,
    "preserve_path_suffix": False
}

# Valid values for CSV columns
VALID_ZONE_TYPES = ["full", "partial"]
VALID_LICENSE_TYPES = ["free", "pro", "enterprise", "ent"]
VALID_DNS_SOURCES = ["cloudflare", "custom", "auto"]
VALID_BOOLEAN_VALUES = {
    "true": True, "false": False,
    "1": True, "0": False,
    "yes": True, "no": False,
    "": False  # Default for empty values
}

# Cloudflare rate plan IDs (for subscription API)
PLAN_IDS = {
    "free": "free",
    "pro": "pro",
    "enterprise": "enterprise",
    "ent": "enterprise"
}

# Required CSV columns (case-insensitive)
REQUIRED_CSV_COLUMNS = [
    "zone name",
    "zone type",
    "license type",
    "enable foundation dns",
    "dns record source",
    "enable cloudflare managed ruleset",
    "bulk redirect list id"
]

# DNSSEC status values
DNSSEC_DELEGATED = "Delegated"
DNSSEC_CONFIGURED = "Configured"
DNSSEC_DISABLED = "Disabled"
DNSSEC_NOT_RESOLVED = "Not Resolved"
DNSSEC_UNKNOWN = "Unknown"

# Outcome values
OUTCOME_SUCCESS = "success"
OUTCOME_FAILED = "failed"
OUTCOME_SKIPPED = "skipped"

# Default file names
DEFAULT_OUTPUT_FILE = "results.csv"
DEFAULT_ROLLBACK_FILE = "rollback.csv"
DEFAULT_LOG_FILE = "cf_zone_setup.log"
