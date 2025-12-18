"""
Base classes for input replay.
"""

from typing import List, Dict, Optional
from PySide6.QtCore import QThread, Signal


class BaseReplayer(QThread):
    """Base class for input replayers."""
    replay_status = Signal(str)
    replay_finished = Signal()
    replay_paused = Signal(str)
    action_executing = Signal(int)
    
    def __init__(self, actions: List[Dict], target_app: Optional[str] = None, repeat_count: int = 1):
        super().__init__()
        self.actions = actions
        self.target_app = target_app
        self.repeat_count = repeat_count
        self.is_replaying = False
        self.is_paused = False
    
    def run(self):
        """Start replaying inputs. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement run()")
    
    def stop(self):
        """Stop replaying. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement stop()")
    
    def pause(self):
        """Pause replaying. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement pause()")
    
    def resume(self):
        """Resume replaying. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement resume()")
    
    def check_app_focus(self) -> bool:
        """Check if target app is focused/running. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement check_app_focus()")
    
    def execute_action(self, action: Dict):
        """Execute a single action. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement execute_action()")
    
    def format_action(self, action: Dict) -> str:
        """Format action for display."""
        action_type = action.get("type", "")
        if action_type == "mouse_click":
            return f"Click at ({action.get('x', 0)}, {action.get('y', 0)})"
        elif action_type == "mouse_move":
            return f"Move to ({action.get('x', 0)}, {action.get('y', 0)})"
        elif action_type == "key_press":
            return f"Key: {action.get('key', action.get('key_code', ''))}"
        elif action_type == "mouse_scroll":
            return f"Scroll at ({action.get('x', 0)}, {action.get('y', 0)})"
        else:
            return str(action)

