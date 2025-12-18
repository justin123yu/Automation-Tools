"""
Platform detection and utility functions.
"""

import sys
import platform

# Platform detection
IS_MACOS = sys.platform == 'darwin'
IS_WINDOWS = sys.platform == 'win32'
IS_LINUX = sys.platform.startswith('linux')

def get_platform() -> str:
    """Get the current platform name."""
    if IS_MACOS:
        return 'macos'
    elif IS_WINDOWS:
        return 'windows'
    elif IS_LINUX:
        return 'linux'
    else:
        return 'unknown'

