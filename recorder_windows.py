"""
Windows-specific input recording using pynput.
"""

import time
import queue
from typing import Optional

from PySide6.QtCore import QThread, Signal

from recorder_base import BaseRecorder
from platform_utils import IS_WINDOWS

if IS_WINDOWS:
    try:
        from pynput import mouse, keyboard
        from pynput.mouse import Button
        PYNPUT_AVAILABLE = True
    except ImportError:
        PYNPUT_AVAILABLE = False
        mouse = None
        keyboard = None
        Button = None
else:
    PYNPUT_AVAILABLE = False


class WindowsRecorder(BaseRecorder):
    """Windows input recorder using pynput."""
    
    def __init__(self, target_app: Optional[str] = None):
        super().__init__(target_app)
        self.mouse_listener = None
        self.keyboard_listener = None
        self.action_queue = queue.Queue()
    
    def run(self):
        """Start recording inputs using pynput."""
        if not PYNPUT_AVAILABLE:
            self.recording_finished.emit()
            return
        
        self.is_recording = True
        self.start_time = time.time()
        
        def on_mouse_click(x, y, button, pressed):
            if not self.is_recording or not pressed:
                return
            action = {
                "time": time.time() - self.start_time,
                "type": "mouse_click",
                "x": int(x),
                "y": int(y),
                "button": "left" if button == Button.left else "right" if button == Button.right else "middle"
            }
            try:
                self.action_queue.put_nowait(action)
            except queue.Full:
                pass
        
        def on_mouse_scroll(x, y, dx, dy):
            if not self.is_recording:
                return
            action = {
                "time": time.time() - self.start_time,
                "type": "mouse_scroll",
                "x": int(x),
                "y": int(y),
                "dx": int(dx),
                "dy": int(dy)
            }
            try:
                self.action_queue.put_nowait(action)
            except queue.Full:
                pass
        
        def on_key_press(key):
            if not self.is_recording:
                return
            try:
                if hasattr(key, 'char') and key.char:
                    key_str = key.char
                else:
                    key_str = str(key)
            except AttributeError:
                key_str = str(key)
            
            action = {
                "time": time.time() - self.start_time,
                "type": "key_press",
                "key": key_str
            }
            try:
                self.action_queue.put_nowait(action)
            except queue.Full:
                pass
        
        self.mouse_listener = mouse.Listener(
            on_click=on_mouse_click,
            on_scroll=on_mouse_scroll
        )
        self.keyboard_listener = keyboard.Listener(on_press=on_key_press)
        
        self.mouse_listener.start()
        self.keyboard_listener.start()
        
        # Process queue while recording
        while self.is_recording:
            try:
                while True:
                    action = self.action_queue.get_nowait()
                    self.action_recorded.emit(action)
            except queue.Empty:
                pass
            time.sleep(0.01)
        
        # Process remaining actions
        try:
            while True:
                action = self.action_queue.get_nowait()
                self.action_recorded.emit(action)
        except queue.Empty:
            pass
        
        self.recording_finished.emit()
    
    def stop(self):
        """Stop recording."""
        self.is_recording = False
        if self.mouse_listener:
            self.mouse_listener.stop()
        if self.keyboard_listener:
            self.keyboard_listener.stop()

