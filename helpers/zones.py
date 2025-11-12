"""Zone creation and configuration functions."""

import logging
from typing import Optional, Dict, Any, Tuple
import cloudflare
from cloudflare import Cloudflare
from .constants import PLAN_IDS


def validate_account_id(client: Cloudflare, account_id: str, logger: logging.Logger) -> bool:
    """
    Validate that the account ID exists and is accessible.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID to validate
        logger: Logger instance
        
    Returns:
        True if valid, False otherwise
        
    Raises:
        cloudflare.AuthenticationError: If API token is invalid
        cloudflare.NotFoundError: If account is not found
    """
    try:
        logger.debug(f"Validating account ID: {account_id}")
        account = client.accounts.get(account_id=account_id)
        logger.info(f"Account validated: {account.name}")
        return True
    except cloudflare.AuthenticationError as e:
        logger.error("Invalid API token")
        raise
    except cloudflare.NotFoundError as e:
        logger.error(f"Account ID {account_id} not found or not accessible")
        raise
    except Exception as e:
        logger.error(f"Error validating account: {str(e)}")
        raise


def check_zone_exists(
    client: Cloudflare,
    account_id: str,
    zone_name: str,
    logger: logging.Logger
) -> Optional[Dict[str, Any]]:
    """
    Check if a zone already exists in the account.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        zone_name: Zone name to check
        logger: Logger instance
        
    Returns:
        Zone data dictionary if exists, None otherwise
    """
    try:
        logger.debug(f"Checking if zone exists: {zone_name}")
        zones = client.zones.list(account={"id": account_id}, name=zone_name)
        
        if zones.result and len(zones.result) > 0:
            zone = zones.result[0]
            logger.debug(f"Zone exists: {zone_name} (ID: {zone.id})")
            return {
                "id": zone.id,
                "name": zone.name,
                "status": zone.status,
                "type": zone.type,
                "name_servers": zone.name_servers if hasattr(zone, 'name_servers') else []
            }
        
        logger.debug(f"Zone does not exist: {zone_name}")
        return None
        
    except Exception as e:
        logger.error(f"Error checking zone existence: {str(e)}")
        raise


def create_zone(
    client: Cloudflare,
    account_id: str,
    zone_name: str,
    zone_type: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Create a new Cloudflare zone.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        zone_name: Domain name for the zone
        zone_type: Zone type (full or partial)
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Zone data dictionary if successful, None otherwise
    """
    if dry_run:
        logger.info(f"[DRY RUN] Would create zone: {zone_name} (type: {zone_type})")
        return {
            "id": "dry-run-zone-id",
            "name": zone_name,
            "status": "pending",
            "type": zone_type,
            "name_servers": []
        }
    
    try:
        logger.info(f"Creating zone: {zone_name} (type: {zone_type})")
        
        zone = client.zones.create(
            account={"id": account_id},
            name=zone_name,
            type=zone_type
        )
        
        result = {
            "id": zone.id,
            "name": zone.name,
            "status": zone.status,
            "type": zone.type,
            "name_servers": zone.name_servers if hasattr(zone, 'name_servers') else []
        }
        
        logger.info(f"Zone created successfully: {zone_name} (ID: {zone.id})")
        logger.debug(f"Zone details: {result}")
        
        return result
        
    except cloudflare.APIStatusError as e:
        logger.error(f"API error creating zone {zone_name}: {e.status_code} - {e.message}")
        raise
    except Exception as e:
        logger.error(f"Error creating zone {zone_name}: {str(e)}")
        raise


def get_zone_details(
    client: Cloudflare,
    zone_id: str,
    logger: logging.Logger
) -> Optional[Dict[str, Any]]:
    """
    Fetch complete zone details to verify configuration.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        logger: Logger instance
        
    Returns:
        Zone details dictionary if successful, None otherwise
    """
    try:
        zone = client.zones.get(zone_id=zone_id)
        
        details = {
            "id": zone.id,
            "name": zone.name,
            "status": zone.status,
            "type": zone.type,
            "plan": zone.plan.name if hasattr(zone, 'plan') and zone.plan else "Free",
            "name_servers": zone.name_servers if hasattr(zone, 'name_servers') else []
        }
        
        logger.debug(f"Fetched zone details: {details}")
        return details
        
    except Exception as e:
        logger.warning(f"Could not fetch zone details for {zone_id}: {str(e)}")
        return None


def update_zone_plan(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    license_type: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Update the zone's subscription plan.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name (for logging)
        license_type: License/plan type (free, pro, etc.)
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        True if successful, False otherwise
    """
    if dry_run:
        logger.info(f"[DRY RUN] Would update zone plan: {zone_name} to {license_type}")
        return True
    
    try:
        logger.info(f"Updating zone plan: {zone_name} to {license_type}")
        
        # Normalize license type to lowercase for lookup
        license_key = license_type.lower()
        
        # Get the plan ID from the mapping
        if license_key not in PLAN_IDS:
            logger.warning(f"Unknown license type '{license_type}', skipping plan update")
            return False
        
        plan_id = PLAN_IDS[license_key]
        
        # If free plan, no update needed (default)
        if license_key == "free":
            logger.info(f"Zone {zone_name} will use Free plan (default)")
            return True
        
        # Use direct API call to update zone subscription
        import httpx
        
        url = f"{client.base_url}/zones/{zone_id}/subscription"
        headers = {
            "Authorization": f"Bearer {client.api_token}",
            "Content-Type": "application/json"
        }
        
        # Update the zone subscription with rate plan ID
        with httpx.Client() as http_client:
            response = http_client.put(
                url,
                headers=headers,
                json={"rate_plan": {"id": plan_id}}
            )
            response.raise_for_status()
        
        logger.info(f"Zone plan updated successfully: {zone_name} to {license_type}")
        return True
        
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 403:
            logger.warning(f"Insufficient permissions to update plan for {zone_name}")
        elif e.response.status_code == 400:
            logger.warning(f"Plan update not available for {zone_name} (may require manual dashboard action)")
        else:
            logger.warning(f"Failed to update plan for {zone_name}: HTTP {e.response.status_code}")
        return False
    except Exception as e:
        logger.warning(f"Error updating zone plan {zone_name}: {str(e)}")
        return False


def configure_foundation_dns(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    enable: bool,
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Configure Foundation DNS for a zone.
    
    Args:
        client: Cloudflare client instance
        zone_id: Zone ID
        zone_name: Zone name (for logging)
        enable: Whether to enable Foundation DNS
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        True if successful, False otherwise
    """
    if not enable:
        logger.debug(f"Foundation DNS not enabled for {zone_name}")
        return False
    
    if dry_run:
        logger.info(f"[DRY RUN] Would enable Foundation DNS for: {zone_name}")
        return True
    
    try:
        logger.info(f"Configuring Foundation DNS for: {zone_name}")
        
        # Foundation DNS is configured via the /dns_settings endpoint, not /settings
        # Update the DNS settings to enable foundation_dns
        try:
            # Use the DNS settings API endpoint with PATCH method
            # Make a raw API request since this endpoint may not be wrapped by the SDK
            import httpx
            
            # Use the SDK's internal HTTP client to make the request
            url = f"{client.base_url}/zones/{zone_id}/dns_settings"
            headers = {
                "Authorization": f"Bearer {client.api_token}",
                "Content-Type": "application/json"
            }
            
            # Make the PATCH request using httpx (which the SDK uses internally)
            with httpx.Client() as http_client:
                response = http_client.patch(
                    url,
                    headers=headers,
                    json={"foundation_dns": True}
                )
                response.raise_for_status()
            
            logger.info(f"Foundation DNS enabled successfully: {zone_name}")
            return True
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 400:
                logger.info(f"Foundation DNS not available for zone {zone_name} (feature may not be available on this account)")
                logger.debug(f"API response: {e.response.text}")
            elif e.response.status_code == 403:
                logger.info(f"Insufficient permissions to enable Foundation DNS for {zone_name}")
            else:
                logger.warning(f"Could not enable Foundation DNS for {zone_name}: HTTP {e.response.status_code}")
            return False
        except cloudflare.APIStatusError as e:
            if e.status_code == 400:
                logger.info(f"Foundation DNS not available for zone {zone_name} (feature may not be available on this account)")
                logger.debug(f"API response: {str(e)}")
            elif e.status_code == 403:
                logger.info(f"Insufficient permissions to enable Foundation DNS for {zone_name}")
            else:
                logger.warning(f"Could not enable Foundation DNS for {zone_name}: {str(e)}")
            return False
            
    except cloudflare.NotFoundError:
        logger.info(f"Foundation DNS endpoint not available for zone {zone_name}")
        return False
    except Exception as e:
        logger.warning(f"Error enabling Foundation DNS for {zone_name}: {str(e)}")
        return False


def disable_foundation_dns(
    client: Cloudflare,
    zone_id: str,
    zone_name: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> bool:
    """
    Disable Foundation DNS for a zone.
    """
    if dry_run:
        logger.info(f"[DRY RUN] Would disable Foundation DNS for: {zone_name}")
        return True
    try:
        logger.info(f"Disabling Foundation DNS for: {zone_name}")
        # Use the DNS settings API endpoint with PATCH method
        import httpx
        url = f"{client.base_url}/zones/{zone_id}/dns_settings"
        headers = {
            "Authorization": f"Bearer {client.api_token}",
            "Content-Type": "application/json"
        }
        with httpx.Client() as http_client:
            response = http_client.patch(
                url,
                headers=headers,
                json={"foundation_dns": False}
            )
            response.raise_for_status()
        logger.info(f"Foundation DNS disabled: {zone_name}")
        return True
    except Exception as e:
        logger.warning(f"Error disabling Foundation DNS for {zone_name}: {str(e)}")
        return False


def get_zone_nameservers(zone_data: Dict[str, Any]) -> str:
    """
    Extract nameservers from zone data as comma-separated string.
    
    Args:
        zone_data: Zone data dictionary
        
    Returns:
        Comma-separated nameserver string
    """
    name_servers = zone_data.get("name_servers", [])
    if name_servers:
        return ",".join(name_servers)
    return ""
