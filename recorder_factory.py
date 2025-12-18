"""
Factory for creating platform-specific recorders and replayers.
"""

from typing import Optional, List, Dict

from recorder_base import BaseRecorder
from replayer_base import BaseReplayer
from platform_utils import IS_MACOS, IS_WINDOWS

if IS_MACOS:
    from recorder_macos import MacOSRecorder
    from replayer_macos import MacOSReplayer
elif IS_WINDOWS:
    from recorder_windows import WindowsRecorder
    from replayer_windows import WindowsReplayer
else:
    MacOSRecorder = None
    MacOSReplayer = None
    WindowsRecorder = None
    WindowsReplayer = None


def create_recorder(target_app: Optional[str] = None) -> Optional[BaseRecorder]:
    """Create a platform-specific recorder."""
    if IS_MACOS:
        return MacOSRecorder(target_app)
    elif IS_WINDOWS:
        return WindowsRecorder(target_app)
    else:
        return None


def create_replayer(actions: List[Dict], target_app: Optional[str] = None, repeat_count: int = 1) -> Optional[BaseReplayer]:
    """Create a platform-specific replayer."""
    if IS_MACOS:
        return MacOSReplayer(actions, target_app, repeat_count)
    elif IS_WINDOWS:
        return WindowsReplayer(actions, target_app, repeat_count)
    else:
        return None

