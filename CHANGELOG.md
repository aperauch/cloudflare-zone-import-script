# Changelog

## [Unreleased] - 2024-11-11

### Fixed (Critical)
- **Rollback file preservation**: Rollback file now appends entries instead of overwriting on each run
  - Previously, running the script multiple times would lose previous rollback entries
  - Now `rollback.csv` accumulates all operations across multiple runs
- **Bulk redirect rollback entries**: Rollback entries now written based on verification, not just item_id
  - Previously, if item_id couldn't be retrieved, no rollback entry was written
  - Now writes rollback entry if redirect is verified (remove_redirect can look up by zone_name)
- **Zone deletion with --force**: Zones updated with `--force` now get rollback entries
  - Previously, zones that already existed and were updated with `--force` had no "Delete Zone" entry
  - Now rollback can delete zones even when they were just updated, not newly created

## [Previous Session] - 2024-11-11

### Added
- **Automated Rollback Mode**: Use `--rollback-file` to automatically undo changes recorded in `rollback.csv`
  - Deletes zones that were created
  - Removes bulk redirect items
  - Disables Foundation DNS
  - Disables Managed Ruleset (WAF)
  - Removes DNS records (best-effort)
- **Zone-specific rollback**: `--zone-name` and `--zone-id` flags to rollback only specific zones
- **Mutual exclusivity validation**: Script now validates that `--csv-file` and `--rollback-file` are not used together
- **Managed Ruleset verification**: WAF status is now properly verified after enablement

### Changed
- **CLI simplification**: `--csv-file` is no longer required - script auto-detects mode based on arguments
  - Run mode: Provide `--csv-file` to create/update zones
  - Rollback mode: Provide `--rollback-file` to undo changes
- **Managed Ruleset status**: Now returns consistent values ("on", "off", "unknown") for proper verification
- **README documentation**: Completely updated with new rollback usage, mode selection, and examples

### Fixed
- **Managed Ruleset enablement**: WAF setting is now properly toggled and verified
- **Results CSV**: Now correctly ignores extra internal fields that should not appear in output
- **Bulk Redirect verification**: Already fixed in previous version, now with rollback support

### Technical Improvements
- Added `disable_managed_ruleset()` helper for rollback operations
- Added `disable_foundation_dns()` helper for rollback operations
- Added `remove_redirect()` helper with SDK and HTTP fallback
- Added `execute_rollback()` function to process rollback.csv
- Integrated rollback functionality into main CLI flow
- Removed redundant `rollback` subcommand dispatcher (now automatic)

## Usage Examples

### Create zones from CSV
```bash
python3 cf_zone_setup.py --csv-file input.csv
```

### Rollback all changes
```bash
python3 cf_zone_setup.py --rollback-file rollback.csv
```

### Rollback with dry-run
```bash
python3 cf_zone_setup.py --rollback-file rollback.csv --dry-run
```

### Rollback specific zone
```bash
python3 cf_zone_setup.py --rollback-file rollback.csv --zone-name example.com
```

### Error Cases
```bash
# Error: Both --csv-file and --rollback-file
python3 cf_zone_setup.py --csv-file input.csv --rollback-file rollback.csv
# ERROR: Cannot specify both --csv-file and --rollback-file

# Error: Neither --csv-file nor --rollback-file
python3 cf_zone_setup.py
# ERROR: Must specify either --csv-file (for zone operations) or --rollback-file (for rollback operations)
```
