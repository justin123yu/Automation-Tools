"""
Base classes for input recording.
"""

from typing import Dict, Optional
from PySide6.QtCore import QThread, Signal


class BaseRecorder(QThread):
    """Base class for input recorders."""
    action_recorded = Signal(dict)
    recording_finished = Signal()
    
    def __init__(self, target_app: Optional[str] = None):
        super().__init__()
        self.target_app = target_app
        self.is_recording = False
        self.start_time = None
    
    def run(self):
        """Start recording inputs. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement run()")
    
    def stop(self):
        """Stop recording. Must be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement stop()")
    
    def get_elapsed_time(self) -> float:
        """Get elapsed time since recording started."""
        if self.start_time:
            import time
            return time.time() - self.start_time
        return 0.0

