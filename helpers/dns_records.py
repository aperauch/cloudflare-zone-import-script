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
        success, file_path = import_dns_from_file(client, zone_id, zone_name, dns_source_file, logger, dry_run)
        return success, file_path, None
    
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
        
        max_attempts = 10
        wait_seconds = 2
        scan_results = None
        
        for attempt in range(max_attempts):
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
        
        try:
            with httpx.Client() as http_client:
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
            
            # Return success with detailed summary
            summary = {
                "imported_count": len(accepts),
                "rejected_count": len(rejects),
                "records": accepted_records_summary,
                "rejected_records": rejected_records_summary
            }
            return True, None, summary
            
        except httpx.HTTPStatusError as e:
            error_body = ""
            try:
                error_body = e.response.json()
                logger.warning(f"Failed to accept DNS records for {zone_name}: HTTP {e.response.status_code} - {error_body}")
            except:
                logger.warning(f"Failed to accept DNS records for {zone_name}: HTTP {e.response.status_code}")
            
            # If we got a 500, log the request data for debugging
            if e.response.status_code == 500:
                logger.debug(f"Request data that caused 500: {accept_data}")
            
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
) -> Tuple[bool, Optional[str]]:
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
        Tuple of (success, exported_file_path)
    """
    if not file_path:
        logger.error("DNS file path is required for file-based import")
        return False, None
    
    try:
        logger.info(f"Importing DNS records from file: {file_path}")
        
        # Read and parse DNS records file
        with open(file_path, 'r', encoding='utf-8') as f:
            records = json.load(f)
        
        if not isinstance(records, list):
            logger.error(f"DNS records file must contain a JSON array: {file_path}")
            return False, None
        
        logger.info(f"Found {len(records)} DNS records to import")
        
        if dry_run:
            logger.info(f"[DRY RUN] Would import {len(records)} DNS records for: {zone_name}")
            return True, file_path
        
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
        
        # Return success if at least some records were imported
        return success_count > 0, file_path
        
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse DNS records file: {str(e)}")
        return False, None
    except FileNotFoundError:
        logger.error(f"DNS records file not found: {file_path}")
        return False, None
    except Exception as e:
        logger.error(f"Error importing DNS records: {str(e)}")
        return False, None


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
