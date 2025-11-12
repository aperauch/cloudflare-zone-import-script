"""Rollback file management utilities."""

import csv
import os
import json
import base64
import logging
from datetime import datetime
from typing import Dict, Any, Optional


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
        """Create rollback file with headers."""
        try:
            with open(self.rollback_file, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.fieldnames)
                writer.writeheader()
            self.logger.debug(f"Initialized rollback file: {self.rollback_file}")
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
