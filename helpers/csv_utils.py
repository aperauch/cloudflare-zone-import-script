"""CSV reading, writing, and validation utilities."""

import csv
import os
import re
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

from .constants import (
    REQUIRED_CSV_COLUMNS,
    VALID_ZONE_TYPES,
    VALID_LICENSE_TYPES,
    VALID_DNS_SOURCES,
    VALID_BOOLEAN_VALUES
)


def normalize_header(header: str) -> str:
    """Normalize CSV header by stripping whitespace and converting to lowercase."""
    return header.strip().lower()


def read_csv_file(csv_path: str, logger: logging.Logger) -> List[Dict[str, str]]:
    """
    Read and parse CSV file with validation.
    
    Args:
        csv_path: Path to the CSV file
        logger: Logger instance
        
    Returns:
        List of row dictionaries
        
    Raises:
        FileNotFoundError: If CSV file doesn't exist
        ValueError: If CSV is invalid or missing required columns
    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    
    logger.info(f"Reading CSV file: {csv_path}")
    
    # Read file with UTF-8 encoding, handling BOM
    with open(csv_path, 'r', encoding='utf-8-sig', newline='') as f:
        # Try to detect CSV dialect
        try:
            sample = f.read(4096)
            f.seek(0)
            sniffer = csv.Sniffer()
            dialect = sniffer.sniff(sample)
            logger.debug(f"Detected CSV dialect: delimiter='{dialect.delimiter}', quotechar='{dialect.quotechar}'")
        except csv.Error:
            logger.debug("Could not detect CSV dialect, using default")
            dialect = csv.excel
        
        reader = csv.DictReader(f, dialect=dialect)
        
        # Normalize headers
        if reader.fieldnames:
            normalized_fieldnames = [normalize_header(h) for h in reader.fieldnames]
            reader.fieldnames = normalized_fieldnames
        
        # Validate required columns
        validate_csv_headers(reader.fieldnames, logger)
        
        # Read all rows
        rows = []
        zone_names_seen = set()
        
        for row_num, row in enumerate(reader, start=2):  # Start at 2 (1 for header)
            # Skip blank lines
            if not any(row.values()):
                continue
            
            # Strip whitespace from all values
            row = {k: v.strip() if v else "" for k, v in row.items()}
            
            # Validate zone name uniqueness
            zone_name = row.get("zone name", "").lower()
            if zone_name in zone_names_seen:
                raise ValueError(f"Duplicate zone name '{zone_name}' found at row {row_num}")
            if zone_name:
                zone_names_seen.add(zone_name)
            
            rows.append(row)
        
        logger.info(f"Read {len(rows)} rows from CSV")
        return rows


def validate_csv_headers(headers: List[str], logger: logging.Logger) -> None:
    """
    Validate that all required CSV columns are present.
    
    Args:
        headers: List of column headers from CSV
        logger: Logger instance
        
    Raises:
        ValueError: If required columns are missing
    """
    if not headers:
        raise ValueError("CSV file has no headers")
    
    normalized_headers = [normalize_header(h) for h in headers]
    missing_columns = [col for col in REQUIRED_CSV_COLUMNS if col not in normalized_headers]
    
    if missing_columns:
        raise ValueError(f"Missing required CSV columns: {', '.join(missing_columns)}")
    
    logger.debug(f"CSV validation passed. Found {len(headers)} columns")


def validate_csv_row(row: Dict[str, str], csv_base_path: str, logger: logging.Logger) -> Dict[str, Any]:
    """
    Validate and normalize a CSV row.
    
    Args:
        row: Row dictionary from CSV
        csv_base_path: Base directory path of the CSV file (for resolving relative paths)
        logger: Logger instance
        
    Returns:
        Validated and normalized row data
        
    Raises:
        ValueError: If row contains invalid data
    """
    validated = {}
    
    # Validate zone name
    zone_name = row.get("zone name", "").strip()
    if not zone_name:
        raise ValueError("Zone name cannot be empty")
    if not is_valid_domain(zone_name):
        raise ValueError(f"Invalid zone name format: {zone_name}")
    validated["zone_name"] = zone_name
    
    # Validate zone type
    zone_type = row.get("zone type", "").strip().lower()
    if not zone_type:
        zone_type = "full"  # Default
    if zone_type not in VALID_ZONE_TYPES:
        raise ValueError(f"Invalid zone type: {zone_type}. Must be one of {VALID_ZONE_TYPES}")
    validated["zone_type"] = zone_type
    
    # Validate license type
    license_type = row.get("license type", "").strip().lower()
    if not license_type:
        license_type = "free"  # Default
    if license_type not in VALID_LICENSE_TYPES:
        raise ValueError(f"Invalid license type: {license_type}. Must be one of {VALID_LICENSE_TYPES}")
    validated["license_type"] = license_type
    
    # Validate boolean: Foundation DNS
    foundation_dns = parse_boolean(row.get("enable foundation dns", "").strip().lower())
    validated["foundation_dns"] = foundation_dns
    
    # Validate boolean: Managed Ruleset
    managed_ruleset = parse_boolean(row.get("enable cloudflare managed ruleset", "").strip().lower())
    validated["managed_ruleset"] = managed_ruleset
    
    # Validate DNS record source
    dns_source = row.get("dns record source", "").strip()
    validated["dns_source"] = dns_source
    validated["dns_source_file"] = None
    
    if dns_source:
        dns_source_lower = dns_source.lower()
        if dns_source_lower in VALID_DNS_SOURCES:
            validated["dns_source"] = dns_source_lower
        else:
            # Assume it's a file path
            resolved_path = resolve_file_path(dns_source, csv_base_path)
            if not os.path.exists(resolved_path):
                raise ValueError(f"DNS record file not found: {resolved_path}")
            if not os.path.isfile(resolved_path):
                raise ValueError(f"DNS record source is not a file: {resolved_path}")
            validated["dns_source"] = "file"
            validated["dns_source_file"] = resolved_path
            logger.debug(f"Resolved DNS record file: {resolved_path}")
    
    # Validate bulk redirect list ID
    redirect_list_id = row.get("bulk redirect list id", "").strip()
    validated["redirect_list_id"] = redirect_list_id if redirect_list_id else None
    
    if redirect_list_id and not is_valid_uuid(redirect_list_id):
        raise ValueError(f"Invalid bulk redirect list ID format: {redirect_list_id}")
    
    return validated


def is_valid_domain(domain: str) -> bool:
    """Check if a string is a valid domain name."""
    if not domain or len(domain) > 253:
        return False
    
    # Basic domain regex pattern
    pattern = r'^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)*[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$'
    return bool(re.match(pattern, domain))


def is_valid_uuid(uuid_string: str) -> bool:
    """
    Check if a string is a valid UUID.
    Accepts both formats:
    - With hyphens: abc123e4-5678-90ab-cdef-1234567890ab
    - Without hyphens: cb2b8deeeee048e9b90d15aeab30f1f8
    """
    # UUID with hyphens (standard format)
    uuid_pattern_with_hyphens = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    # UUID without hyphens (32 hex characters)
    uuid_pattern_without_hyphens = r'^[0-9a-f]{32}$'
    
    uuid_lower = uuid_string.lower()
    return bool(re.match(uuid_pattern_with_hyphens, uuid_lower) or 
                re.match(uuid_pattern_without_hyphens, uuid_lower))


def parse_boolean(value: str) -> bool:
    """Parse string to boolean using valid boolean values."""
    value_lower = value.lower()
    if value_lower in VALID_BOOLEAN_VALUES:
        return VALID_BOOLEAN_VALUES[value_lower]
    raise ValueError(f"Invalid boolean value: {value}")


def resolve_file_path(file_path: str, base_path: str) -> str:
    """
    Resolve a file path relative to a base directory if it's not absolute.
    
    Args:
        file_path: File path (absolute or relative)
        base_path: Base directory path
        
    Returns:
        Absolute file path
    """
    path = Path(file_path)
    if path.is_absolute():
        return str(path)
    else:
        # Resolve relative to base_path
        return str(Path(base_path) / path)


def write_results_csv(output_file: str, results: List[Dict[str, Any]], logger: logging.Logger) -> None:
    """
    Write results to CSV file.
    
    Args:
        output_file: Path to output CSV file
        results: List of result dictionaries
        logger: Logger instance
    """
    if not results:
        logger.warning("No results to write")
        return
    
    fieldnames = [
        "Zone Name",
        "DNSSEC Status",
        "Zone Status",
        "Zone ID",
        "Zone Type",
        "Zone License",
        "Zone NS Servers",
        "DNS Records Imported",
        "DNS Records Proxied",
        "Proxy Enabled Records",
        "Export of DNS Records",
        "Cloudflare Managed Ruleset Status",
        "Bulk Redirect Status",
        "Bulk Redirect List ID",
        "Error"
    ]
    
    logger.info(f"Writing results to: {output_file}")
    
    with open(output_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
    
    logger.info(f"Successfully wrote {len(results)} results")
