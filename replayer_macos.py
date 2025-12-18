"""
macOS-specific input replay using Quartz CGEvent.
"""

import time
from typing import List, Dict, Optional

from PySide6.QtCore import QThread, Signal

from replayer_base import BaseReplayer
from platform_utils import IS_MACOS
from window_manager import is_app_running

if IS_MACOS:
    from Quartz import (
        CGEventCreateMouseEvent, CGEventCreateKeyboardEvent,
        CGEventPost, kCGSessionEventTap,
        kCGEventMouseMoved, kCGEventLeftMouseDown, kCGEventLeftMouseUp,
        kCGEventRightMouseDown, kCGEventRightMouseUp, kCGEventScrollWheel,
        CGEventSetIntegerValueField,
        kCGScrollWheelEventDeltaAxis1, kCGScrollWheelEventDeltaAxis2
    )


class MacOSReplayer(BaseReplayer):
    """macOS input replayer using Quartz CGEvent."""
    
    def run(self):
        """Start replaying inputs."""
        self.is_replaying = True
        self.is_paused = False
        
        if not self.actions:
            self.replay_status.emit("No actions to replay")
            self.replay_finished.emit()
            return
        
        for repeat in range(self.repeat_count):
            if not self.is_replaying:
                break
            
            if self.repeat_count > 1:
                self.replay_status.emit(f"Starting iteration {repeat + 1}/{self.repeat_count}")
            
            previous_time = 0.0
            
            for i, action in enumerate(self.actions):
                if not self.is_replaying:
                    break
                
                delay = action.get("time", 0.0) - previous_time
                if delay > 0:
                    elapsed = 0.0
                    while elapsed < delay and self.is_replaying:
                        chunk = min(0.1, delay - elapsed)
                        time.sleep(chunk)
                        elapsed += chunk
                        while self.is_paused and self.is_replaying:
                            time.sleep(0.1)
                
                while self.is_paused and self.is_replaying:
                    time.sleep(0.1)
                
                if not self.check_app_focus():
                    self.is_paused = True
                    self.replay_paused.emit(f"Safety Pause: Target app '{self.target_app}' is not running")
                    while self.is_paused and self.is_replaying:
                        time.sleep(0.1)
                        if self.check_app_focus():
                            self.is_paused = False
                            self.replay_status.emit("Resumed replay")
                
                if not self.is_replaying:
                    break
                
                self.action_executing.emit(i)
                
                try:
                    self.execute_action(action)
                    if self.repeat_count > 1:
                        self.replay_status.emit(f"[Iteration {repeat + 1}/{self.repeat_count}] Step {i+1}/{len(self.actions)}: {self.format_action(action)}")
                    else:
                        self.replay_status.emit(f"[Replaying] Step {i+1}/{len(self.actions)}: {self.format_action(action)}")
                except Exception as e:
                    self.replay_status.emit(f"Error executing action {i+1}: {str(e)}")
                
                previous_time = action.get("time", 0.0)
            
            if repeat < self.repeat_count - 1 and self.is_replaying:
                time.sleep(0.5)
        
        self.is_replaying = False
        self.replay_finished.emit()
        if self.repeat_count > 1:
            self.replay_status.emit(f"Replay completed ({self.repeat_count} iterations)")
        else:
            self.replay_status.emit("Replay completed")
    
    def stop(self):
        """Stop replaying."""
        self.is_replaying = False
        self.is_paused = False
    
    def pause(self):
        """Pause replaying."""
        self.is_paused = True
    
    def resume(self):
        """Resume replaying."""
        self.is_paused = False
    
    def check_app_focus(self) -> bool:
        """Check if target app is running."""
        return is_app_running(self.target_app)
    
    def execute_action(self, action: Dict):
        """Execute a single action using Quartz CGEvent."""
        action_type = action.get("type")
        
        if action_type == "mouse_move":
            x, y = action.get("x", 0), action.get("y", 0)
            event = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (x, y), 0)
            if event:
                CGEventPost(kCGSessionEventTap, event)
        
        elif action_type == "mouse_click":
            x, y = action.get("x", 0), action.get("y", 0)
            button = action.get("button", "left")
            
            # Move mouse first
            move_event = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (x, y), 0)
            if move_event:
                CGEventPost(kCGSessionEventTap, move_event)
                time.sleep(0.01)
            
            if button == "left":
                event = CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, (x, y), 0)
                if event:
                    CGEventPost(kCGSessionEventTap, event)
                time.sleep(0.01)
                event = CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, (x, y), 0)
                if event:
                    CGEventPost(kCGSessionEventTap, event)
            elif button == "right":
                event = CGEventCreateMouseEvent(None, kCGEventRightMouseDown, (x, y), 0)
                if event:
                    CGEventPost(kCGSessionEventTap, event)
                time.sleep(0.01)
                event = CGEventCreateMouseEvent(None, kCGEventRightMouseUp, (x, y), 0)
                if event:
                    CGEventPost(kCGSessionEventTap, event)
        
        elif action_type == "mouse_scroll":
            x, y = action.get("x", 0), action.get("y", 0)
            dx, dy = action.get("dx", 0), action.get("dy", 0)
            event = CGEventCreateMouseEvent(None, kCGEventScrollWheel, (x, y), 0)
            if event:
                CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis1, dy)
                CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis2, dx)
                CGEventPost(kCGSessionEventTap, event)
        
        elif action_type == "key_press":
            key_code = action.get("key_code", 0)
            event = CGEventCreateKeyboardEvent(None, key_code, True)
            if event:
                CGEventPost(kCGSessionEventTap, event)
            time.sleep(0.01)
            event = CGEventCreateKeyboardEvent(None, key_code, False)
            if event:
                CGEventPost(kCGSessionEventTap, event)

