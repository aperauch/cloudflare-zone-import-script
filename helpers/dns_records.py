"""DNS record configuration and management."""

import json
import logging
from typing import List, Dict, Any, Optional
import cloudflare
from cloudflare import Cloudflare


def configure_dns_records(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    dns_source: str,
    dns_source_file: Optional[str],
    logger: logging.Logger,
    dry_run: bool = False
) -> tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """
    Configure DNS records for a zone based on the specified source.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name (for logging)
        dns_source: DNS record source type (cloudflare, custom, auto, file)
        dns_source_file: Path to DNS records file (if dns_source is 'file')
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Tuple of (success, exported_file_path, dns_summary_dict)
        dns_summary_dict contains: {imported_count, rejected_count, records}
    """
    if not dns_source:
        logger.debug(f"No DNS configuration specified for {zone_name}")
        return False, None, None
    
    if dns_source == "custom":
        logger.info(f"DNS configuration set to 'Custom' for {zone_name}, skipping automatic configuration")
        return False, None, None
    
    if dns_source == "cloudflare":
        success, file_path = configure_dns_cloudflare(client, zone_id, zone_name, logger, dry_run)
        return success, file_path, None
    
    if dns_source == "auto":
        return configure_dns_auto(client, zone_id, zone_name, logger, dry_run)
    
    if dns_source == "file":
        success, file_path, summary = import_dns_from_file(client, zone_id, zone_name, dns_source_file, logger, dry_run)
        return success, file_path, summary
    
    logger.warning(f"Unknown DNS source type: {dns_source}")
    return False, None, None


def configure_dns_cloudflare(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> Tuple[bool, Optional[str]]:
    """
    Use Cloudflare's default DNS setup.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Tuple of (success, None)
    """
    if dry_run:
        logger.info(f"[DRY RUN] Would configure Cloudflare default DNS for: {zone_name}")
        return True, None
    
    try:
        logger.info(f"Configuring Cloudflare default DNS for: {zone_name}")
        
        # Cloudflare automatically configures basic DNS when a zone is created
        # No additional action needed
        
        logger.info(f"Cloudflare default DNS configured for: {zone_name}")
        return True, None
        
    except Exception as e:
        logger.error(f"Error configuring Cloudflare DNS for {zone_name}: {str(e)}")
        return False, None


def enable_proxy_on_records(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    logger: logging.Logger
) -> Dict[str, Any]:
    """
    Enable Cloudflare proxy on all A, AAAA, and CNAME records with smart exclusions.
    
    Exclusion rules (records that will NOT be proxied):
    - Records starting with '_' (e.g., _dmarc, _acme-challenge, _domainkey)
    - Records containing 'domain' in the name (case-insensitive)
    - Records containing 'autodiscover' (e.g., autodiscover.example.com)
    - Records containing 'mail' (e.g., mail.example.com, webmail.example.com)
    - Records containing 'ftp' (e.g., ftp.example.com)
    - Records containing 'vpn' (e.g., vpn.example.com)
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        logger: Logger instance
        
    Returns:
        Dictionary with proxy status details including:
        - proxied_records: List of records with proxy enabled
        - non_proxied_records: List of records that can't be proxied
        - errors: List of records that failed to update
    """
    proxied_records = []
    non_proxied_records = []
    errors = []
    
    try:
        # Fetch all DNS records
        logger.info(f"Fetching DNS records to enable proxy for {zone_name}")
        records = client.dns.records.list(zone_id=zone_id)
        
        for record in records:
            record_type = record.type
            record_name = record.name
            record_id = record.id
            record_content = record.content
            is_proxied = record.proxied
            
            # Only proxy A, AAAA, and CNAME records
            if record_type in ["A", "AAAA", "CNAME"]:
                # Extract the subdomain part (first label) from the record name
                name_parts = record_name.split('.')
                first_label = name_parts[0] if name_parts else ""
                record_name_lower = record_name.lower()
                
                # Check exclusion rules:
                # 1. Records starting with '_' (e.g., _dmarc, _acme-challenge)
                # 2. Records containing specific keywords that shouldn't be proxied
                excluded_keywords = ['domain', 'autodiscover', 'mail', 'ftp', 'vpn']
                
                skip_reason = None
                if first_label.startswith('_'):
                    skip_reason = "starts with '_'"
                else:
                    for keyword in excluded_keywords:
                        if keyword in record_name_lower:
                            skip_reason = f"contains '{keyword}'"
                            break
                
                if skip_reason:
                    # Skip proxy for excluded records
                    non_proxied_records.append({
                        "type": record_type,
                        "name": record_name,
                        "content": record_content,
                        "reason": skip_reason
                    })
                    logger.info(f"○ Skipped proxy ({skip_reason}): {record_type} {record_name} -> {record_content}")
                elif is_proxied:
                    # Already proxied
                    proxied_records.append({
                        "type": record_type,
                        "name": record_name,
                        "content": record_content,
                        "action": "already_proxied"
                    })
                    logger.info(f"✓ Already proxied: {record_type} {record_name} -> {record_content}")
                else:
                    # Enable proxy
                    try:
                        client.dns.records.update(
                            dns_record_id=record_id,
                            zone_id=zone_id,
                            type=record_type,
                            name=record_name,
                            content=record_content,
                            proxied=True
                        )
                        proxied_records.append({
                            "type": record_type,
                            "name": record_name,
                            "content": record_content,
                            "action": "enabled_proxy"
                        })
                        logger.info(f"✓ Enabled proxy: {record_type} {record_name} -> {record_content}")
                    except Exception as e:
                        errors.append({
                            "type": record_type,
                            "name": record_name,
                            "content": record_content,
                            "error": str(e)
                        })
                        logger.warning(f"✗ Failed to enable proxy: {record_type} {record_name} - {str(e)}")
            else:
                # Not a proxyable record type
                non_proxied_records.append({
                    "type": record_type,
                    "name": record_name,
                    "content": record_content,
                    "reason": "non_proxyable_type"
                })
                logger.debug(f"○ Skipped (non-proxyable): {record_type} {record_name} -> {record_content}")
        
        summary = {
            "proxied_records": proxied_records,
            "non_proxied_records": non_proxied_records,
            "errors": errors,
            "total_proxied": len(proxied_records),
            "total_non_proxied": len(non_proxied_records),
            "total_errors": len(errors)
        }
        
        logger.info(f"Proxy summary for {zone_name}: {len(proxied_records)} proxied, {len(non_proxied_records)} non-proxyable, {len(errors)} errors")
        return summary
        
    except Exception as e:
        logger.error(f"Error enabling proxy for {zone_name}: {str(e)}")
        return {
            "proxied_records": [],
            "non_proxied_records": [],
            "errors": [{"error": str(e)}],
            "total_proxied": 0,
            "total_non_proxied": 0,
            "total_errors": 1
        }


def configure_dns_auto(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """
    Use Cloudflare's DNS auto-discovery feature.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Tuple of (success, None, dns_summary_dict)
    """
    if dry_run:
        logger.info(f"[DRY RUN] Would run DNS auto-discovery for: {zone_name}")
        return True, None, None
    
    try:
        logger.info(f"Running DNS auto-discovery for: {zone_name}")
        
        # Three-step DNS auto-discovery process
        import httpx
        import time
        import json
        
        headers = {
            "Authorization": f"Bearer {client.api_token}",
            "Content-Type": "application/json"
        }
        
        # Step 1: Trigger asynchronous DNS scan
        logger.info(f"Step 1: Triggering DNS scan for {zone_name}")
        trigger_url = f"{client.base_url}/zones/{zone_id}/dns_records/scan/trigger"
        
        try:
            with httpx.Client() as http_client:
                trigger_response = http_client.post(trigger_url, headers=headers)
                trigger_response.raise_for_status()
            logger.info(f"DNS scan triggered successfully for {zone_name}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                logger.info(f"DNS auto-discovery not available for zone {zone_name}")
            else:
                logger.warning(f"Failed to trigger DNS scan for {zone_name}: HTTP {e.response.status_code}")
            return False, None, None
        
        # Step 2: Wait for scan to complete and get results
        logger.info(f"Step 2: Waiting for DNS scan to complete for {zone_name}")
        review_url = f"{client.base_url}/zones/{zone_id}/dns_records/scan/review"
        
        max_attempts = 5
        wait_seconds = 5
        scan_results = None
        
        for attempt in range(max_attempts):
            logger.info(f"Waiting for DNS scan to complete for {zone_name}")
            time.sleep(wait_seconds)
            
            try:
                with httpx.Client() as http_client:
                    review_response = http_client.get(review_url, headers=headers)
                    review_response.raise_for_status()
                    scan_results = review_response.json()
                    
                    if scan_results.get("success") and scan_results.get("result"):
                        logger.info(f"DNS scan completed for {zone_name}, found {len(scan_results['result'])} records")
                        break
            except httpx.HTTPStatusError as e:
                if attempt == max_attempts - 1:
                    logger.warning(f"DNS scan review failed for {zone_name}: HTTP {e.response.status_code}")
                    return False, None, None
                # Continue waiting
        
        if not scan_results or not scan_results.get("result"):
            logger.info(f"No DNS records found to import for {zone_name}")
            return False, None, None
        
        # Step 3: Accept all records except apex NS records
        logger.info(f"Step 3: Accepting DNS records for {zone_name}")
        
        accepts = []
        rejects = []
        accepted_records_summary = []
        rejected_records_summary = []
        
        for record in scan_results["result"]:
            record_id = record.get("id")
            record_type = record.get("type")
            record_name = record.get("name")
            record_content = record.get("content")
            
            # Reject ONLY apex NS records (NS records where name exactly matches zone)
            # Subdomain NS records should be accepted
            if record_type == "NS" and record_name == zone_name:
                rejects.append({"id": record_id})
                rejected_records_summary.append(f"{record_type} {record_name} -> {record_content}")
                logger.info(f"Rejecting apex NS record: {record_name} -> {record_content}")
            else:
                accepts.append({"id": record_id})
                accepted_records_summary.append(f"{record_type} {record_name} -> {record_content}")
                logger.info(f"Accepting record: {record_type} {record_name} -> {record_content}")
        
        # Submit accepts/rejects
        # Note: API expects arrays of record objects with "id" field
        accept_data = {
            "accepts": accepts if accepts else [],
            "rejects": rejects if rejects else []
        }
        
        # Log what we're about to submit
        logger.debug(f"Accept/reject data: accepts={len(accepts)}, rejects={len(rejects)}")
        
        # Retry logic for accept/reject (Cloudflare API sometimes returns 500)
        max_accept_attempts = 3
        for accept_attempt in range(max_accept_attempts):
            try:
                with httpx.Client() as http_client:
                    if accept_attempt > 0:
                        logger.info(f"Retrying accept/reject (attempt {accept_attempt + 1}/{max_accept_attempts})")
                        time.sleep(3 * accept_attempt)  # Exponential backoff: 3s, 6s
                    
                    logger.debug(f"Submitting accepts/rejects: {len(accepts)} accepts, {len(rejects)} rejects")
                    accept_response = http_client.post(
                        review_url,
                        headers=headers,
                        json=accept_data,
                        timeout=30.0
                    )
                    accept_response.raise_for_status()
                    
                    # Parse response
                    response_data = accept_response.json()
                    logger.debug(f"Accept/reject response: {response_data}")
                
                result_message = f"DNS auto-discovery completed: {len(accepts)} records imported, {len(rejects)} apex NS records rejected"
                logger.info(f"{zone_name}: {result_message}")
                
                # Step 4: Enable proxy on A, AAAA, and CNAME records
                logger.info(f"Step 4: Enabling Cloudflare proxy on A, AAAA, and CNAME records for {zone_name}")
                time.sleep(2)  # Brief delay to ensure records are fully created
                proxy_summary = enable_proxy_on_records(client, zone_id, zone_name, logger)
                
                # Return success with detailed summary
                summary = {
                    "imported_count": len(accepts),
                    "rejected_count": len(rejects),
                    "records": accepted_records_summary,
                    "rejected_records": rejected_records_summary,
                    "proxy_summary": proxy_summary
                }
                return True, None, summary
                
            except httpx.HTTPStatusError as e:
                error_body = ""
                try:
                    error_body = e.response.json()
                except:
                    pass
                
                # If this is the last attempt, log and fail
                if accept_attempt == max_accept_attempts - 1:
                    if error_body:
                        logger.warning(f"Failed to accept DNS records for {zone_name} after {max_accept_attempts} attempts: HTTP {e.response.status_code} - {error_body}")
                    else:
                        logger.warning(f"Failed to accept DNS records for {zone_name} after {max_accept_attempts} attempts: HTTP {e.response.status_code}")
                    
                    # If we got a 500, log the request data for debugging
                    if e.response.status_code == 500:
                        logger.debug(f"Request data that caused 500: {accept_data}")
                    
                    return False, None, None
                else:
                    # Log but continue retrying
                    logger.warning(f"Accept/reject failed (HTTP {e.response.status_code}), will retry...")
        
        # Shouldn't reach here, but just in case
        return False, None, None
        
    except Exception as e:
        logger.warning(f"Error running DNS auto-discovery for {zone_name}: {str(e)}")
        return False, None, None


def import_dns_from_file(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    file_path: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """
    Import DNS records from a JSON file.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        file_path: Path to DNS records JSON file
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Tuple of (success, exported_file_path, summary)
    """
    if not file_path:
        logger.error("DNS file path is required for file-based import")
        return False, None, None
    
    try:
        logger.info(f"Importing DNS records from file: {file_path}")
        
        # Read and parse DNS records file
        with open(file_path, 'r', encoding='utf-8') as f:
            records = json.load(f)
        
        if not isinstance(records, list):
            logger.error(f"DNS records file must contain a JSON array: {file_path}")
            return False, None, None
        
        logger.info(f"Found {len(records)} DNS records to import")
        
        if dry_run:
            logger.info(f"[DRY RUN] Would import {len(records)} DNS records for: {zone_name}")
            summary = {"imported_count": len(records), "rejected_count": 0}
            return True, file_path, summary
        
        # Import each record
        success_count = 0
        error_count = 0
        
        for idx, record in enumerate(records):
            try:
                # Validate required fields
                if not all(k in record for k in ["type", "name", "content"]):
                    logger.warning(f"Skipping record {idx}: missing required fields")
                    error_count += 1
                    continue
                
                # Create DNS record
                record_data = {
                    "type": record["type"],
                    "name": record["name"],
                    "content": record["content"],
                    "ttl": record.get("ttl", 3600),
                    "proxied": record.get("proxied", False)
                }
                
                # Add priority for MX records
                if record["type"].upper() == "MX" and "priority" in record:
                    record_data["priority"] = record["priority"]
                
                client.dns.records.create(zone_id=zone_id, **record_data)
                success_count += 1
                logger.debug(f"Imported DNS record: {record['type']} {record['name']}")
                
            except cloudflare.APIStatusError as e:
                logger.warning(f"Failed to import record {idx}: {e.message}")
                error_count += 1
            except Exception as e:
                logger.warning(f"Failed to import record {idx}: {str(e)}")
                error_count += 1
        
        logger.info(f"DNS import completed: {success_count} successful, {error_count} failed")
        
        if success_count == 0:
            return False, None, None
        
        # Enable proxy on A, AAAA, and CNAME records
        logger.info(f"Enabling Cloudflare proxy on A, AAAA, and CNAME records for {zone_name}")
        import time
        time.sleep(2)  # Brief delay to ensure records are fully created
        proxy_summary = enable_proxy_on_records(client, zone_id, zone_name, logger)
        
        # Return success with summary
        summary = {
            "imported_count": success_count,
            "rejected_count": 0,
            "proxy_summary": proxy_summary
        }
        return True, file_path, summary
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse DNS records file: {str(e)}")
        return False, None, None
    except FileNotFoundError:
        logger.error(f"DNS records file not found: {file_path}")
        return False, None, None
    except Exception as e:
        logger.error(f"Error importing DNS records: {str(e)}")
        return False, None, None


def export_dns_records(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    export_file: str,
    logger: logging.Logger
) -> Optional[str]:
    """
    Export DNS records from a zone to a JSON file.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        export_file: Path to export file
        logger: Logger instance
        
    Returns:
        Export file path if successful, None otherwise
    """
    try:
        logger.info(f"Exporting DNS records for: {zone_name}")
        
        # List all DNS records
        records = client.dns.records.list(zone_id=zone_id)
        
        # Convert to exportable format
        export_data = []
        for record in records:
            record_dict = {
                "type": record.type,
                "name": record.name,
                "content": record.content,
                "ttl": record.ttl,
                "proxied": getattr(record, 'proxied', False)
            }
            
            # Add priority for MX records
            if hasattr(record, 'priority') and record.priority:
                record_dict["priority"] = record.priority
            
            export_data.append(record_dict)
        
        # Write to file
        with open(export_file, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2)
        
        logger.info(f"Exported {len(export_data)} DNS records to: {export_file}")
        return export_file
        
    except Exception as e:
        logger.error(f"Error exporting DNS records for {zone_name}: {str(e)}")
        return None


# Fix missing import
from typing import Tuple
