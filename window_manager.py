"""
Window and application management (platform-specific).
"""

import sys
from typing import List, Optional
from platform_utils import IS_MACOS, IS_WINDOWS

if IS_MACOS:
    from AppKit import NSWorkspace
elif IS_WINDOWS:
    try:
        import pygetwindow as gw
    except ImportError:
        gw = None
else:
    gw = None


def get_running_applications() -> List[str]:
    """Get list of running application names."""
    if IS_MACOS:
        try:
            workspace = NSWorkspace.sharedWorkspace()
            running_apps = workspace.runningApplications()
            return [app.localizedName() for app in running_apps if app.localizedName()]
        except Exception:
            return []
    elif IS_WINDOWS and gw:
        try:
            # On Windows, use getAllTitles() which is more reliable
            titles = gw.getAllTitles()
            return sorted(set([title for title in titles if title.strip()]))
        except Exception:
            return []
    else:
        return []


def is_app_running(app_name: str) -> bool:
    """Check if an application is currently running."""
    if not app_name:
        return True
    
    if IS_MACOS:
        try:
            workspace = NSWorkspace.sharedWorkspace()
            running_apps = workspace.runningApplications()
            for app in running_apps:
                if app.localizedName() == app_name:
                    return True
            return False
        except Exception:
            return False
    elif IS_WINDOWS and gw:
        try:
            # Check if window with this title exists
            windows = gw.getWindowsWithTitle(app_name)
            return len(windows) > 0
        except Exception:
            return False
    else:
        return True  # Default to allowing if we can't check


def check_permissions() -> tuple:
    """Check if required permissions are granted. Returns (has_permission, message)."""
    if IS_MACOS:
        try:
            from ApplicationServices import AXIsProcessTrusted
            has_permission = AXIsProcessTrusted()
            if not has_permission:
                return False, "Accessibility permissions are required. Please grant them in System Preferences."
            return True, ""
        except ImportError:
            return False, "Required macOS libraries not available."
    elif IS_WINDOWS:
        # Windows doesn't require special permissions for input recording
        return True, ""
    else:
        return False, f"Platform {sys.platform} is not supported."


def request_permissions():
    """Request required permissions (opens system settings if needed)."""
    if IS_MACOS:
        import subprocess
        script = '''
        tell application "System Preferences"
            activate
            set current pane to pane "com.apple.preference.security"
            reveal anchor "Privacy_Accessibility" of pane "com.apple.preference.security"
        end tell
        '''
        subprocess.run(['osascript', '-e', script])
    # Windows doesn't need special permission requests

