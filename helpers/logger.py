"""Logging configuration and utilities."""

import logging
import sys
from typing import Optional


class ColoredFormatter(logging.Formatter):
    """Custom formatter with color support for console output."""
    
    # ANSI color codes
    COLORS = {
        'WARNING': '\033[93m',  # Yellow
        'ERROR': '\033[91m',    # Red
        'RESET': '\033[0m'      # Reset
    }
    
    def format(self, record):
        # Add color to WARNING and ERROR levels
        if record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{self.COLORS['RESET']}"
        return super().format(record)


def setup_logger(log_file: str, dry_run: bool = False) -> logging.Logger:
    """
    Set up logger with both console and file handlers.
    
    Args:
        log_file: Path to the log file
        dry_run: Whether running in dry-run mode
        
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger("cf_zone_setup")
    logger.setLevel(logging.DEBUG)
    
    # Clear any existing handlers
    logger.handlers = []
    
    # Console handler (INFO level) with color support
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_format = ColoredFormatter('[%(levelname)s] %(message)s')
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # File handler (DEBUG level)
    file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - [%(levelname)s] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)
    
    if dry_run:
        logger.info("[DRY RUN] Running in dry-run mode - no actual changes will be made")
    
    return logger


def log_dnssec_status(logger: logging.Logger, zone_name: str, status: str) -> None:
    """
    Log DNSSEC status to console and file.
    
    Args:
        logger: Logger instance
        zone_name: Zone domain name
        status: DNSSEC status
    """
    message = f"Zone: {zone_name} - DNSSEC: {status}"
    logger.info(message)


def log_api_call(logger: logging.Logger, endpoint: str, method: str, dry_run: bool = False) -> None:
    """
    Log API call details at DEBUG level.
    
    Args:
        logger: Logger instance
        endpoint: API endpoint being called
        method: HTTP method
        dry_run: Whether this is a dry-run
    """
    prefix = "[DRY RUN] " if dry_run else ""
    logger.debug(f"{prefix}API Call: {method} {endpoint}")


def log_error(logger: logging.Logger, message: str, exception: Optional[Exception] = None) -> None:
    """
    Log error with optional exception details.
    
    Args:
        logger: Logger instance
        message: Error message
        exception: Optional exception to log
    """
    logger.error(message)
    if exception:
        logger.debug(f"Exception details: {str(exception)}", exc_info=True)
