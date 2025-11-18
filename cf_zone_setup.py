#!/usr/bin/env python3
"""
Cloudflare Zone Automation Script

This script automates the creation and configuration of Cloudflare zones
using the Cloudflare Python SDK. It reads zone configuration from a CSV file,
performs necessary operations, and outputs results in CSV format.
"""

import sys
import os
import argparse
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
import cloudflare
from cloudflare import Cloudflare

# Import helper modules
from helpers.constants import (
    DEFAULT_OUTPUT_FILE,
    DEFAULT_ROLLBACK_FILE,
    DEFAULT_LOG_FILE,
    OUTCOME_SUCCESS,
    OUTCOME_FAILED,
    OUTCOME_SKIPPED
)
from helpers.logger import setup_logger, log_dnssec_status, log_error
from helpers.csv_utils import (
    read_csv_file,
    validate_csv_row,
    write_results_csv
)
from helpers.dns_utils import check_dnssec_status
from helpers.rollback import RollbackWriter, execute_rollback, archive_and_clear_rollback_file
from helpers.zones import (
    validate_account_id,
    check_zone_exists,
    create_zone,
    get_zone_details,
    update_zone_plan,
    configure_foundation_dns,
    get_zone_nameservers
)
from helpers.dns_records import configure_dns_records, export_dns_records
from helpers.rulesets import configure_managed_ruleset, get_managed_ruleset_status
from helpers.redirects import (
    validate_redirect_list,
    configure_bulk_redirect,
    verify_redirect_added,
    get_redirect_status
)


def parse_arguments() -> argparse.Namespace:
    """
    Parse command-line arguments.
    
    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="Automate Cloudflare zone creation and configuration",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--api-token",
        type=str,
        help="Cloudflare API token (or set CF_API_TOKEN environment variable)"
    )
    
    parser.add_argument(
        "--account-id",
        type=str,
        help="Cloudflare account ID (or set CF_ACCOUNT_ID environment variable)"
    )
    
    parser.add_argument(
        "--import-file",
        type=str,
        required=False,
        help="Path to input CSV file with zone configuration (required for run mode)"
    )
    
    parser.add_argument(
        "--output-file",
        type=str,
        default=DEFAULT_OUTPUT_FILE,
        help=f"Path to output results CSV file (default: {DEFAULT_OUTPUT_FILE})"
    )
    
    parser.add_argument(
        "--rollback-file",
        type=str,
        help="Path to rollback CSV file to undo changes (triggers rollback mode if --import-file not provided)"
    )
    
    parser.add_argument(
        "--zone-name",
        type=str,
        help="(Rollback mode only) Rollback only this zone name",
        default=None
    )
    
    parser.add_argument(
        "--zone-id",
        type=str,
        help="(Rollback mode only) Rollback only this zone ID",
        default=None
    )
    
    parser.add_argument(
        "--log-file",
        type=str,
        default=DEFAULT_LOG_FILE,
        help=f"Path to log file (default: {DEFAULT_LOG_FILE})"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate operations without making actual API calls"
    )
    
    parser.add_argument(
        "--force",
        action="store_true",
        help="Allow updates to existing zones"
    )
    
    return parser.parse_args()


def resolve_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """
    Resolve API token and account ID from arguments or environment variables.
    
    Args:
        args: Parsed command-line arguments
        
    Returns:
        Tuple of (api_token, account_id)
        
    Raises:
        ValueError: If credentials are not provided
    """
    # Load environment variables from .env file in script's directory
    script_dir = Path(__file__).parent.resolve()
    env_path = script_dir / ".env"
    load_dotenv(dotenv_path=env_path)
    
    # API token: CLI argument takes precedence over env var
    api_token = args.api_token or os.getenv("CF_API_TOKEN")
    if not api_token:
        raise ValueError(
            "API token is required. Provide via --api-token argument or CF_API_TOKEN environment variable"
        )
    
    # Account ID: CLI argument takes precedence over env var
    account_id = args.account_id or os.getenv("CF_ACCOUNT_ID")
    if not account_id:
        raise ValueError(
            "Account ID is required. Provide via --account-id argument or CF_ACCOUNT_ID environment variable"
        )
    
    return api_token, account_id


def resolve_rollback_file(args: argparse.Namespace) -> str:
    """
    Resolve the rollback file path.
    
    Args:
        args: Parsed command-line arguments
        
    Returns:
        Absolute path to rollback file
    """
    if args.rollback_file:
        return str(Path(args.rollback_file).resolve())
    
    # Default: rollback.csv in the same directory as output file
    output_path = Path(args.output_file).resolve()
    rollback_path = output_path.parent / DEFAULT_ROLLBACK_FILE
    return str(rollback_path)


def initialize_cloudflare_client(api_token: str, logger: logging.Logger) -> Cloudflare:
    """
    Initialize and return Cloudflare client.
    
    Args:
        api_token: API token for authentication
        logger: Logger instance
        
    Returns:
        Cloudflare client instance
    """
    logger.info("Initializing Cloudflare client")
    
    try:
        client = Cloudflare(
            api_token=api_token,
            max_retries=3,
            timeout=60.0
        )
        logger.debug("Cloudflare client initialized successfully")
        return client
    except Exception as e:
        logger.error(f"Failed to initialize Cloudflare client: {str(e)}")
        raise


def validate_bulk_redirect_lists(
    client: Cloudflare,
    account_id: str,
    rows: List[Dict[str, Any]],
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Validate all bulk redirect list IDs in the CSV.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        rows: List of validated CSV rows
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        True if all valid, False otherwise
    """
    # Collect unique list IDs
    list_ids = set()
    for row in rows:
        if row.get("redirect_list_id"):
            list_ids.add(row["redirect_list_id"])
    
    if not list_ids:
        logger.debug("No bulk redirect lists to validate")
        return True
    
    logger.info(f"Validating {len(list_ids)} bulk redirect list(s)")
    
    all_valid = True
    for list_id in list_ids:
        if not dry_run:
            if not validate_redirect_list(client, account_id, list_id, logger):
                logger.error(f"Invalid bulk redirect list ID: {list_id}")
                all_valid = False
        else:
            logger.info(f"[DRY RUN] Would validate bulk redirect list: {list_id}")
    
    return all_valid


def print_zone_summary(zone_summary: Dict[str, Any], logger: logging.Logger) -> None:
    """
    Print comprehensive zone configuration summary.
    
    Args:
        zone_summary: Dictionary containing zone summary data
        logger: Logger instance
    """
    logger.info(f"\n{'='*70}")
    logger.info(f"{zone_summary['zone_name']} - CONFIGURATION SUMMARY")
    logger.info(f"{'='*70}")
    logger.info(f"Zone Created: {zone_summary['zone_created']}")
    logger.info(f"Zone Type: {zone_summary['zone_type']}")
    logger.info(f"Zone Plan: {zone_summary['zone_plan']}")
    logger.info(f"NS Servers: {', '.join(zone_summary['ns_servers'])}")
    logger.info(f"Number of Imported DNS Records: {zone_summary['dns_imported_count']}")
    
    if zone_summary.get('dns_imported_records'):
        logger.info("Imported DNS Records:")
        for record in zone_summary['dns_imported_records']:
            logger.info(f"  - {record}")
    
    logger.info(f"Number of Rejected NS Records: {zone_summary['dns_rejected_count']}")
    
    if zone_summary.get('dns_rejected_records'):
        logger.info("Rejected NS Records:")
        for record in zone_summary['dns_rejected_records']:
            logger.info(f"  - {record}")
    
    logger.info(f"Cloudflare Managed Ruleset Enabled: {zone_summary['managed_ruleset_enabled']}")
    logger.info(f"Added to Bulk Redirect: {zone_summary['bulk_redirect_added']}")
    logger.info(f"{'='*70}\n")


def process_zone(
    client: Cloudflare,
    account_id: str,
    row: Dict[str, Any],
    rollback_writer: RollbackWriter,
    logger: logging.Logger,
    dry_run: bool = False,
    force: bool = False
) -> Dict[str, Any]:
    """
    Process a single zone from the CSV.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        row: Validated CSV row data
        rollback_writer: Rollback writer instance
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        force: Whether to allow updates to existing zones
        
    Returns:
        Result dictionary for the zone
    """
    zone_name = row["zone_name"]
    zone_type = row["zone_type"]
    license_type = row["license_type"]
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Processing zone: {zone_name}")
    logger.info(f"{'='*60}")
    
    result = {
        "Zone Name": zone_name,
        "DNSSEC Status": "",
        "Zone Status": "",
        "Zone ID": "",
        "Zone Type": zone_type,
        "Zone License": "",
        "Zone NS Servers": "",
        "DNS Records Imported": "0",
        "DNS Records Proxied": "0",
        "Proxy Enabled Records": "",
        "Export of DNS Records": "",
        "Cloudflare Managed Ruleset Status": "Not Enabled",
        "Bulk Redirect Status": "Not Applied",
        "Bulk Redirect List ID": row.get("redirect_list_id") or "",
        "Success": False,
        "Outcome": OUTCOME_FAILED,
        "Error": ""
    }
    
    try:
        # Step 1: Check DNSSEC status
        logger.info("Step 1/8: Checking DNSSEC status")
        dnssec_status = check_dnssec_status(zone_name, logger)
        result["DNSSEC Status"] = dnssec_status
        log_dnssec_status(logger, zone_name, dnssec_status)
        
        # Step 2: Check if zone exists
        logger.info("Step 2/8: Checking if zone exists")
        existing_zone = check_zone_exists(client, account_id, zone_name, logger)
        
        if existing_zone and not force:
            logger.warning(f"Zone already exists: {zone_name}. Use --force to update existing zones.")
            result["Zone ID"] = existing_zone["id"]
            result["Zone Status"] = existing_zone["status"]
            result["Zone Type"] = existing_zone["type"]
            result["Zone NS Servers"] = get_zone_nameservers(existing_zone)
            result["Outcome"] = OUTCOME_SKIPPED
            result["Error"] = "Zone already exists (use --force to update)"
            return result
        
        # Step 3: Create or update zone
        zone_created_now = False
        if existing_zone and force:
            logger.info(f"Step 3/8: Updating existing zone (--force enabled)")
            zone_data = existing_zone
        else:
            logger.info("Step 3/8: Creating new zone")
            zone_data = create_zone(client, account_id, zone_name, zone_type, logger, dry_run)
            
            if not zone_data:
                raise Exception("Zone creation failed")
            
            zone_created_now = True
        
        # Write rollback entry for zone (both new and force-updated zones)
        # This allows rollback to delete zones even when updated with --force
        if zone_created_now or (existing_zone and force):
            rollback_writer.write_zone_created(
                zone_name=zone_name,
                zone_id=zone_data["id"],
                zone_type=zone_data.get("type", zone_type),
                license_type=license_type,
                account_id=account_id
            )
        
        zone_id = zone_data["id"]
        result["Zone ID"] = zone_id
        result["Zone Status"] = zone_data["status"]
        result["Zone NS Servers"] = get_zone_nameservers(zone_data)
        
        # Display nameservers with registrar update reminder
        if result["Zone NS Servers"]:
            ns_list = result["Zone NS Servers"].split(",")
            logger.info(f"\n{'='*60}")
            logger.info(f"CLOUDFLARE NAMESERVERS FOR {zone_name}")
            logger.info(f"{'='*60}")
            for ns in ns_list:
                logger.info(f"  • {ns}")
            logger.info(f"{'='*60}")
            logger.warning(f"⚠️  IMPORTANT: Update your DNS registrar to use these nameservers!")
            logger.warning(f"   The zone will not be active until NS records are changed at your registrar.")
            logger.info(f"{'='*60}\n")
        
        # Step 4: Update zone plan/license
        logger.info("Step 4/8: Configuring zone license")
        plan_updated = update_zone_plan(client, zone_id, zone_name, license_type, logger, dry_run)
        
        if plan_updated:
            result["Zone License"] = license_type
        else:
            # If plan update failed for non-free plans and --force not used, stop processing
            if license_type.lower() not in ["free"] and not force:
                error_msg = f"Failed to update zone plan to '{license_type}'. Use --force to continue despite plan update failures."
                logger.error(error_msg)
                result["Zone License"] = "Free"
                result["Error"] = error_msg
                result["Outcome"] = OUTCOME_FAILED
                raise Exception(error_msg)
            result["Zone License"] = "Free"  # Default
        
        # Step 5: Configure Foundation DNS
        logger.info("Step 5/8: Configuring Foundation DNS")
        if row.get("foundation_dns"):
            if configure_foundation_dns(client, zone_id, zone_name, True, logger, dry_run):
                rollback_writer.write_foundation_dns_enabled(zone_name, zone_id)
        
        # Step 6: Configure DNS records
        logger.info("Step 6/8: Configuring DNS records")
        dns_configured, dns_file, dns_summary = configure_dns_records(
            client,
            zone_id,
            zone_name,
            row.get("dns_source", ""),
            row.get("dns_source_file"),
            logger,
            dry_run
        )
        
        if dns_configured:
            result["Export of DNS Records"] = dns_file or ""
            if dns_summary and dns_summary.get("imported_count"):
                result["DNS Records Imported"] = str(dns_summary["imported_count"])
                logger.info(f"✓ DNS Records: {dns_summary['imported_count']} imported, {dns_summary.get('rejected_count', 0)} rejected")
                
                # Process proxy information if available
                if dns_summary.get("proxy_summary"):
                    proxy_summary = dns_summary["proxy_summary"]
                    total_proxied = proxy_summary.get("total_proxied", 0)
                    proxied_records = proxy_summary.get("proxied_records", [])
                    
                    result["DNS Records Proxied"] = str(total_proxied)
                    
                    # Format proxied records list for CSV
                    if proxied_records:
                        proxy_list = []
                        for rec in proxied_records:
                            action_str = "✓" if rec.get("action") == "enabled_proxy" else "✓ (was)"
                            proxy_list.append(f"{action_str} {rec['type']} {rec['name']}")
                        result["Proxy Enabled Records"] = "; ".join(proxy_list[:10])  # Limit to first 10
                        if len(proxied_records) > 10:
                            result["Proxy Enabled Records"] += f"; ... and {len(proxied_records) - 10} more"
                    
                    # Log proxy details to console and log file
                    logger.info(f"")
                    logger.info(f"{'='*60}")
                    logger.info(f"DNS PROXY SUMMARY FOR {zone_name}")
                    logger.info(f"{'='*60}")
                    logger.info(f"Total records with proxy enabled: {total_proxied}")
                    
                    if proxied_records:
                        logger.info(f"\nProxied records:")
                        for rec in proxied_records:
                            action = "Enabled proxy" if rec.get("action") == "enabled_proxy" else "Already proxied"
                            logger.info(f"  ✓ {rec['type']:6} {rec['name']:30} -> {rec['content']:20} ({action})")
                    
                    non_proxied = proxy_summary.get("non_proxied_records", [])
                    if non_proxied:
                        logger.info(f"\nNon-proxyable records (MX, TXT, NS, etc.): {len(non_proxied)}")
                        for rec in non_proxied[:5]:  # Show first 5
                            logger.info(f"  ○ {rec['type']:6} {rec['name']:30} -> {rec['content']:20}")
                        if len(non_proxied) > 5:
                            logger.info(f"  ... and {len(non_proxied) - 5} more non-proxyable records")
                    
                    errors = proxy_summary.get("errors", [])
                    if errors:
                        logger.warning(f"\nProxy errors: {len(errors)}")
                        for err in errors:
                            logger.warning(f"  ✗ {err.get('type', 'Unknown')} {err.get('name', 'Unknown')} - {err.get('error', 'Unknown error')}")
                    
                    logger.info(f"{'='*60}\n")
            
            rollback_writer.write_dns_configured(zone_name, zone_id, dns_file)
        
        # Step 7: Configure Managed Ruleset
        logger.info("Step 7/8: Configuring Managed Ruleset")
        if row.get("managed_ruleset"):
            if configure_managed_ruleset(client, zone_id, zone_name, True, logger, dry_run):
                result["Cloudflare Managed Ruleset Status"] = "Enabled"
                rollback_writer.write_ruleset_enabled(zone_name, zone_id)
        
        # Step 8: Configure Bulk Redirect
        logger.info("Step 8/8: Configuring Bulk Redirect")
        redirect_item_id = None
        if row.get("redirect_list_id"):
            redirect_item_id = configure_bulk_redirect(
                client,
                account_id,
                zone_name,
                row["redirect_list_id"],
                logger,
                dry_run
            )
        
        # Verification: Fetch zone details to confirm configuration
        logger.info("\nVerifying zone configuration...")
        verified_zone = get_zone_details(client, zone_id, logger)
        
        # Verification: Check Managed Ruleset status
        managed_ruleset_verified = False
        if row.get("managed_ruleset"):
            try:
                ruleset_status = get_managed_ruleset_status(client, zone_id, zone_name, logger)
                managed_ruleset_verified = (ruleset_status == "on")
            except:
                pass
        # Reflect actual status in results CSV
        result["Cloudflare Managed Ruleset Status"] = "Enabled" if managed_ruleset_verified else "Not Enabled"
        
        # Verification: Check Bulk Redirect status
        bulk_redirect_verified = False
        if row.get("redirect_list_id"):
            # Give the API a moment to propagate the redirect
            import time
            time.sleep(2)
            bulk_redirect_verified = verify_redirect_added(
                client,
                account_id,
                row["redirect_list_id"],
                zone_name,
                logger
            )
            # Set the status based on actual verification
            result["Bulk Redirect Status"] = "Applied" if bulk_redirect_verified else "Not Applied"
            
            # Write rollback entry based on verification (not just item_id)
            # remove_redirect() can look up items by zone_name if item_id is empty
            if bulk_redirect_verified:
                rollback_writer.write_redirect_added(
                    zone_name=zone_name,
                    zone_id=zone_id,
                    redirect_list_id=row["redirect_list_id"],
                    redirect_item_id=redirect_item_id or "",  # Empty string if None
                    source_url=zone_name
                )
        
        # Build comprehensive zone summary
        zone_summary = {
            "zone_name": zone_name,
            "zone_created": True,
            "zone_type": verified_zone.get("type", zone_type) if verified_zone else zone_type,
            "zone_plan": verified_zone.get("plan", result.get("Zone License", "Free")) if verified_zone else result.get("Zone License", "Free"),
            "ns_servers": verified_zone.get("name_servers", []) if verified_zone else result.get("Zone NS Servers", "").split(", "),
            "dns_imported_count": dns_summary.get("imported_count", 0) if dns_summary else 0,
            "dns_imported_records": dns_summary.get("records", []) if dns_summary else [],
            "dns_rejected_count": dns_summary.get("rejected_count", 0) if dns_summary else 0,
            "dns_rejected_records": dns_summary.get("rejected_records", []) if dns_summary else [],
            "managed_ruleset_enabled": managed_ruleset_verified,
            "bulk_redirect_added": bulk_redirect_verified
        }
        
        # Print comprehensive summary
        print_zone_summary(zone_summary, logger)
        
        # Success!
        result["Success"] = True
        result["Outcome"] = OUTCOME_SUCCESS
        logger.info(f"✓ Successfully processed zone: {zone_name}")
        
    except cloudflare.AuthenticationError as e:
        error_msg = "Authentication failed - Invalid API token"
        result["Error"] = error_msg
        log_error(logger, error_msg, e)
        # Authentication errors should stop processing
        raise
        
    except cloudflare.PermissionDeniedError as e:
        error_msg = f"Permission denied: {str(e)}"
        result["Error"] = error_msg
        log_error(logger, error_msg, e)
        
    except cloudflare.NotFoundError as e:
        error_msg = f"Resource not found: {str(e)}"
        result["Error"] = error_msg
        log_error(logger, error_msg, e)
        
    except cloudflare.APIStatusError as e:
        error_msg = f"API error ({e.status_code}): {e.message}"
        result["Error"] = error_msg
        log_error(logger, error_msg, e)
        
    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        result["Error"] = error_msg
        log_error(logger, error_msg, e)
    
    return result


def process_zones(
    client: Cloudflare,
    account_id: str,
    csv_file: str,
    rollback_writer: RollbackWriter,
    logger: logging.Logger,
    dry_run: bool = False,
    force: bool = False
) -> List[Dict[str, Any]]:
    """
    Process all zones from the CSV file.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        csv_file: Path to CSV file
        rollback_writer: Rollback writer instance
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        force: Whether to allow updates to existing zones
        
    Returns:
        List of result dictionaries
    """
    # Read and validate CSV
    logger.info(f"Reading CSV file: {csv_file}")
    rows = read_csv_file(csv_file, logger)
    
    if not rows:
        logger.warning("No rows found in CSV file")
        return []
    
    # Validate CSV rows
    logger.info(f"Validating {len(rows)} rows")
    csv_base_path = str(Path(csv_file).parent.resolve())
    validated_rows = []
    
    for idx, row in enumerate(rows, start=1):
        try:
            validated = validate_csv_row(row, csv_base_path, logger)
            validated_rows.append(validated)
        except ValueError as e:
            logger.error(f"Validation failed for row {idx}: {str(e)}")
            sys.exit(1)
    
    logger.info(f"Validation complete. {len(validated_rows)} rows valid")
    
    # Validate bulk redirect lists
    if not validate_bulk_redirect_lists(client, account_id, validated_rows, logger, dry_run):
        logger.error("Bulk redirect list validation failed")
        sys.exit(1)
    
    # Process each zone
    results = []
    total = len(validated_rows)
    
    logger.info(f"\nProcessing {total} zone(s)...")
    
    for idx, row in enumerate(validated_rows, start=1):
        logger.info(f"\n[Zone {idx}/{total}]")
        
        try:
            result = process_zone(client, account_id, row, rollback_writer, logger, dry_run, force)
            results.append(result)
        except cloudflare.AuthenticationError:
            # Authentication errors should stop all processing
            logger.error("Authentication failed. Stopping processing.")
            sys.exit(1)
        except KeyboardInterrupt:
            logger.warning("\nProcessing interrupted by user")
            sys.exit(1)
    
    return results


def print_summary(results: List[Dict[str, Any]], logger: logging.Logger) -> None:
    """
    Print summary of processing results.
    
    Args:
        results: List of result dictionaries
        logger: Logger instance
    """
    success_count = sum(1 for r in results if r["Outcome"] == OUTCOME_SUCCESS)
    failed_count = sum(1 for r in results if r["Outcome"] == OUTCOME_FAILED)
    skipped_count = sum(1 for r in results if r["Outcome"] == OUTCOME_SKIPPED)
    
    logger.info(f"\n{'='*60}")
    logger.info("PROCESSING SUMMARY")
    logger.info(f"{'='*60}")
    logger.info(f"Total zones:    {len(results)}")
    logger.info(f"Successful:     {success_count}")
    logger.info(f"Failed:         {failed_count}")
    logger.info(f"Skipped:        {skipped_count}")
    logger.info(f"{'='*60}\n")
    
    # Display NS records reminder for successfully created/updated zones
    zones_with_ns = []
    for r in results:
        if r["Outcome"] == OUTCOME_SUCCESS and r.get("Zone NS Servers"):
            zones_with_ns.append({
                "name": r["Zone Name"],
                "ns_servers": r["Zone NS Servers"].split(",")
            })
    
    if zones_with_ns:
        logger.info(f"\n{'='*60}")
        logger.info("⚠️  NEXT STEPS: UPDATE YOUR DNS REGISTRAR")
        logger.info(f"{'='*60}")
        logger.warning("For your zones to become active, you MUST update the nameserver")
        logger.warning("(NS) records at your domain registrar to point to Cloudflare.")
        logger.info(f"\n{'='*60}")
        
        for zone_info in zones_with_ns:
            logger.info(f"\n{zone_info['name']}:")
            logger.info(f"  Update your registrar to use these nameservers:")
            for ns in zone_info['ns_servers']:
                logger.info(f"    • {ns}")
        
        logger.info(f"\n{'='*60}")
        logger.warning("ℹ️  How to update nameservers:")
        logger.warning("   1. Log into your domain registrar (e.g., GoDaddy, Namecheap, etc.)")
        logger.warning("   2. Find the DNS/Nameserver settings for each domain")
        logger.warning("   3. Replace existing nameservers with the Cloudflare nameservers listed above")
        logger.warning("   4. Save changes (propagation may take up to 24-48 hours)")
        logger.info(f"{'='*60}\n")


def main() -> int:
    """
    Main entry point for the script.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    try:
        # Parse arguments
        args = parse_arguments()
        
        # Detect mode: rollback vs run
        is_rollback_mode = args.rollback_file and not args.import_file
        is_run_mode = args.import_file and not args.rollback_file
        
        # Validate mutual exclusivity
        if args.import_file and args.rollback_file:
            print("ERROR: Cannot specify both --import-file and --rollback-file. Use --import-file for zone creation/updates, or --rollback-file to undo changes.", file=sys.stderr)
            return 1
        
        if not args.import_file and not args.rollback_file:
            print("ERROR: Must specify either --import-file (for zone operations) or --rollback-file (for rollback operations).", file=sys.stderr)
            return 1
        
        # Resolve credentials
        api_token, account_id = resolve_credentials(args)
        
        # Setup logging
        logger = setup_logger(args.log_file, args.dry_run)
        
        # ROLLBACK MODE
        if is_rollback_mode:
            logger.info("Cloudflare Zone Automation - ROLLBACK MODE")
            logger.info(f"Rollback File: {args.rollback_file}")
            logger.info(f"Dry Run: {args.dry_run}")
            if args.zone_name:
                logger.info(f"Zone Name Filter: {args.zone_name}")
            if args.zone_id:
                logger.info(f"Zone ID Filter: {args.zone_id}")
            
            # Validate rollback file exists
            if not os.path.exists(args.rollback_file):
                logger.error(f"Rollback file not found: {args.rollback_file}")
                return 1
            
            # Initialize Cloudflare client
            client = initialize_cloudflare_client(api_token, logger)
            
            # Validate account ID
            logger.info("Validating account credentials")
            validate_account_id(client, account_id, logger)
            
            # Execute rollback
            summary = execute_rollback(
                client=client,
                account_id=account_id,
                rollback_file=args.rollback_file,
                logger=logger,
                dry_run=args.dry_run,
                zone_name_filter=args.zone_name,
                zone_id_filter=args.zone_id
            )
            
            logger.info(f"\n{'='*60}")
            logger.info("ROLLBACK SUMMARY")
            logger.info(f"{'='*60}")
            logger.info(f"Total operations: {summary['processed']}")
            logger.info(f"Successful:       {summary['succeeded']}")
            logger.info(f"Failed:           {summary['failed']}")
            logger.info(f"{'='*60}\n")
            
            if summary.get('failed', 0) > 0:
                logger.warning("Some rollback operations failed. Check logs for details.")
                return 1
            
            logger.info("Rollback complete!")
            
            # Archive and clear rollback file after successful rollback
            if summary['processed'] > 0 and not (args.zone_name or args.zone_id):
                # Only archive if we processed all entries (no filters)
                logger.info("Archiving rollback file...")
                if archive_and_clear_rollback_file(args.rollback_file, logger, args.dry_run):
                    logger.info("Rollback file archived and cleared successfully")
                else:
                    logger.warning("Failed to archive rollback file, but rollback was successful")
            elif args.zone_name or args.zone_id:
                logger.info("Rollback file not archived (partial rollback with filters)")
            
            return 0
        
        # RUN MODE (zone creation/updates)
        rollback_file = resolve_rollback_file(args)
        
        logger.info("Cloudflare Zone Automation Script")
        logger.info(f"Import File: {args.import_file}")
        logger.info(f"Output File: {args.output_file}")
        logger.info(f"Rollback File: {rollback_file}")
        logger.info(f"Dry Run: {args.dry_run}")
        logger.info(f"Force Update: {args.force}")
        
        # Validate CSV file exists
        if not os.path.exists(args.import_file):
            logger.error(f"Import file not found: {args.import_file}")
            return 1
        
        # Initialize Cloudflare client
        client = initialize_cloudflare_client(api_token, logger)
        
        # Validate account ID
        logger.info("Validating account credentials")
        validate_account_id(client, account_id, logger)
        
        # Initialize rollback writer
        rollback_writer = RollbackWriter(rollback_file, logger, args.dry_run)
        
        # Process zones
        results = process_zones(
            client,
            account_id,
            args.import_file,
            rollback_writer,
            logger,
            args.dry_run,
            args.force
        )
        
        # Write results
        logger.info(f"Writing results to: {args.output_file}")
        write_results_csv(args.output_file, results, logger)
        
        # Print summary
        print_summary(results, logger)
        
        logger.info("Processing complete!")
        
        return 0
        
    except KeyboardInterrupt:
        print("\n\nScript interrupted by user", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"ERROR: {str(e)}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"FATAL ERROR: {str(e)}", file=sys.stderr)
        if 'logger' in locals():
            log_error(logger, "Fatal error", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
