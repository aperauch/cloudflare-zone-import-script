"""Bulk redirect configuration and management."""

import logging
from typing import Optional, Dict, Any
import cloudflare
from cloudflare import Cloudflare

from .constants import BULK_REDIRECT_TARGET, BULK_REDIRECT_SETTINGS


def validate_redirect_list(
    client: Cloudflare,
    account_id: str,
    list_id: str,
    logger: logging.Logger
) -> bool:
    """
    Validate that a bulk redirect list exists and is accessible.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        list_id: Bulk redirect list ID (UUID)
        logger: Logger instance
        
    Returns:
        True if valid, False otherwise
    """
    try:
        logger.debug(f"Validating bulk redirect list: {list_id}")
        
        # Get the list details
        list_info = client.rules.lists.get(
            account_id=account_id,
            list_id=list_id
        )
        
        logger.debug(f"Bulk redirect list validated: {list_info.name}")
        return True
        
    except cloudflare.NotFoundError:
        logger.error(f"Bulk redirect list not found: {list_id}")
        return False
    except cloudflare.PermissionDeniedError:
        logger.error(f"Insufficient permissions to access bulk redirect list: {list_id}")
        return False
    except Exception as e:
        logger.error(f"Error validating bulk redirect list: {str(e)}")
        return False


def configure_bulk_redirect(
    client: Cloudflare,
    account_id: str,
    zone_name: str,
    list_id: str,
    logger: logging.Logger,
    dry_run: bool = False
) -> Optional[str]:
    """
    Add a zone to the bulk redirect list.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        zone_name: Zone name to use as source URL
        list_id: Bulk redirect list ID
        logger: Logger instance
        dry_run: Whether running in dry-run mode
        
    Returns:
        Redirect item ID if successful, None otherwise
    """
    if not list_id:
        logger.debug(f"No bulk redirect list specified for {zone_name}")
        return None
    
    if dry_run:
        logger.info(f"[DRY RUN] Would add {zone_name} to bulk redirect list {list_id}")
        return "dry-run-redirect-item-id"
    
    try:
        logger.info(f"Adding {zone_name} to bulk redirect list")
        
        # Create redirect item
        redirect_data = {
            "redirect": {
                "source_url": zone_name,
                "target_url": BULK_REDIRECT_TARGET,
                "status_code": BULK_REDIRECT_SETTINGS["status_code"],
                "preserve_query_string": BULK_REDIRECT_SETTINGS["preserve_query_string"],
                "include_subdomains": BULK_REDIRECT_SETTINGS["include_subdomains"],
                "subpath_matching": BULK_REDIRECT_SETTINGS["subpath_matching"],
                "preserve_path_suffix": BULK_REDIRECT_SETTINGS["preserve_path_suffix"]
            }
        }
        
        logger.debug(f"Redirect configuration: {redirect_data}")
        
        # Add item to list
        response = client.rules.lists.items.create(
            account_id=account_id,
            list_id=list_id,
            body=[redirect_data]
        )
        
        # Extract item ID from response
        item_id = None
        if hasattr(response, 'result') and response.result and len(response.result) > 0:
            item = response.result[0]
            if hasattr(item, 'id'):
                item_id = item.id
        
        if item_id:
            logger.info(f"Successfully added {zone_name} to bulk redirect list (Item ID: {item_id})")
        else:
            logger.warning(f"Redirect added but could not retrieve item ID for {zone_name}")
        
        return item_id
        
    except cloudflare.APIStatusError as e:
        # Check if it's a duplicate entry error
        if "already exists" in str(e).lower() or e.status_code == 409:
            logger.warning(f"Redirect already exists for {zone_name}, skipping")
            return None
        else:
            logger.error(f"API error adding redirect for {zone_name}: {e.status_code} - {e.message}")
            raise
    except Exception as e:
        logger.error(f"Error adding redirect for {zone_name}: {str(e)}")
        raise


def verify_redirect_added(
    client: Cloudflare,
    account_id: str,
    list_id: str,
    zone_name: str,
    logger: logging.Logger
) -> bool:
    """
    Verify if a zone has been added to the bulk redirect list.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        list_id: Bulk redirect list ID
        zone_name: Zone name to check
        logger: Logger instance
        
    Returns:
        True if zone is in the list, False otherwise
    """
    try:
        # Fetch all items in the list
        logger.debug(f"Fetching items from bulk redirect list {list_id}")
        items_response = client.rules.lists.items.list(
            account_id=account_id,
            list_id=list_id
        )
        
        # The SDK returns a list of dicts
        item_count = 0
        for item in items_response:
            item_count += 1
            logger.debug(f"Checking item {item_count}: {item}")
            
            # Handle different response structures
            if hasattr(item, 'redirect'):
                redirect = item.redirect
                source_url = getattr(redirect, 'source_url', None)
            elif isinstance(item, dict):
                redirect = item.get("redirect", {})
                source_url = redirect.get("source_url", "")
            else:
                logger.debug(f"Unexpected item structure: {type(item)}")
                continue
            
            # Normalize URLs for comparison (remove trailing slashes)
            normalized_source = source_url.rstrip('/') if source_url else ""
            normalized_zone = zone_name.rstrip('/')
            
            logger.debug(f"Item source_url: '{source_url}' (normalized: '{normalized_source}'), looking for: '{zone_name}' (normalized: '{normalized_zone}')")
            
            if normalized_source == normalized_zone:
                logger.info(f"✓ Verified redirect exists for {zone_name}")
                return True
        
        logger.debug(f"Checked {item_count} items, no redirect found for {zone_name}")
        return False
        
    except Exception as e:
        logger.warning(f"Could not verify redirect for {zone_name}: {str(e)}")
        import traceback
        logger.debug(f"Traceback: {traceback.format_exc()}")
        return False


def remove_redirect(
    client: Cloudflare,
    account_id: str,
    list_id: str,
    zone_name: str,
    logger: logging.Logger,
    item_id: Optional[str] = None,
    dry_run: bool = False
) -> bool:
    """
    Remove a redirect list item by ID, or by looking up the item for zone_name.
    """
    try:
        if dry_run:
            logger.info(f"[DRY RUN] Would remove redirect for {zone_name} from list {list_id}")
            return True

        # If ID not provided, try to find it
        target_item_id = item_id
        if not target_item_id:
            items = client.rules.lists.items.list(account_id=account_id, list_id=list_id)
            for item in items:
                redirect = item.get("redirect", {}) if isinstance(item, dict) else getattr(item, "redirect", None)
                source_url = redirect.get("source_url", "") if isinstance(redirect, dict) else getattr(redirect, "source_url", None)
                if (source_url or "").rstrip("/") == zone_name.rstrip("/"):
                    target_item_id = item.get("id") if isinstance(item, dict) else getattr(item, "id", None)
                    break

        if not target_item_id:
            logger.info(f"No redirect item found for {zone_name} in list {list_id}")
            return False

        # Try SDK delete first
        try:
            client.rules.lists.items.delete(
                account_id=account_id,
                list_id=list_id,
                body={"items": [{"id": target_item_id}]}
            )
            logger.info(f"Removed redirect item {target_item_id} for {zone_name}")
            return True
        except Exception:
            # Fallback to direct HTTP call
            import httpx
            url = f"{client.base_url}/accounts/{account_id}/rules/lists/{list_id}/items"
            headers = {"Authorization": f"Bearer {client.api_token}", "Content-Type": "application/json"}
            with httpx.Client() as http_client:
                resp = http_client.request("DELETE", url, headers=headers, json={"items": [{"id": target_item_id}]})
                resp.raise_for_status()
            logger.info(f"Removed redirect item {target_item_id} for {zone_name}")
            return True
    except Exception as e:
        logger.warning(f"Failed to remove redirect for {zone_name}: {str(e)}")
        return False


def get_redirect_status(
    redirect_item_id: Optional[str],
    error: Optional[str]
) -> str:
    """
    Determine redirect status based on operation result.
    
    Args:
        redirect_item_id: Redirect item ID (if successful)
        error: Error message (if failed)
        
    Returns:
        Status string
    """
    if error:
        return "Failed"
    elif redirect_item_id:
        return "Applied"
    else:
        return "Not Applied"


def check_duplicate_redirect(
    client: Cloudflare,
    account_id: str,
    list_id: str,
    source_url: str,
    logger: logging.Logger
) -> bool:
    """
    Check if a redirect with the given source URL already exists in the list.
    
    Args:
        client: Cloudflare client instance
        account_id: Account ID
        list_id: Bulk redirect list ID
        source_url: Source URL to check
        logger: Logger instance
        
    Returns:
        True if duplicate exists, False otherwise
    """
    try:
        logger.debug(f"Checking for duplicate redirect: {source_url}")
        
        # List items in the redirect list
        items = client.rules.lists.items.list(
            account_id=account_id,
            list_id=list_id
        )
        
        # Check if source URL already exists
        for item in items:
            if hasattr(item, 'redirect') and hasattr(item.redirect, 'source_url'):
                if item.redirect.source_url.lower() == source_url.lower():
                    logger.debug(f"Duplicate redirect found for: {source_url}")
                    return True
        
        return False
        
    except Exception as e:
        logger.debug(f"Error checking for duplicate redirect: {str(e)}")
        return False
