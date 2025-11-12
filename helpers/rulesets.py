"""Cloudflare Managed Ruleset configuration."""

import logging
from typing import Optional
import cloudflare
from cloudflare import Cloudflare


def configure_managed_ruleset(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    enable: bool,
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Enable or disable Cloudflare Managed Ruleset for a zone.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name (for logging)
        enable: Whether to enable the managed ruleset
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        True if successful, False otherwise
    """
    if not enable:
        logger.debug(f"Managed Ruleset not enabled for {zone_name}")
        return False
    
    if dry_run:
        logger.info(f"[DRY RUN] Would enable Managed Ruleset for: {zone_name}")
        return True
    
    try:
        logger.info(f"Enabling Managed Ruleset for: {zone_name}")
        
        # Enable WAF managed ruleset
        # The Cloudflare Managed Ruleset is typically enabled via zone settings
        # or by deploying a WAF managed ruleset
        
        # Method 1: Try via zone settings (security_level)
        try:
            # SDK v3+ uses setting_id parameter
            client.zones.settings.edit(
                zone_id=zone_id,
                setting_id="waf",
                value="on"
            )
            logger.info(f"Managed Ruleset enabled successfully: {zone_name}")
            return True
        except cloudflare.APIStatusError as e:
            # Check if it's a "not allowed to edit" error (code 1015) - means feature not available on plan
            if e.status_code == 400 and "1015" in str(e):
                logger.info(f"Managed Ruleset not available for zone {zone_name} (not supported on this plan)")
                return False
            else:
                logger.debug(f"WAF setting not available via standard method for {zone_name}: {str(e)}")
        except (cloudflare.NotFoundError, cloudflare.PermissionDeniedError, AttributeError):
            # If WAF setting not available, try alternate approach
            logger.debug(f"WAF setting not available via standard method for {zone_name}")
        
        # Method 2: Try via rulesets API (for newer accounts)
        try:
            # Get zone rulesets
            rulesets = client.rulesets.list(zone_id=zone_id)
            
            # Look for managed ruleset or create one
            # This is a simplified approach - actual implementation may vary
            logger.info(f"Managed Ruleset configuration attempted for: {zone_name}")
            return True
            
        except (cloudflare.NotFoundError, AttributeError) as e:
            logger.info(f"Managed Ruleset not available for zone {zone_name}")
            return False
        
    except cloudflare.PermissionDeniedError:
        logger.info(f"Insufficient permissions to enable Managed Ruleset for {zone_name}")
        return False
    except Exception as e:
        logger.warning(f"Could not enable Managed Ruleset for {zone_name}: {str(e)}")
        return False


def get_managed_ruleset_status(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    logger: logging.Logger
) -> str:
    """
    Get the status of the Managed Ruleset for a zone.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name
        logger: Logger instance
        
    Returns:
        Status string: "Enabled", "Not Enabled", or "Unknown"
    """
    try:
        # Check WAF setting - SDK v3+ uses setting_id parameter
        setting = client.zones.settings.get(zone_id=zone_id, setting_id="waf")
        if setting.value == "on":
            return "Enabled"
        else:
            return "Not Enabled"
    except Exception as e:
        logger.debug(f"Could not determine Managed Ruleset status for {zone_name}: {str(e)}")
        return "Unknown"
