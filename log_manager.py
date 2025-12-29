#!/usr/bin/env python3
"""
Log manager for timelapse recorder v2
Provides centralized logging with timestamps to both file and console
"""

import os
import sys
from datetime import datetime
import threading

# Log file location - works both in Docker and on host
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, 'logs')
LOG_FILE = os.path.join(LOG_DIR, 'timelapse_recorder.log')

# Ensure log directory exists
os.makedirs(LOG_DIR, exist_ok=True)

# Thread lock for log writing
log_lock = threading.Lock()


def get_timestamp():
    """Get current timestamp for log entries"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def log(message, level="INFO"):
    """
    Write log entry to file and stdout

    Args:
        message: The log message
        level: Log level (INFO, WARNING, ERROR, DEBUG)
    """
    timestamp = get_timestamp()
    log_entry = f"[{timestamp}] [{level}] {message}"

    with log_lock:
        # Write to console
        print(log_entry, flush=True)

        # Write to log file
        try:
            with open(LOG_FILE, 'a') as f:
                f.write(log_entry + '\n')
                f.flush()
        except Exception as e:
            print(f"Failed to write to log file: {e}", flush=True)


def log_info(message):
    """Log info level message"""
    log(message, "INFO")


def log_warning(message):
    """Log warning level message"""
    log(message, "WARNING")


def log_error(message):
    """Log error level message"""
    log(message, "ERROR")


def log_debug(message):
    """Log debug level message"""
    log(message, "DEBUG")


def get_log_file_path():
    """Get the absolute path to the log file"""
    return LOG_FILE


def get_recent_logs(lines=50):
    """
    Get recent log entries from file

    Args:
        lines: Number of lines to return from end of file

    Returns:
        List of log lines
    """
    if not os.path.exists(LOG_FILE):
        return []

    try:
        with open(LOG_FILE, 'r') as f:
            all_lines = f.readlines()
            return all_lines[-lines:]
    except Exception:
        return []


if __name__ == '__main__':
    # Test the logging
    log_info("This is an info message")
    log_warning("This is a warning")
    log_error("This is an error")
    log_debug("This is a debug message")
    print(f"\nLog file location: {get_log_file_path()}")
