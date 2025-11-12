# Cloudflare Zone Automation Script Requirements

## Overview

Develop a **Python 3** script that automates the creation and configuration of Cloudflare zones using the [Cloudflare Python SDK](https://github.com/cloudflare/cloudflare-python).
The script should read zone configuration details from a CSV file, perform the necessary actions in Cloudflare, and output a summary report in a CSV format.

---

## Command-Line Arguments

The script must accept the following arguments:

| Argument        | Required | Description                                                        |
| --------------- | -------- | ------------------------------------------------------------------ |
| `--api-token`   | Yes*     | The Cloudflare API token used for authentication. Can also be set via `CF_API_TOKEN` environment variable. |
| `--account-id`  | Yes*     | The Cloudflare account ID for zone creation. Can also be set via `CF_ACCOUNT_ID` environment variable. |
| `--csv-file`    | Yes      | The path to the input CSV file containing zone configuration data. |
| `--output-file` | No       | The path to the output CSV file where results will be written. Defaults to `results.csv` in the current directory. |
| `--rollback-file` | No     | The path to the rollback CSV file where undo information will be written. Defaults to `rollback.csv` in the same directory as the resolved absolute path of the output file. |
| `--log-file`    | No       | The path to the log file. Defaults to `cf_zone_setup.log` in the current directory. |
| `--dry-run`     | No       | If set, simulate operations without making actual API calls. Performs all validations (API token, account ID, CSV format, file paths) but skips mutation operations. Useful for validation. |
| `--force`       | No       | If set, allows updates to existing zones. Without this flag, existing zones are skipped with a warning. |

**Note**: Arguments marked with * can be provided via environment variables. CLI arguments take precedence over environment variables.

Example usage:

```bash
# Standard execution
python3 cf_zone_setup.py --api-token <CF_API_TOKEN> --account-id <ACCOUNT_ID> --csv-file input.csv --output-file results.csv

# Using environment variables
export CF_API_TOKEN="your_token_here"
export CF_ACCOUNT_ID="your_account_id_here"
python3 cf_zone_setup.py --csv-file input.csv --output-file results.csv

# With custom log file
python3 cf_zone_setup.py --api-token <CF_API_TOKEN> --account-id <ACCOUNT_ID> --csv-file input.csv --output-file results.csv --log-file custom.log

# With custom rollback file location
python3 cf_zone_setup.py --api-token <CF_API_TOKEN> --account-id <ACCOUNT_ID> --csv-file input.csv --output-file results.csv --rollback-file undo.csv

# Dry run mode (validation only)
python3 cf_zone_setup.py --api-token <CF_API_TOKEN> --account-id <ACCOUNT_ID> --csv-file input.csv --dry-run

# Force update existing zones
python3 cf_zone_setup.py --api-token <CF_API_TOKEN> --account-id <ACCOUNT_ID> --csv-file input.csv --force
```

---

## Input CSV Format

The input CSV must include the following columns:

| Column Name                         | Description                                                                               |
| ----------------------------------- | ----------------------------------------------------------------------------------------- |
| `Zone Name`                         | The domain name of the zone to be created (e.g., `example.com`).                          |
| `Zone Type`                         | Either `Full` or `Partial`. Defaults to **Full** if left blank.                           |
| `License Type`                      | Either `Free` or `Pro`. Defaults to **Free** if left blank.                               |
| `Enable Foundation DNS`             | Either `True` or `False`. Defaults to **False** if blank.                                 |
| `DNS Record Source`                 | Defines how DNS records are added: `Cloudflare`, `Custom`, `Auto`, or a file path.        |
| `Enable Cloudflare Managed Ruleset` | Either `True` or `False`. Defaults to **False** if blank.                                 |
| `Bulk Redirect List ID`             | The ID (UUID) of the existing bulk redirect list. If provided, the zone will be added as a redirect to the list. If blank, no redirects are configured. |

---

## Script Functionality

For each row in the input CSV, the script must perform the following actions:

1. **Check DNSSEC Status**

   * Before creating the zone, determine DNSSEC status
   * Query both the zone's DNSKEY and the parent zone's DS records
   * Classify status:
     * `Delegated` (DS present at parent)
     * `Configured` (DNSKEY present, no DS)
     * `Disabled` (no DNSKEY)
     * `Not Resolved` (NXDOMAIN)
     * `Unknown` (errors/timeouts)
   * Print the DNSSEC status to the console
   * Store the status for inclusion in the results CSV
   * Log any DNS query errors (zone may not exist yet, which is expected)

2. **Create Zone**

   * Check if the zone already exists in the account
   * If the zone exists:
     * Without `--force` flag: Skip the zone with a warning and mark as "Skipped" in the results
     * With `--force` flag: Continue processing and update the existing zone settings
   * If the zone does not exist: Create a new Cloudflare zone using the `Zone Name` value

3. **Set Zone Type**

   * Apply the zone type (`Full` or `Partial`) based on the `Zone Type` column.
   * Default: **Full**.

4. **Set License Type**

   * Apply the desired Cloudflare plan (`Free` or `Pro`) based on the `License Type` column.
   * Default: **Free**.

5. **Configure Foundation DNS**

   * Enable or disable Foundation DNS per the `Enable Foundation DNS` column.
   * Default: **False** (no action taken).

6. **Configure DNS Records**

   * If `DNS Record Source` is:

     * `Cloudflare` → Use Cloudflare’s default DNS setup.
     * `Custom` → Skip automatic configuration.
     * `Auto` → Use Cloudflare’s DNS auto-discovery feature.
     * A file path → Import DNS records from the specified file.
   * If blank → No action taken.

7. **Configure Managed Ruleset**

   * Enable or disable the Cloudflare Managed Ruleset per the `Enable Cloudflare Managed Ruleset` column.
   * Default: **False** (no action taken).

8. **Configure Bulk Redirect List**

   * If `Bulk Redirect List ID` is provided:
     * Add the zone as a redirect rule to the existing bulk redirect list
     * Use the zone name (from `Zone Name` column) as the source URL
     * Apply hardcoded redirect settings:
       * **Target URL**: `https://www.transmedics.com/`
       * **Status Code**: `301`
       * **Preserve Query String**: `false`
       * **Include Subdomains**: `false`
       * **Subpath Matching**: `true`
       * **Preserve Path Suffix**: `false`
   * If blank → No action taken.

---

## Output Format

### Results CSV

The script must always generate a results CSV. If a value is specified with the `--output-file` argument, then the script will write to that file. If no argument is provided, the script will create a file named `results.csv` in the current directory. Results files should be overwritten if they already exist. The results file should have the following columns and data in it:

| Column Name                         | Description                                                            |
| ----------------------------------- | ---------------------------------------------------------------------- |
| `Zone Name`                         | The zone domain name.                                                  |
| `DNSSEC Status`                     | DNSSEC status before zone creation: `Delegated`, `Configured`, `Disabled`, `Not Resolved`, or `Unknown`. |
| `Zone Status`                       | The Cloudflare API-reported status (e.g., `active`, `pending`).        |
| `Zone ID`                           | The Cloudflare-assigned unique ID for the zone.                        |
| `Zone Type`                         | The type of zone (`Full` or `Partial`).                                |
| `Zone License`                      | The applied plan type (`Free`, `Pro`, etc.).                           |
| `Zone NS Servers`                   | The Cloudflare-assigned nameservers (if applicable).                   |
| `Export of DNS Records`             | Path or reference to exported DNS records.                             |
| `Cloudflare Managed Ruleset Status` | Whether the ruleset was successfully applied.                          |
| `Bulk Redirect Status`              | Whether bulk redirects were successfully configured.                   |
| `Bulk Redirect List ID`             | The ID of the redirect list used.                                      |
| `Success`                           | Boolean indicating whether all operations completed successfully (`True`/`False`). |
| `Outcome`                           | Overall outcome for the row: `success`, `failed`, or `skipped`.        |
| `Error`                             | Any error message returned by the API or encountered during execution. |

### Rollback CSV

The script must always generate a rollback CSV file to enable undo operations (unless running in `--dry-run` mode). If a value is specified with the `--rollback-file` argument, then the script will write to that file. If no argument is provided, the script will create a file named `rollback.csv` in the same directory as the resolved absolute path of the output file. Rollback files should be overwritten if they already exist.

This file tracks all operations performed so they can be reversed if needed. The rollback file should have the following columns:

| Column Name                         | Description                                                            |
| ----------------------------------- | ---------------------------------------------------------------------- |
| `Zone Name`                         | The zone domain name.                                                  |
| `Zone ID`                           | The Cloudflare-assigned unique ID for the zone (if created).           |
| `Action Performed`                  | The operation performed (e.g., `Zone Created`, `DNS Configured`, `Ruleset Enabled`, `Redirect Added`). |
| `Rollback Action`                   | The action needed to undo (e.g., `Delete Zone`, `Remove DNS Records`, `Disable Ruleset`, `Remove Redirect`). |
| `Original Zone Type`                | The zone type that was set (`Full` or `Partial`).                      |
| `Original License Type`             | The plan type that was applied (`Free`, `Pro`, etc.).                  |
| `Foundation DNS Enabled`            | Whether Foundation DNS was enabled (`True`/`False`).                   |
| `DNS Records File`                  | Path to exported DNS records (if any).                                 |
| `Managed Ruleset Enabled`           | Whether Managed Ruleset was enabled (`True`/`False`).                  |
| `Bulk Redirect List ID`             | The ID of the bulk redirect list (if redirect was added).              |
| `Bulk Redirect Item ID`             | The ID of the redirect item added to the list (for deletion).          |
| `Timestamp`                         | ISO 8601 timestamp when the operation was performed (UTC).             |
| `Additional Data`                   | Base64-encoded JSON string with any additional data needed for rollback (to avoid CSV parsing issues). |

**Important**: Each successful operation should be logged as a separate row to enable granular rollback.

---

## Logging and Error Handling

### Logging
* Log progress and status to stdout in human-readable format.
* Print DNSSEC status to console for each zone: `Zone: example.com - DNSSEC: Delegated`
* Write a detailed log file (default: `cf_zone_setup.log`) including:
  * Timestamps for all operations
  * DNSSEC query results and any DNS resolution errors
  * API request/response details
  * Error details with stack traces
  * Zone processing progress
  * Rollback file creation status
* Use appropriate log levels: `DEBUG`, `INFO`, `WARNING`, `ERROR`
* When `--dry-run` is set:
  * Prefix all logs with `[DRY RUN]`
  * Perform all validations (API token authentication, account ID verification, CSV format, file paths, bulk redirect list existence)
  * Skip all mutation operations (zone creation, DNS updates, redirect additions)
  * Do not write to rollback file

### Error Handling
* Capture and handle all exceptions from the Cloudflare SDK
* Continue processing remaining zones even if one fails
* Include detailed error messages in both the log file and output CSV
* Handle specific SDK error classes:
  * **`cloudflare.AuthenticationError`** (401): Invalid API token - fail immediately with clear message
  * **`cloudflare.PermissionDeniedError`** (403): Insufficient permissions - log and mark operation as failed
  * **`cloudflare.NotFoundError`** (404): Resource not found - log and continue
  * **`cloudflare.RateLimitError`** (429): Rate limiting - SDK retries automatically, log if persistent
  * **`cloudflare.APIConnectionError`**: Network issues - SDK retries automatically with exponential backoff
  * **`cloudflare.InternalServerError`** (>=500): Server errors - SDK retries automatically
  * **`cloudflare.APIStatusError`**: General API errors - log status code and response
  * **Zone already exists**: Check if zone exists before creation, skip with warning unless `--force` is specified
  * **Invalid DNS records**: Log error and skip the problematic record
  * **Account ID not found**: Validate account exists before processing any zones
  * **Invalid bulk redirect list UUID**: Validate format and list existence before processing
  * **DNS record file parse errors**: Catch JSON decode errors and report line/column of error
  * **CSV encoding issues**: Handle UTF-8 BOM and different line endings (CRLF, LF)
  * **Write permission errors**: Check output file paths are writable before processing zones
  * **Duplicate source URLs in redirect list**: Handle gracefully, log warning and skip duplicate

**Note**: The SDK automatically retries 2 times with exponential backoff for connection errors, 408, 409, 429, and >=500 errors.

---

## Dependencies and Requirements

### Python Version
* Python 3.8 or higher

### Required Packages
Create a `requirements.txt` file with:
```
cloudflare>=3.0.0
python-dotenv>=1.0.0
dnspython>=2.4.0
```

**Note**: 
- The SDK requires Python 3.8+ and uses httpx for HTTP requests.
- `dnspython` is used for DNS queries to check DNSSEC status.

### Installation
```bash
pip install -r requirements.txt
```

---

## API Permissions

The Cloudflare API token must have the following permissions:

| Permission Type | Permission             | Access Level |
| --------------- | ---------------------- | ------------ |
| Zone            | Zone Settings          | Edit         |
| Zone            | Zone                   | Edit         |
| Zone            | DNS                    | Edit         |
| Account         | Account Rulesets       | Edit         |
| Account         | Account Settings       | Read         |

**Note**: Use an API token (not API key). Create tokens at: https://dash.cloudflare.com/profile/api-tokens

---

## CSV Validation Rules

The script must validate the following before processing:

### Zone Name
* Must be a valid domain format (e.g., `example.com`, `sub.example.com`)
* Cannot be empty
* Must not contain spaces or invalid characters
* Must be unique across the CSV (duplicate `Zone Name` rows cause immediate validation failure)

### Zone Type
* Must be either `Full` or `Partial` (case-insensitive)
* Empty values default to `Full`
* For `Partial` zones, Cloudflare does not assign nameservers; the `Zone NS Servers` field in results must be blank

### License Type
* Must be either `Free` or `Pro` (case-insensitive)
* Empty values default to `Free`

### Boolean Fields
* `Enable Foundation DNS` and `Enable Cloudflare Managed Ruleset`
* Accept: `True`, `False`, `true`, `false`, `1`, `0`, `yes`, `no` (case-insensitive)
* Empty values default to `False`

### DNS Record Source
* Must be one of: `Cloudflare`, `Custom`, `Auto`, or a valid file path
* If file path is provided:
  * Validate that the file exists and is readable
  * If the path is relative, resolve it against the parent directory of the `--csv-file` path
  * File must be in JSON format with valid DNS record structure (see DNS Record File Format below)
* Empty values mean no DNS configuration

### DNS Record File Format
If `DNS Record Source` specifies a file path, the file must contain a JSON array of DNS record objects:

**Required fields per record:**
* `type` - DNS record type (e.g., `A`, `AAAA`, `CNAME`, `MX`, `TXT`)
* `name` - Record name (e.g., `example.com`, `www.example.com`)
* `content` - Record content/value

**Optional fields per record:**
* `ttl` - Time to live in seconds (default: 3600)
* `proxied` - Boolean, whether to proxy through Cloudflare (default: false)
* `priority` - Priority for MX records

**Example DNS record file:**
```json
[
  {
    "type": "A",
    "name": "example.com",
    "content": "192.0.2.1",
    "ttl": 3600,
    "proxied": true
  },
  {
    "type": "CNAME",
    "name": "www.example.com",
    "content": "example.com",
    "proxied": true
  },
  {
    "type": "MX",
    "name": "example.com",
    "content": "mail.example.com",
    "priority": 10
  }
]
```

### Bulk Redirect List ID
* Must be a valid UUID format if provided (e.g., `abc123e4-5678-90ab-cdef-1234567890ab`)
* References an existing bulk redirect list in the Cloudflare account
* Empty values mean no redirects configured
* Script will validate:
  * UUID format is correct
  * The list exists in the specified account
  * The account has permissions to modify the list

### CSV Header Validation
* Column names are case-insensitive (e.g., `Zone Name` matches `zone name`)
* Leading and trailing whitespace in headers is ignored
* All columns listed in the Input CSV Format section are required
* Extra columns not listed in the specification are ignored
* Missing required columns cause immediate script failure with a clear error message listing missing columns

### CSV Dialect and Encoding
* Encoding: UTF-8. Accept and transparently handle UTF-8 with BOM (strip BOM).
* Line endings: Accept LF or CRLF.
* Dialect: Auto-detect using `csv.Sniffer`. If detection fails, default to comma delimiter and `"` quotechar.
* Ignore blank lines and trim whitespace around all field values.

---

## Example Files

### Example Input CSV (`input.csv`)
```csv
Zone Name,Zone Type,License Type,Enable Foundation DNS,DNS Record Source,Enable Cloudflare Managed Ruleset,Bulk Redirect List ID
example.com,Full,Pro,True,Auto,True,abc123e4-5678-90ab-cdef-1234567890ab
test.com,Partial,Free,False,Custom,False,
another.com,,,,Cloudflare,True,abc123e4-5678-90ab-cdef-1234567890ab
newzone.com,Full,Free,False,Auto,False,
```

### Example Output CSV (`results.csv`)
```csv
Zone Name,DNSSEC Status,Zone Status,Zone ID,Zone Type,Zone License,Zone NS Servers,Export of DNS Records,Cloudflare Managed Ruleset Status,Bulk Redirect Status,Bulk Redirect List ID,Success,Outcome,Error
example.com,Delegated,active,abc123def456,Full,Pro,"ns1.cloudflare.com,ns2.cloudflare.com",example_com_dns.json,Enabled,Applied,abc123e4-5678-90ab-cdef-1234567890ab,True,success,
test.com,Disabled,pending,def789ghi012,Partial,Free,,,Not Enabled,Not Applied,,True,success,
newzone.com,Not Resolved,active,ghi345jkl678,Full,Free,"ns5.cloudflare.com,ns6.cloudflare.com",,,,,True,success,
another.com,Unknown,error,,,,,,,,,False,failed,"Invalid API response: Zone already exists"
```

### Example Rollback CSV (`rollback.csv`)
```csv
Zone Name,Zone ID,Action Performed,Rollback Action,Original Zone Type,Original License Type,Foundation DNS Enabled,DNS Records File,Managed Ruleset Enabled,Bulk Redirect List ID,Bulk Redirect Item ID,Timestamp,Additional Data
example.com,abc123def456,Zone Created,Delete Zone,Full,Pro,True,example_com_dns.json,True,abc123e4-5678-90ab-cdef-1234567890ab,redirect-item-789,2025-11-11T15:30:45Z,"{""account_id"": ""acc123""}"
example.com,abc123def456,Redirect Added,Remove Redirect,,,,,,abc123e4-5678-90ab-cdef-1234567890ab,redirect-item-789,2025-11-11T15:30:46Z,"{""source_url"": ""example.com""}"
test.com,def789ghi012,Zone Created,Delete Zone,Partial,Free,False,,False,,,2025-11-11T15:30:47Z,"{""account_id"": ""acc123""}"
```

---

## Recommended Code Structure

```
cf_zone_setup.py
│
├── main()
│   ├── parse_arguments()
│   ├── validate_csv_input()
│   ├── initialize_cloudflare_client(api_token)
│   ├── process_zones(csv_data, cf_client, dry_run)
│   ├── write_results(output_file, results)
│   └── handle_exceptions()
│
├── helpers/
│   ├── zones.py         # Functions to create and configure zones
│   ├── dns_records.py   # Functions for DNS import/export logic
│   ├── rulesets.py      # Enable/disable managed rulesets
│   ├── redirects.py     # Apply bulk redirects
│   ├── csv_utils.py     # CSV read/write utilities
│   ├── logger.py        # Logger setup and formatting
│   ├── constants.py     # Hardcoded constants (redirect settings)
│   ├── rollback.py      # Rollback file writing utilities
│   └── dns_utils.py     # DNS query utilities (DNSSEC checking)
│
└── tests/
    ├── test_zones.py
    ├── test_csv_utils.py
    ├── test_redirects.py
    └── test_end_to_end.py
```

### Core Functions
| Function                                               | Purpose                                                     |
| ------------------------------------------------------ | ----------------------------------------------------------- |
| `parse_arguments()`                                    | Handles command-line argument parsing using `argparse`. Merges with environment variables. |
| `validate_csv_input()`                                 | Ensures required columns exist and values are valid.        |
| `validate_account_id(cf_client, account_id)`           | Verifies the account ID exists and is accessible.           |
| `initialize_cloudflare_client()`                       | Creates and returns an authenticated Cloudflare SDK client. |
| `check_zone_exists(cf_client, account_id, zone_name)`  | Checks if a zone already exists in the account.             |
| `check_dnssec_status(zone_name)`                       | Queries DNS to check if DNSSEC is enabled for the zone.     |
| `create_zone(cf_client, zone_name, zone_type)`         | Creates a zone and returns the API response.                |
| `apply_zone_settings(cf_client, zone_id, settings)`    | Applies Foundation DNS, license, and other properties.      |
| `configure_dns_records(cf_client, zone_id, source)`    | Imports or discovers DNS records per input.                 |
| `configure_ruleset(cf_client, zone_id, enable)`        | Enables or disables Managed Ruleset.                        |
| `configure_bulk_redirect(cf_client, zone_name, list_id)` | Adds the zone to the bulk redirect list with hardcoded settings. |
| `write_results()`                                      | Writes a list of results to the output CSV.                 |
| `write_rollback_data()`                                | Writes rollback information to the rollback CSV.            |
| `log_status()`                                         | Logs human-readable status messages.                        |

---

## Best Practices and Implementation Notes

### Code Quality
* Use type hints for all function parameters and return values
* Follow PEP 8 style guidelines
* Add docstrings to all functions and classes
* Keep functions focused and under 50 lines when possible

### API Integration
* Use modern SDK initialization:
  ```python
  from cloudflare import Cloudflare
  client = Cloudflare(api_token=api_token)
  ```
* Validate API token and account ID before processing zones:
  ```python
  # Test API token and account access
  try:
      account = client.accounts.get(account_id=account_id)
  except cloudflare.AuthenticationError:
      print("ERROR: Invalid API token")
      sys.exit(1)
  except cloudflare.NotFoundError:
      print(f"ERROR: Account ID {account_id} not found or not accessible")
      sys.exit(1)
  ```
* The SDK has built-in retry logic (2 retries with exponential backoff)
* Configure retries if needed: `client = Cloudflare(api_token=token, max_retries=3)`
* Default timeout is 60 seconds; adjust if needed: `client = Cloudflare(api_token=token, timeout=30.0)`
* Cache zone lookups to minimize API calls
* Check if zone exists before creation:
  ```python
  # List zones in account filtered by name
  zones = client.zones.list(account={"id": account_id}, name=zone_name)
  zone_exists = len(zones.result) > 0
  ```
* Zone creation syntax:
  ```python
  zone = client.zones.create(
      account={"id": account_id},
      name="example.com",
      type="full"  # or "partial"
  )
  ```
* Foundation DNS configuration:
  ```python
  # Enable Foundation DNS (if supported by account)
  client.zones.settings.edit(
      zone_id=zone_id,
      setting="foundation_dns",
      value="on"  # or "off"
  )
  ```
* Bulk redirect list item creation:
  ```python
  # Add redirect to bulk redirect list
  response = client.rules.lists.items.create(
      account_id=account_id,
      list_id=bulk_redirect_list_id,
      body=[{
          "redirect": {
              "source_url": zone_name,
              "target_url": "https://www.transmedics.com/",
              "status_code": 301,
              "preserve_query_string": False,
              "include_subdomains": False,
              "subpath_matching": True,
              "preserve_path_suffix": False
          }
      }]
  )
  # Capture response.result[0].id for rollback
  ```
* Response objects are Pydantic models with `.to_dict()` and `.to_json()` methods

### Data Processing
* Use `csv.DictReader` and `csv.DictWriter` for CSV operations
* Strip whitespace from all CSV values
* Normalize boolean and enum values (case-insensitive)
* Validate all input data before making API calls
* Write to rollback file after each successful operation (append mode)
* Use ISO 8601 format for timestamps in UTC (`datetime.datetime.utcnow().isoformat() + 'Z'`)
* For `Additional Data` column in rollback CSV:
  ```python
  import base64
  import json
  
  # Encode additional data to avoid CSV parsing issues
  additional_data = {"account_id": account_id, "custom_field": "value"}
  encoded_data = base64.b64encode(json.dumps(additional_data).encode()).decode()
  ```

### DNSSEC Checking
* Use `dnspython` library for DNS queries
* Check for DS at the parent and DNSKEY at the zone to determine DNSSEC status:
  ```python
  import dns.resolver
  import dns.dnssec
  
  def check_dnssec_status(zone_name: str) -> str:
      """Check DNSSEC status using DS at parent and DNSKEY at the zone."""
      try:
          resolver = dns.resolver.Resolver()
          resolver.timeout = 5.0  # 5 second timeout
          resolver.lifetime = 5.0

          # DS is published by the parent zone for the child zone name
          try:
              ds_answers = resolver.resolve(zone_name, 'DS')
              if ds_answers:
                  return "Delegated"
          except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
              pass  # No DS; continue to DNSKEY

          # DNSKEY is published at the zone itself
          try:
              dnskey_answers = resolver.resolve(zone_name, 'DNSKEY')
              if dnskey_answers:
                  return "Configured"
              else:
                  return "Disabled"
          except (dns.resolver.NoAnswer, dns.resolver.NoNameservers):
              return "Disabled"
          except dns.resolver.NXDOMAIN:
              return "Not Resolved"
      except dns.resolver.NXDOMAIN:
          return "Not Resolved"  # Domain doesn't exist
      except Exception:
          return "Unknown"  # DNS query failed (timeout, network error, etc.)
  ```
* Query results (standardized values):
  * **`Delegated`**: DS record present at parent
  * **`Configured`**: DNSKEY records present but no DS
  * **`Disabled`**: No DNSKEY records
  * **`Not Resolved`**: Domain does not exist (NXDOMAIN)
  * **`Unknown`**: DNS query error or timeout
* Set reasonable timeout for DNS queries (5 seconds)
* Log DNS query errors at DEBUG level (expected for new zones)

### Error Handling
* Ensure idempotency: check if zone exists before creation
* Use try-except blocks for all API calls
* Provide detailed error context in logs and output
* Never expose sensitive data (API tokens) in logs or output

### Logging
* Use Python's built-in `logging` module
* Configure both console (INFO level) and file (DEBUG level) handlers
* Include timestamps, log levels, and context in all log messages
* Log API request/response details at DEBUG level

### Testing
* Create unit tests for all helper functions
* Use mocks for Cloudflare API calls in tests
* Create integration tests with sample CSV files
* Test error scenarios (invalid input, API failures, etc.)
* Validate dry-run mode doesn't make actual API calls

### Security
* Never hardcode API tokens or account IDs
* Support reading tokens and account IDs from environment variables:
  * `CF_API_TOKEN` - Cloudflare API token
  * `CF_ACCOUNT_ID` - Cloudflare account ID
  * CLI arguments take precedence over environment variables
* Sanitize all user input before processing
* Never log or print API tokens in logs, console output, or CSV files
* Use HTTPS for all API communications (handled by SDK)
* Validate file paths to prevent directory traversal attacks

### Bulk Redirect Configuration
* Hardcoded redirect settings for all zones:
  ```python
  BULK_REDIRECT_TARGET = "https://www.transmedics.com/"
  BULK_REDIRECT_SETTINGS = {
      "status_code": 301,
      "preserve_query_string": False,
      "include_subdomains": False,
      "subpath_matching": True,
      "preserve_path_suffix": False
  }
  ```
* Each zone's name becomes the source URL in the redirect list
* Use Cloudflare API to add items to bulk redirect list:
  * Endpoint: `POST /accounts/{account_id}/rules/lists/{list_id}/items`
  * Validate list exists before adding items
  * Handle duplicate entries gracefully (skip if already exists)

---

## Performance and Rate Limiting

### Processing Strategy
* Process zones sequentially by default to ensure proper error handling and rollback tracking
* Each zone typically takes 5-10 seconds to process (including DNSSEC check, zone creation, and configuration)

### Cloudflare Rate Limits
* **Global rate limit**: ~1200 requests per 5 minutes per API token
* **Per-endpoint limits**: Vary by operation (zone creation, DNS updates, etc.)
* The SDK automatically handles rate limiting with retries and exponential backoff
* If rate limits are exceeded persistently, the script will log errors and continue with remaining zones

### Estimated Processing Times
| Operation | Estimated Time |
| --- | --- |
| DNSSEC check | 1-2 seconds |
| Zone creation | 1-2 seconds |
| Zone configuration | 1-2 seconds |
| DNS record import | 2-5 seconds (depends on record count) |
| Bulk redirect addition | 1-2 seconds |
| **Total per zone** | **5-10 seconds** |

### Performance Tips
* For large CSV files (100+ zones), expect total runtime of 10-20 minutes
* Use `--dry-run` first to validate configuration quickly
* Monitor log file for rate limit warnings
* Consider splitting very large CSV files into smaller batches

---

## Future Enhancements (Optional)

* **Async support**: Use `AsyncCloudflare` for concurrent zone processing
  ```python
  from cloudflare import AsyncCloudflare
  client = AsyncCloudflare(api_token=token)
  zone = await client.zones.create(...)
  ```
* **Concurrent processing**: Add `--concurrent` flag to process multiple zones in parallel
* Progress bar for long-running operations (e.g., using `tqdm`)
* Automated rollback script that reads the rollback CSV and reverses operations
* Rollback validation mode (dry-run for undo operations)
* Support for additional Cloudflare features (Workers, Page Rules, etc.)
* Email notifications for completed operations
* Webhook support for integration with other systems
* Leverage SDK's auto-pagination for listing large datasets
* Retry failed zones automatically with configurable retry count
* Export detailed API request/response logs for debugging

---

## Bulk Redirect List Technical Details

### Cloudflare API Integration
The script uses the Cloudflare API to add redirect rules to an existing bulk redirect list:

**API Endpoint**: `POST /accounts/{account_id}/rules/lists/{list_id}/items`

**Redirect Rule Format**:
```json
{
  "source_url": "example.com",
  "target_url": "https://www.transmedics.com/",
  "status_code": 301,
  "preserve_query_string": false,
  "include_subdomains": false,
  "subpath_matching": true,
  "preserve_path_suffix": false
}
```

### Redirect Behavior
With the hardcoded settings:
- **Status Code 301**: Permanent redirect
- **Preserve Query String = false**: Query parameters are NOT preserved
- **Include Subdomains = false**: Only exact hostname matches (not subdomains)
- **Subpath Matching = true**: Redirects apply to all paths under the domain
- **Preserve Path Suffix = false**: All requests redirect to the target URL root

**Example**: 
- `example.com/about` → `https://www.transmedics.com/` (path NOT preserved)
- `example.com/contact?id=123` → `https://www.transmedics.com/` (query string NOT preserved)
- `sub.example.com` → NOT redirected (subdomains not included)

### Important Notes
- The bulk redirect list must already exist in Cloudflare
- The script adds items to the list but does not create the list itself
- Each zone name is used as-is for the source URL
- Duplicate source URLs in the same list will cause API errors
- When adding redirects, capture the `Bulk Redirect Item ID` returned by the API for rollback purposes

---

## Rollback/Undo Operations

### Purpose
The rollback file enables customers to reverse all changes made by the script. This is critical for:
- Testing and validation
- Backing out of failed migrations
- Compliance and change management requirements

### Implementation Requirements

1. **Write Immediately**: Write each operation to the rollback file immediately after success (use append mode)
2. **Atomic Operations**: Ensure rollback file writes don't block main operations
3. **Granular Tracking**: Track each distinct operation as a separate row
4. **API Response Data**: Capture all IDs returned by Cloudflare API (zone ID, item ID, etc.)
5. **Error Handling**: If rollback file write fails, log error but continue processing

### Rollback Actions by Operation

| Original Action | Rollback Action | Required Data |
| --- | --- | --- |
| Zone Created | Delete Zone | Zone ID, Account ID |
| Zone Type Set | Restore Zone Type | Zone ID, Original Type |
| License Applied | Downgrade/Change License | Zone ID, Original License |
| Foundation DNS Enabled | Disable Foundation DNS | Zone ID |
| DNS Records Added | Delete DNS Records | Zone ID, Record IDs (if available) |
| Managed Ruleset Enabled | Disable Managed Ruleset | Zone ID, Ruleset ID |
| Redirect Added to List | Remove Redirect Item | List ID, Item ID |

### Rollback File Usage
The rollback CSV can be used to create a separate undo script or for manual cleanup. The file provides:
- Complete audit trail of all changes
- All necessary IDs and parameters for reversal
- Chronological order of operations
- Machine-readable format for automation