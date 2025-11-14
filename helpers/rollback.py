"""Rollback file management utilities."""

import csv
import os
import json
import base64
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
import cloudflare
from cloudflare import Cloudflare

# helpers used during rollback
from .redirects import remove_redirect
from .rulesets import disable_managed_ruleset
from .zones import disable_foundation_dns


class RollbackWriter:
    """Manages writing rollback information to CSV file."""
    
    def __init__(self, rollback_file: str, logger: logging.Logger, dry_run: bool = False):
        """
        Initialize rollback writer.
        
        Args:
            rollback_file: Path to rollback CSV file
            logger: Logger instance
            dry_run: Whether running in dry-run mode
        """
        self.rollback_file = rollback_file
        self.logger = logger
        self.dry_run = dry_run
        self.fieldnames = [
            "Zone Name",
            "Zone ID",
            "Action Performed",
            "Rollback Action",
            "Original Zone Type",
            "Original License Type",
            "Foundation DNS Enabled",
            "DNS Records File",
            "Managed Ruleset Enabled",
            "Bulk Redirect List ID",
            "Bulk Redirect Item ID",
            "Timestamp",
            "Additional Data"
        ]
        
        # Initialize file with headers if not in dry-run mode
        if not dry_run:
            self._initialize_file()
    
    def _initialize_file(self) -> None:
        """Create rollback file with headers if it doesn't exist."""
        try:
            # Only write headers if file doesn't exist
            if not os.path.exists(self.rollback_file):
                with open(self.rollback_file, 'w', encoding='utf-8', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=self.fieldnames)
                    writer.writeheader()
                self.logger.debug(f"Initialized rollback file: {self.rollback_file}")
            else:
                self.logger.debug(f"Rollback file already exists, will append: {self.rollback_file}")
        except Exception as e:
            self.logger.error(f"Failed to initialize rollback file: {str(e)}")
            raise
    
    def write_operation(
        self,
        zone_name: str,
        zone_id: Optional[str],
        action_performed: str,
        rollback_action: str,
        **kwargs
    ) -> None:
        """
        Write a single operation to the rollback file.
        
        Args:
            zone_name: Zone domain name
            zone_id: Zone ID (if applicable)
            action_performed: Description of the action performed
            rollback_action: Description of how to undo the action
            **kwargs: Additional fields (zone_type, license_type, etc.)
        """
        if self.dry_run:
            self.logger.debug(f"[DRY RUN] Would write rollback: {action_performed} for {zone_name}")
            return
        
        try:
            # Build rollback row
            row = {
                "Zone Name": zone_name,
                "Zone ID": zone_id or "",
                "Action Performed": action_performed,
                "Rollback Action": rollback_action,
                "Original Zone Type": kwargs.get("zone_type", ""),
                "Original License Type": kwargs.get("license_type", ""),
                "Foundation DNS Enabled": kwargs.get("foundation_dns", ""),
                "DNS Records File": kwargs.get("dns_records_file", ""),
                "Managed Ruleset Enabled": kwargs.get("managed_ruleset", ""),
                "Bulk Redirect List ID": kwargs.get("redirect_list_id", ""),
                "Bulk Redirect Item ID": kwargs.get("redirect_item_id", ""),
                "Timestamp": datetime.utcnow().isoformat() + 'Z',
                "Additional Data": self._encode_additional_data(kwargs.get("additional_data", {}))
            }
            
            # Append to rollback file
            with open(self.rollback_file, 'a', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.fieldnames)
                writer.writerow(row)
            
            self.logger.debug(f"Wrote rollback entry: {action_performed} for {zone_name}")
            
        except Exception as e:
            self.logger.error(f"Failed to write rollback entry: {str(e)}")
            # Don't raise - continue processing even if rollback write fails
    
    def _encode_additional_data(self, data: Dict[str, Any]) -> str:
        """
        Encode additional data as base64-encoded JSON.
        
        Args:
            data: Dictionary of additional data
            
        Returns:
            Base64-encoded JSON string
        """
        if not data:
            return ""
        try:
            json_str = json.dumps(data)
            encoded = base64.b64encode(json_str.encode()).decode()
            return encoded
        except Exception as e:
            self.logger.warning(f"Failed to encode additional data: {str(e)}")
            return ""
    
    def write_zone_created(
        self,
        zone_name: str,
        zone_id: str,
        zone_type: str,
        license_type: str,
        account_id: str
    ) -> None:
        """Write rollback entry for zone creation."""
        self.write_operation(
            zone_name=zone_name,
            zone_id=zone_id,
            action_performed="Zone Created",
            rollback_action="Delete Zone",
            zone_type=zone_type,
            license_type=license_type,
            additional_data={"account_id": account_id}
        )
    
    def write_redirect_added(
        self,
        zone_name: str,
        zone_id: str,
        redirect_list_id: str,
        redirect_item_id: str,
        source_url: str
    ) -> None:
        """Write rollback entry for bulk redirect addition."""
        self.write_operation(
            zone_name=zone_name,
            zone_id=zone_id,
            action_performed="Redirect Added",
            rollback_action="Remove Redirect",
            redirect_list_id=redirect_list_id,
            redirect_item_id=redirect_item_id,
            additional_data={"source_url": source_url}
        )
    
    def write_dns_configured(
        self,
        zone_name: str,
        zone_id: str,
        dns_records_file: Optional[str]
    ) -> None:
        """Write rollback entry for DNS configuration."""
        self.write_operation(
            zone_name=zone_name,
            zone_id=zone_id,
            action_performed="DNS Configured",
            rollback_action="Remove DNS Records",
            dns_records_file=dns_records_file or ""
        )
    
    def write_ruleset_enabled(
        self,
        zone_name: str,
        zone_id: str
    ) -> None:
        """Write rollback entry for managed ruleset enablement."""
        self.write_operation(
            zone_name=zone_name,
            zone_id=zone_id,
            action_performed="Managed Ruleset Enabled",
            rollback_action="Disable Managed Ruleset",
            managed_ruleset="True"
        )
    
    def write_foundation_dns_enabled(
        self,
        zone_name: str,
        zone_id: str
    ) -> None:
        """Write rollback entry for Foundation DNS enablement."""
        self.write_operation(
            zone_name=zone_name,
            zone_id=zone_id,
            action_performed="Foundation DNS Enabled",
            rollback_action="Disable Foundation DNS",
            foundation_dns="True"
        )


def _decode_additional_data(encoded: str, logger: logging.Logger) -> Dict[str, Any]:
    if not encoded:
        return {}
    try:
        json_str = base64.b64decode(encoded).decode()
        return json.loads(json_str)
    except Exception as e:
        logger.debug(f"Failed to decode Additional Data: {str(e)}")
        return {}


def _remove_dns_records_from_file(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    dns_file: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> int:
    """Best-effort removal of DNS records listed in a JSON file."""
    try:
        if not dns_file or not os.path.exists(dns_file):
            logger.info(f"DNS records file not found for rollback: {dns_file}")
            return 0
        with open(dns_file, 'r', encoding='utf-8') as f:
            records = json.load(f)
        if not isinstance(records, list):
            logger.info(f"DNS records file is not a list: {dns_file}")
            return 0
        removed = 0
        # Fetch current records once
        try:
            current = client.dns.records.list(zone_id=zone_id)
        except Exception as e:
            logger.warning(f"Could not list DNS records for {zone_name}: {str(e)}")
            return 0
        for rec in records:
            r_type = rec.get('type')
            r_name = rec.get('name')
            r_content = rec.get('content')
            if not (r_type and r_name and r_content):
                continue
            # find matches
            matches: List[Any] = []
            for item in current:
                try:
                    if getattr(item, 'type', None) == r_type and getattr(item, 'name', None) == r_name and getattr(item, 'content', None) == r_content:
                        matches.append(item)
                except Exception:
                    continue
            for m in matches:
                rec_id = getattr(m, 'id', None)
                if not rec_id:
                    continue
                if dry_run:
                    logger.info(f"[DRY RUN] Would delete DNS record: {r_type} {r_name} -> {r_content}")
                    removed += 1
                    continue
                try:
                    client.dns.records.delete(zone_id=zone_id, dns_record_id=rec_id)
                    logger.info(f"Deleted DNS record: {r_type} {r_name}")
                    removed += 1
                except Exception as e:
                    logger.warning(f"Failed to delete DNS record {r_type} {r_name}: {str(e)}")
        return removed
    except Exception as e:
        logger.warning(f"Failed DNS records rollback for {zone_name}: {str(e)}")
        return 0


def execute_rollback(
    client: Cloudflare,
    account_id: str,
    rollback_file: str,
    logger: logging.Logger,
    dry_run: bool = False,
    zone_name_filter: Optional[str] = None,
    zone_id_filter: Optional[str] = None
) -> Dict[str, Any]:
    """Execute rollback steps from a rollback.csv file.

    Returns a summary dict with counts.
    """
    if not os.path.exists(rollback_file):
        logger.error(f"Rollback file not found: {rollback_file}")
        return {"processed": 0, "succeeded": 0, "failed": 0}

    processed = succeeded = failed = 0

    with open(rollback_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            zone_name = row.get("Zone Name", "")
            zone_id = row.get("Zone ID", "")
            action = row.get("Action Performed", "")
            rollback_action = row.get("Rollback Action", "")
            redirect_list_id = row.get("Bulk Redirect List ID", "")
            redirect_item_id = row.get("Bulk Redirect Item ID", "")
            dns_file = row.get("DNS Records File", "")
            additional = _decode_additional_data(row.get("Additional Data", ""), logger)

            if zone_name_filter and zone_name_filter != zone_name:
                continue
            if zone_id_filter and zone_id_filter != zone_id:
                continue

            processed += 1
            ok = False
            try:
                if rollback_action == "Delete Zone" and zone_id:
                    if dry_run:
                        logger.info(f"[DRY RUN] Would delete zone: {zone_name} ({zone_id})")
                        ok = True
                    else:
                        client.zones.delete(zone_id=zone_id)
                        logger.info(f"Deleted zone: {zone_name}")
                        ok = True
                elif rollback_action == "Remove Redirect" and redirect_list_id:
                    ok = remove_redirect(
                        client,
                        account_id,
                        redirect_list_id,
                        zone_name,
                        logger,
                        item_id=redirect_item_id or None,
                        dry_run=dry_run
                    )
                elif rollback_action == "Disable Managed Ruleset" and zone_id:
                    ok = disable_managed_ruleset(client, zone_id, zone_name, logger, dry_run)
                elif rollback_action == "Disable Foundation DNS" and zone_id:
                    ok = disable_foundation_dns(client, zone_id, zone_name, logger, dry_run)
                elif rollback_action == "Remove DNS Records" and dns_file and zone_id:
                    removed = _remove_dns_records_from_file(client, zone_id, zone_name, dns_file, logger, dry_run)
                    ok = removed >= 0  # best effort
                else:
                    logger.info(f"Skipping unsupported rollback action: {rollback_action} for {zone_name}")
                    ok = True  # non-fatal
            except cloudflare.PermissionDeniedError:
                logger.warning(f"Permission denied during rollback: {rollback_action} for {zone_name}")
                ok = False
            except Exception as e:
                logger.warning(f"Rollback failed: {rollback_action} for {zone_name} - {str(e)}")
                ok = False

            if ok:
                succeeded += 1
            else:
                failed += 1

    return {"processed": processed, "succeeded": succeeded, "failed": failed}


def archive_and_clear_rollback_file(
    rollback_file: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Archive the rollback file with timestamp and clear the original.
    
    Args:
        rollback_file: Path to rollback CSV file
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        True if successful, False otherwise
    """
    try:
        # Check if file exists and has content beyond headers
        if not os.path.exists(rollback_file):
            logger.debug("Rollback file does not exist, nothing to archive")
            return True
        
        # Read the file to check if it has data rows
        with open(rollback_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        
        if not rows:
            logger.debug("Rollback file is empty, nothing to archive")
            return True
        
        if dry_run:
            logger.info(f"[DRY RUN] Would archive rollback file with {len(rows)} entries")
            return True
        
        # Create archive filename with timestamp
        from pathlib import Path
        rollback_path = Path(rollback_file)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        archive_name = f"{rollback_path.stem}_ARCHIVE_{timestamp}{rollback_path.suffix}"
        archive_path = rollback_path.parent / archive_name
        
        # Copy to archive
        import shutil
        shutil.copy2(rollback_file, archive_path)
        logger.info(f"Archived rollback file: {archive_path}")
        
        # Clear the original file (keep headers only)
        fieldnames = [
            "Zone Name",
            "Zone ID",
            "Action Performed",
            "Rollback Action",
            "Original Zone Type",
            "Original License Type",
            "Foundation DNS Enabled",
            "DNS Records File",
            "Managed Ruleset Enabled",
            "Bulk Redirect List ID",
            "Bulk Redirect Item ID",
            "Timestamp",
            "Additional Data"
        ]
        
        with open(rollback_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
        
        logger.info(f"Cleared rollback file: {rollback_file}")
        return True
        
    except Exception as e:
        logger.error(f"Failed to archive and clear rollback file: {str(e)}")
        return False
