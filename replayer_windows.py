"""
Windows-specific input replay using pynput.
"""

import time
from typing import List, Dict, Optional

from PySide6.QtCore import QThread, Signal

from replayer_base import BaseReplayer
from platform_utils import IS_WINDOWS
from window_manager import is_app_running

if IS_WINDOWS:
    try:
        from pynput import mouse, keyboard
        from pynput.mouse import Button
        from pynput.keyboard import Key
        PYNPUT_AVAILABLE = True
    except ImportError:
        PYNPUT_AVAILABLE = False
        mouse = None
        keyboard = None
        Button = None
        Key = None


class WindowsReplayer(BaseReplayer):
    """Windows input replayer using pynput."""
    
    def __init__(self, actions: List[Dict], target_app: Optional[str] = None, repeat_count: int = 1):
        super().__init__(actions, target_app, repeat_count)
        if PYNPUT_AVAILABLE:
            self.mouse_controller = mouse.Controller()
            self.keyboard_controller = keyboard.Controller()
        else:
            self.mouse_controller = None
            self.keyboard_controller = None
    
    def run(self):
        """Start replaying inputs."""
        if not PYNPUT_AVAILABLE:
            self.replay_status.emit("pynput not available")
            self.replay_finished.emit()
            return
        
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
        """Execute a single action using pynput."""
        action_type = action.get("type")
        
        if action_type == "mouse_move":
            x, y = action.get("x", 0), action.get("y", 0)
            self.mouse_controller.position = (x, y)
        
        elif action_type == "mouse_click":
            x, y = action.get("x", 0), action.get("y", 0)
            button = action.get("button", "left")
            self.mouse_controller.position = (x, y)
            
            if button == "left":
                self.mouse_controller.click(Button.left)
            elif button == "right":
                self.mouse_controller.click(Button.right)
            else:
                self.mouse_controller.click(Button.middle)
        
        elif action_type == "mouse_scroll":
            x, y = action.get("x", 0), action.get("y", 0)
            dx, dy = action.get("dx", 0), action.get("dy", 0)
            self.mouse_controller.position = (x, y)
            self.mouse_controller.scroll(dx, dy)
        
        elif action_type == "key_press":
            key_str = action.get("key", "")
            try:
                # Try to parse as special key
                if hasattr(Key, key_str.replace("Key.", "")):
                    key_obj = getattr(Key, key_str.replace("Key.", ""))
                    self.keyboard_controller.press(key_obj)
                    self.keyboard_controller.release(key_obj)
                elif len(key_str) == 1:
                    self.keyboard_controller.type(key_str)
                else:
                    self.keyboard_controller.type(key_str)
            except Exception:
                try:
                    self.keyboard_controller.type(key_str)
                except Exception:
                    pass

