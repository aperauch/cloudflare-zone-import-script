"""DNS utilities for DNSSEC checking."""

import logging
import dns.resolver
import dns.exception
from typing import Optional

from .constants import (
    DNSSEC_DELEGATED,
    DNSSEC_CONFIGURED,
    DNSSEC_DISABLED,
    DNSSEC_NOT_RESOLVED,
    DNSSEC_UNKNOWN
)


def check_dnssec_status(zone_name: str, logger: Optional[logging.Logger] = None) -> str:
    """
    Check DNSSEC status using DS at parent and DNSKEY at the zone.
    
    Args:
        zone_name: Domain name to check
        logger: Optional logger instance
        
    Returns:
        DNSSEC status: Delegated, Configured, Disabled, Not Resolved, or Unknown
    """
    try:
        resolver = dns.resolver.Resolver()
        resolver.timeout = 5.0  # 5 second timeout
        resolver.lifetime = 5.0
        
        # Check for DS record at the parent zone
        try:
            ds_answers = resolver.resolve(zone_name, 'DS')
            if ds_answers:
                if logger:
                    logger.debug(f"DS record found for {zone_name}")
                return DNSSEC_DELEGATED
        except dns.resolver.NoAnswer:
            if logger:
                logger.debug(f"No DS record found for {zone_name}")
        except dns.resolver.NoNameservers:
            if logger:
                logger.debug(f"No nameservers responded for DS query: {zone_name}")
        
        # Check for DNSKEY record at the zone
        try:
            dnskey_answers = resolver.resolve(zone_name, 'DNSKEY')
            if dnskey_answers:
                if logger:
                    logger.debug(f"DNSKEY record found for {zone_name}")
                return DNSSEC_CONFIGURED
            else:
                return DNSSEC_DISABLED
        except dns.resolver.NoAnswer:
            if logger:
                logger.debug(f"No DNSKEY record found for {zone_name}")
            return DNSSEC_DISABLED
        except dns.resolver.NoNameservers:
            if logger:
                logger.debug(f"No nameservers responded for DNSKEY query: {zone_name}")
            return DNSSEC_DISABLED
        except dns.resolver.NXDOMAIN:
            if logger:
                logger.debug(f"Domain does not exist: {zone_name}")
            return DNSSEC_NOT_RESOLVED
            
    except dns.resolver.NXDOMAIN:
        if logger:
            logger.debug(f"Domain does not exist: {zone_name}")
        return DNSSEC_NOT_RESOLVED
    except dns.exception.Timeout:
        if logger:
            logger.debug(f"DNS query timeout for {zone_name}")
        return DNSSEC_UNKNOWN
    except Exception as e:
        if logger:
            logger.debug(f"DNS query error for {zone_name}: {str(e)}")
        return DNSSEC_UNKNOWN
