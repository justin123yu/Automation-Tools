"""
macOS-specific input recording using Quartz CGEventTap.
"""

import time
import queue
from typing import Optional

from PySide6.QtCore import QThread, Signal

from recorder_base import BaseRecorder
from platform_utils import IS_MACOS

if IS_MACOS:
    from Quartz import (
        CGEventTapCreate, kCGHIDEventTap, kCGEventTapOptionDefault,
        CGEventMaskBit, kCGEventLeftMouseDown, kCGEventRightMouseDown,
        kCGEventScrollWheel, kCGEventKeyDown,
        CGEventGetLocation, CGEventGetIntegerValueField,
        kCGScrollWheelEventDeltaAxis1, kCGScrollWheelEventDeltaAxis2,
        kCGKeyboardEventKeycode, kCGHeadInsertEventTap, CGEventTapEnable
    )
    from CoreFoundation import (
        CFRunLoopGetCurrent, CFRunLoopAddSource, CFRunLoopRunInMode,
        CFRunLoopRemoveSource, kCFRunLoopDefaultMode
    )
    from Quartz import CFMachPortCreateRunLoopSource


class MacOSRecorder(BaseRecorder):
    """macOS input recorder using Quartz CGEventTap."""
    
    def __init__(self, target_app: Optional[str] = None):
        super().__init__(target_app)
        self.event_tap = None
        self.run_loop_source = None
        self.action_queue = queue.Queue()
    
    def run(self):
        """Start recording inputs using CGEventTap."""
        from window_manager import check_permissions
        has_permission, _ = check_permissions()
        if not has_permission:
            self.recording_finished.emit()
            return
        
        self.is_recording = True
        self.start_time = time.time()
        
        def event_callback(proxy, event_type, event, refcon):
            """Callback for CGEventTap - uses queue instead of direct signal emission."""
            try:
                if not self.is_recording:
                    return event
                
                elapsed_time = time.time() - self.start_time
                
                # Handle mouse click events
                if event_type == kCGEventLeftMouseDown:
                    location = CGEventGetLocation(event)
                    x, y = int(location.x), int(location.y)
                    action = {
                        "time": elapsed_time,
                        "type": "mouse_click",
                        "x": x,
                        "y": y,
                        "button": "left"
                    }
                    try:
                        self.action_queue.put_nowait(action)
                    except queue.Full:
                        pass
                
                elif event_type == kCGEventRightMouseDown:
                    location = CGEventGetLocation(event)
                    x, y = int(location.x), int(location.y)
                    action = {
                        "time": elapsed_time,
                        "type": "mouse_click",
                        "x": x,
                        "y": y,
                        "button": "right"
                    }
                    try:
                        self.action_queue.put_nowait(action)
                    except queue.Full:
                        pass
                
                elif event_type == kCGEventScrollWheel:
                    location = CGEventGetLocation(event)
                    x, y = int(location.x), int(location.y)
                    scroll_y = CGEventGetIntegerValueField(event, kCGScrollWheelEventDeltaAxis1)
                    scroll_x = CGEventGetIntegerValueField(event, kCGScrollWheelEventDeltaAxis2)
                    action = {
                        "time": elapsed_time,
                        "type": "mouse_scroll",
                        "x": x,
                        "y": y,
                        "dx": int(scroll_x) if scroll_x else 0,
                        "dy": int(scroll_y) if scroll_y else 0
                    }
                    try:
                        self.action_queue.put_nowait(action)
                    except queue.Full:
                        pass
                
                elif event_type == kCGEventKeyDown:
                    key_code = CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode)
                    action = {
                        "time": elapsed_time,
                        "type": "key_press",
                        "key_code": int(key_code)
                    }
                    try:
                        self.action_queue.put_nowait(action)
                    except queue.Full:
                        pass
                
            except Exception:
                pass
            
            return event
        
        # Create event tap
        event_mask = (
            CGEventMaskBit(kCGEventLeftMouseDown) |
            CGEventMaskBit(kCGEventRightMouseDown) |
            CGEventMaskBit(kCGEventScrollWheel) |
            CGEventMaskBit(kCGEventKeyDown)
        )
        
        self.event_tap = CGEventTapCreate(
            kCGHIDEventTap,
            kCGHeadInsertEventTap,
            kCGEventTapOptionDefault,
            event_mask,
            event_callback,
            None
        )
        
        if not self.event_tap:
            self.recording_finished.emit()
            return
        
        run_loop_source = CFMachPortCreateRunLoopSource(None, self.event_tap, 0)
        if not run_loop_source:
            self.recording_finished.emit()
            return
        
        run_loop = CFRunLoopGetCurrent()
        CFRunLoopAddSource(run_loop, run_loop_source, kCFRunLoopDefaultMode)
        CGEventTapEnable(self.event_tap, True)
        
        # Keep run loop running and process queue
        while self.is_recording:
            try:
                while True:
                    action = self.action_queue.get_nowait()
                    self.action_recorded.emit(action)
            except queue.Empty:
                pass
            
            result = CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, False)
            if result == 2:
                break
            time.sleep(0.01)
        
        # Process remaining actions
        try:
            while True:
                action = self.action_queue.get_nowait()
                self.action_recorded.emit(action)
        except queue.Empty:
            pass
        
        # Clean up
        CGEventTapEnable(self.event_tap, False)
        CFRunLoopRemoveSource(run_loop, run_loop_source, kCFRunLoopDefaultMode)
        
        self.recording_finished.emit()
    
    def stop(self):
        """Stop recording."""
        self.is_recording = False
        if self.event_tap:
            try:
                CGEventTapEnable(self.event_tap, False)
            except Exception:
                pass

