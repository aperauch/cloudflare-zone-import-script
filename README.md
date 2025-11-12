# Cloudflare Zone Automation Script

A Python 3 script that automates the creation and configuration of Cloudflare zones using the [Cloudflare Python SDK](https://github.com/cloudflare/cloudflare-python).

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Create Your CSV File

Create a file named `input.csv` with your zones:

```csv
Zone Name,Zone Type,License Type,Enable Foundation DNS,DNS Record Source,Enable Cloudflare Managed Ruleset,Bulk Redirect List ID
example.com,Full,Free,True,Auto,False,
test.com,Full,Pro,True,Auto,False,abc123e4-5678-90ab-cdef-1234567890ab
```

### 3. Run the Script

```bash
python3 cf_zone_setup.py \
  --api-token YOUR_API_TOKEN \
  --account-id YOUR_ACCOUNT_ID \
  --csv-file input.csv
```

### 4. Check Results

Review the generated files:
- `results.csv` - Summary of all operations
- `rollback.csv` - Information needed to undo changes
- `cf_zone_setup.log` - Detailed logs

### 5. Rollback (if needed)

To undo the changes:

```bash
python3 cf_zone_setup.py \
  --api-token YOUR_API_TOKEN \
  --account-id YOUR_ACCOUNT_ID \
  --rollback-file rollback.csv
```

## Features

- ✅ **Automated Zone Creation**: Create multiple Cloudflare zones from a CSV file
- ✅ **DNSSEC Status Checking**: Check DNSSEC configuration before zone creation
- ✅ **DNS Configuration**: Support for Cloudflare default, auto-discovery, and custom DNS records
- ✅ **Foundation DNS**: Enable Foundation DNS per zone
- ✅ **Managed Rulesets**: Configure Cloudflare Managed Rulesets
- ✅ **Bulk Redirects**: Automatically add zones to bulk redirect lists
- ✅ **Rollback Support**: Generate rollback CSV for undo operations
- ✅ **Dry-Run Mode**: Validate configuration without making changes
- ✅ **Force Mode**: Update existing zones
- ✅ **Detailed Logging**: Console and file logging with multiple levels

## Requirements

- Python 3.8 or higher
- Cloudflare API token with appropriate permissions
- Cloudflare account ID

## Installation

1. Clone or download this repository

2. Install required packages:
```bash
pip install -r requirements.txt
```

## API Permissions

Your Cloudflare API token must have the following permissions:

| Permission Type | Permission             | Access Level |
| --------------- | ---------------------- | ------------ |
| Zone            | Zone Settings          | Edit         |
| Zone            | Zone                   | Edit         |
| Zone            | DNS                    | Edit         |
| Account         | Account Rulesets       | Edit         |
| Account         | Account Settings       | Read         |

Create API tokens at: https://dash.cloudflare.com/profile/api-tokens

## Usage Examples

### Basic Usage

Create zones from a CSV file:

```bash
python3 cf_zone_setup.py \
  --api-token YOUR_API_TOKEN \
  --account-id YOUR_ACCOUNT_ID \
  --csv-file input.csv
```

### Using Environment Variables

Set credentials once, then run multiple times:

```bash
export CF_API_TOKEN="your_token_here"
export CF_ACCOUNT_ID="your_account_id_here"

python3 cf_zone_setup.py --csv-file input.csv
```

### Dry Run (Test Before Running)

Validate your CSV and API credentials without making any changes:

```bash
python3 cf_zone_setup.py \
  --csv-file input.csv \
  --dry-run
```

### Force Update Existing Zones

Update zones that already exist (use with caution):

```bash
python3 cf_zone_setup.py \
  --csv-file input.csv \
  --force
```

### With Custom Output Files

Specify custom output file paths:

```bash
python3 cf_zone_setup.py \
  --csv-file input.csv \
  --output-file my-results.csv \
  --rollback-file my-rollback.csv \
  --log-file my-script.log
```

## Rollback / Undo Operations

The script automatically generates a `rollback.csv` file containing all information needed to undo changes. This file tracks:

- Zones created
- DNS records imported
- Foundation DNS enabled
- Managed rulesets enabled
- Bulk redirects added

### Automated Rollback

To undo changes recorded in `rollback.csv`, use the `--rollback-file` argument:

```bash
# Rollback all changes in rollback.csv
python3 cf_zone_setup.py --rollback-file rollback.csv

# Rollback with dry-run (preview what will be undone)
python3 cf_zone_setup.py --rollback-file rollback.csv --dry-run

# Rollback only a specific zone by name
python3 cf_zone_setup.py --rollback-file rollback.csv --zone-name example.com

# Rollback only a specific zone by ID
python3 cf_zone_setup.py --rollback-file rollback.csv --zone-id abc123...
```

The rollback process will:
- Delete zones that were created
- Remove bulk redirect items that were added
- Disable Foundation DNS if it was enabled
- Disable Managed Ruleset (WAF) if it was enabled
- Remove DNS records that were imported (best-effort, based on exported file)

### Manual Rollback with API

Alternatively, you can manually undo changes using the Cloudflare API:

```bash
# Delete a zone that was created
curl -X DELETE "https://api.cloudflare.com/client/v4/zones/ZONE_ID" \
  -H "Authorization: Bearer YOUR_API_TOKEN"

# Remove a bulk redirect item
curl -X DELETE "https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/rules/lists/LIST_ID/items" \
  -H "Authorization: Bearer YOUR_API_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"items":[{"id":"ITEM_ID"}]}'
```

### Rollback CSV Columns

The rollback file contains:

| Column                    | Description                                |
| ------------------------- | ------------------------------------------ |
| `Zone Name`               | Domain name                                |
| `Zone ID`                 | Zone ID for API calls                      |
| `Action Performed`        | What was done                              |
| `Rollback Action`         | What needs to be undone                    |
| `Bulk Redirect Item ID`   | Item ID to delete from redirect list       |
| `Timestamp`               | When the action was performed (UTC)        |

## Command-Line Arguments

### Mode Selection

**The script operates in one of two modes:**
- **Run Mode**: Provide `--csv-file` to create/update zones
- **Rollback Mode**: Provide `--rollback-file` to undo changes

⚠️ **Important**: `--csv-file` and `--rollback-file` are mutually exclusive. You cannot use both at the same time.

### Common Arguments

| Argument          | Required | Description                                                      |
| ----------------- | -------- | ---------------------------------------------------------------- |
| `--api-token`     | Yes*     | Cloudflare API token (or set `CF_API_TOKEN` env var)            |
| `--account-id`    | Yes*     | Cloudflare account ID (or set `CF_ACCOUNT_ID` env var)          |
| `--log-file`      | No       | Path to log file (default: `cf_zone_setup.log`)                  |
| `--dry-run`       | No       | Simulate operations without making actual API calls              |

*Can be provided via environment variables

### Run Mode Arguments

| Argument          | Required | Description                                                      |
| ----------------- | -------- | ---------------------------------------------------------------- |
| `--csv-file`      | Yes      | Path to input CSV file                                           |
| `--output-file`   | No       | Path to output CSV file (default: `results.csv`)                 |
| `--rollback-file` | No       | Path to rollback CSV file (default: `rollback.csv`)              |
| `--force`         | No       | Allow updates to existing zones                                  |

### Rollback Mode Arguments

| Argument          | Required | Description                                                      |
| ----------------- | -------- | ---------------------------------------------------------------- |
| `--rollback-file` | Yes      | Path to rollback CSV file to undo changes                        |
| `--zone-name`     | No       | Rollback only this zone name                                     |
| `--zone-id`       | No       | Rollback only this zone ID                                       |

## Input CSV Format

The input CSV must include the following columns:

| Column Name                         | Required | Valid Values                           | Default |
| ----------------------------------- | -------- | -------------------------------------- | ------- |
| `Zone Name`                         | Yes      | Valid domain name                      | -       |
| `Zone Type`                         | No       | `Full`, `Partial`                      | `Full`  |
| `License Type`                      | No       | `Free`, `Pro`, `Enterprise` (or `Ent`) | `Free`  |
| `Enable Foundation DNS`             | No       | `True`, `False`, `yes`, `no`, `1`, `0` | `False` |
| `DNS Record Source`                 | No       | `Cloudflare`, `Custom`, `Auto`, file path | -    |
| `Enable Cloudflare Managed Ruleset` | No       | `True`, `False`, `yes`, `no`, `1`, `0` | `False` |
| `Bulk Redirect List ID`             | No       | UUID of existing redirect list (with or without hyphens) | -       |

### Example Input CSV

```csv
Zone Name,Zone Type,License Type,Enable Foundation DNS,DNS Record Source,Enable Cloudflare Managed Ruleset,Bulk Redirect List ID
example.com,Full,Pro,True,Auto,True,abc123e4-5678-90ab-cdef-1234567890ab
test.com,Partial,Free,False,Custom,False,
enterprise.com,Full,Enterprise,True,Auto,True,abc123e4-5678-90ab-cdef-1234567890ab
another.com,,,,Cloudflare,True,abc123e4-5678-90ab-cdef-1234567890ab
newzone.com,Full,Free,False,dns_records.json,False,
```

## DNS Record Source Options

### Cloudflare
Use Cloudflare's default DNS setup (basic records created automatically).

### Custom
Skip automatic DNS configuration. Manage DNS records manually.

### Auto
Use Cloudflare's DNS auto-discovery feature to scan existing DNS records.

### File Path
Import DNS records from a JSON file. The file must contain an array of DNS record objects:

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

**Required fields per record:**
- `type` - DNS record type (A, AAAA, CNAME, MX, TXT, etc.)
- `name` - Record name
- `content` - Record value

**Optional fields:**
- `ttl` - Time to live in seconds (default: 3600)
- `proxied` - Proxy through Cloudflare (default: false)
- `priority` - Priority for MX records

## Output Files

### Results CSV

Contains the outcome of processing each zone:

| Column Name                         | Description                                    |
| ----------------------------------- | ---------------------------------------------- |
| `Zone Name`                         | Zone domain name                               |
| `DNSSEC Status`                     | DNSSEC status before zone creation             |
| `Zone Status`                       | Cloudflare zone status (active, pending, etc.) |
| `Zone ID`                           | Cloudflare zone ID                             |
| `Zone Type`                         | Zone type (Full or Partial)                    |
| `Zone License`                      | Applied plan (Free, Pro, Enterprise, etc.)     |
| `Zone NS Servers`                   | Assigned nameservers (comma-separated)         |
| `DNS Records Imported`              | Number of DNS records imported                 |
| `Export of DNS Records`             | Path to exported DNS records (if any)          |
| `Cloudflare Managed Ruleset Status` | Whether managed ruleset was enabled            |
| `Bulk Redirect Status`              | Applied or Not Applied                         |
| `Bulk Redirect List ID`             | ID of the redirect list used                   |
| `Error`                             | Error message (if any)                         |

### Console Output Summary

After each zone is processed, the script displays a comprehensive summary:

```
======================================================================
example.com - CONFIGURATION SUMMARY
======================================================================
Zone Created: True
Zone Type: full
Zone Plan: Enterprise Website
NS Servers: blue.foundationdns.com, blue.foundationdns.net, blue.foundationdns.org
Number of Imported DNS Records: 3
Imported DNS Records:
  - A example.com -> 192.0.2.1
  - A www.example.com -> 192.0.2.1
  - CNAME mail.example.com -> mail.provider.com
Number of Rejected NS Records: 2
Rejected NS Records:
  - NS example.com -> ns1.oldprovider.com
  - NS example.com -> ns2.oldprovider.com
Cloudflare Managed Ruleset Enabled: False
Added to Bulk Redirect: True
======================================================================
```

## Bulk Redirect Configuration

When a `Bulk Redirect List ID` is provided, the zone is automatically added to that redirect list with these hardcoded settings:

- **Target URL**: `https://www.transmedics.com/`
- **Status Code**: `301` (Permanent redirect)
- **Preserve Query String**: `false`
- **Include Subdomains**: `true`
- **Subpath Matching**: `true`
- **Preserve Path Suffix**: `false`

**Example behavior:**
- `example.com/about` → `https://www.transmedics.com/` (path NOT preserved)
- `example.com/contact?id=123` → `https://www.transmedics.com/` (query string NOT preserved)
- `sub.example.com` → `https://www.transmedics.com/` (subdomains ARE included)

## DNSSEC Status Values

The script checks DNSSEC configuration before creating zones:

| Status          | Meaning                                      |
| --------------- | -------------------------------------------- |
| `Delegated`     | DS record present at parent zone             |
| `Configured`    | DNSKEY records present but no DS             |
| `Disabled`      | No DNSKEY records found                      |
| `Not Resolved`  | Domain does not exist (NXDOMAIN)             |
| `Unknown`       | DNS query error or timeout                   |

## Error Handling

The script handles various error scenarios:

- **Authentication Errors (401)**: Invalid API token - processing stops immediately
- **Permission Errors (403)**: Insufficient permissions - zone is skipped, processing continues
- **Not Found Errors (404)**: Resource not found - zone is skipped, processing continues
- **Rate Limit Errors (429)**: SDK automatically retries with exponential backoff
- **Zone Already Exists**: Skipped by default, updated with `--force` flag
- **Network Errors**: SDK automatically retries with exponential backoff
- **Invalid CSV Data**: Validation error displayed, script exits before processing

## Logging

The script creates two types of logs:

1. **Console Output** (INFO level): Human-readable progress messages
2. **Log File** (DEBUG level): Detailed operation logs including API calls

Log files include:
- Timestamps for all operations
- DNSSEC query results
- API request/response details
- Error messages with stack traces
- Zone processing progress

## Dry-Run Mode

Use `--dry-run` to validate configuration without making changes:

```bash
python3 cf_zone_setup.py --csv-file input.csv --dry-run
```

In dry-run mode:
- ✅ All validations are performed (API token, account ID, CSV format, file paths)
- ✅ Bulk redirect lists are validated
- ❌ No zones are created or modified
- ❌ No DNS records are added
- ❌ No redirects are configured
- ❌ Rollback file is not written

All log messages are prefixed with `[DRY RUN]`.

## Performance

Typical processing times per zone: **5-10 seconds**

| Operation                | Time        |
| ------------------------ | ----------- |
| DNSSEC check             | 1-2 seconds |
| Zone creation            | 1-2 seconds |
| Zone configuration       | 1-2 seconds |
| DNS record import        | 2-5 seconds |
| Bulk redirect addition   | 1-2 seconds |

For large CSV files (100+ zones), expect total runtime of **10-20 minutes**.

**Rate Limits**: Cloudflare enforces ~1200 requests per 5 minutes. The SDK automatically handles rate limiting with retries.

## Project Structure

```
.
├── cf_zone_setup.py          # Main script
├── requirements.txt          # Python dependencies
├── helpers/
│   ├── __init__.py
│   ├── constants.py          # Hardcoded constants
│   ├── logger.py             # Logging setup
│   ├── dns_utils.py          # DNSSEC checking
│   ├── csv_utils.py          # CSV reading/writing
│   ├── zones.py              # Zone creation/configuration
│   ├── dns_records.py        # DNS record management
│   ├── rulesets.py           # Managed ruleset configuration
│   ├── redirects.py          # Bulk redirect management
│   └── rollback.py           # Rollback file utilities
└── README.md                 # This file
```

## Known Issues

### Enable Cloudflare Managed Ruleset

⚠️ **The "Enable Cloudflare Managed Ruleset" option currently requires fixing.**

While the script attempts to enable the Cloudflare Managed Ruleset when specified in the CSV, this feature may not work correctly. The verification step will show whether the ruleset was successfully enabled.

**Workaround**: Enable the Cloudflare Managed Ruleset manually via:
1. Cloudflare Dashboard → Security → WAF → Managed Rulesets
2. Or use the Cloudflare API directly

## Troubleshooting

### "Authentication failed - Invalid API token"
- Verify your API token is correct
- Ensure the token has not expired
- Check that the token has required permissions

### "Account ID not found or not accessible"
- Verify the account ID is correct
- Ensure your API token has access to this account

### "Zone already exists"
- Use `--force` flag to update existing zones
- Or remove the zone name from your CSV if you don't want to update it

### "Bulk redirect list not found"
- Verify the list ID is correct (must be a valid UUID)
- Ensure the list exists in your Cloudflare account
- Check that your API token has permissions to access the list

### DNS import fails
- Verify the JSON file format is correct
- Check that all required fields are present (type, name, content)
- Ensure file path is correct (use absolute paths or paths relative to CSV file)

## Security Notes

- ⚠️ Never commit API tokens to version control
- ⚠️ Use environment variables or `.env` files for sensitive data
- ⚠️ Ensure `.env` is in your `.gitignore`
- ✅ API tokens are never logged to console or files
- ✅ All API communication uses HTTPS

## Support

For issues with the Cloudflare API or SDK, refer to:
- [Cloudflare API Documentation](https://developers.cloudflare.com/api/)
- [Cloudflare Python SDK](https://github.com/cloudflare/cloudflare-python)

## License

This script is provided as-is without warranty. Use at your own risk.
