"""
macOS Native Input Recorder
Records and replays mouse/keyboard inputs using native macOS Quartz APIs.
"""

import sys
import json
import time
import signal
import queue
from typing import List, Dict, Optional
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel,
    QStatusBar, QMessageBox, QHeaderView, QAbstractItemView, QSpinBox
)
from PySide6.QtCore import QThread, Signal, Qt, QTimer

# Native macOS APIs
from AppKit import NSWorkspace, NSRunningApplication
from Quartz import (
    CGEventTapCreate, kCGHIDEventTap, kCGEventTapOptionDefault,
    CGEventMaskBit, kCGEventLeftMouseDown, kCGEventLeftMouseUp,
    kCGEventRightMouseDown, kCGEventRightMouseUp, kCGEventKeyDown,
    kCGEventMouseMoved, kCGEventScrollWheel,
    CGEventCreateMouseEvent, CGEventCreateKeyboardEvent,
    CGEventPost, kCGSessionEventTap, kCGHeadInsertEventTap,
    CGEventGetLocation, CGEventGetIntegerValueField, kCGEventSourceStateID,
    CGEventSetIntegerValueField, kCGEventSourceUserData,
    kCGScrollWheelEventDeltaAxis1, kCGScrollWheelEventDeltaAxis2,
    kCGKeyboardEventKeycode, kCGTailAppendEventTap
)
from ApplicationServices import AXIsProcessTrusted
from CoreFoundation import (
    CFRunLoopGetCurrent, CFRunLoopAddSource, CFRunLoopRunInMode,
    CFRunLoopRemoveSource, kCFRunLoopDefaultMode
)
from Quartz import (
    CFMachPortCreateRunLoopSource, CGEventTapEnable
)

# Event type masks
MOUSE_EVENTS = (
    CGEventMaskBit(kCGEventLeftMouseDown) |
    CGEventMaskBit(kCGEventLeftMouseUp) |
    CGEventMaskBit(kCGEventRightMouseDown) |
    CGEventMaskBit(kCGEventRightMouseUp) |
    CGEventMaskBit(kCGEventMouseMoved) |
    CGEventMaskBit(kCGEventScrollWheel)
)

KEYBOARD_EVENTS = CGEventMaskBit(kCGEventKeyDown)


def check_accessibility_permissions() -> bool:
    """Check if Accessibility permissions are granted."""
    return AXIsProcessTrusted()


def request_accessibility_permissions():
    """Request Accessibility permissions."""
    # On macOS, we need to guide the user to System Preferences
    import subprocess
    import os
    
    # Open System Preferences to Accessibility
    script = '''
    tell application "System Preferences"
        activate
        set current pane to pane "com.apple.preference.security"
        reveal anchor "Privacy_Accessibility" of pane "com.apple.preference.security"
    end tell
    '''
    subprocess.run(['osascript', '-e', script])


class RecordingThread(QThread):
    """Thread for recording mouse and keyboard inputs using Quartz CGEventTap."""
    action_recorded = Signal(dict)
    recording_finished = Signal()
    
    def __init__(self, target_app: Optional[str] = None):
        super().__init__()
        self.target_app = target_app
        self.is_recording = False
        self.start_time = None
        self.event_tap = None
        self.run_loop_source = None
        self.action_queue = queue.Queue()  # Thread-safe queue for actions
        
    def run(self):
        """Start recording inputs using CGEventTap."""
        if not check_accessibility_permissions():
            self.recording_finished.emit()
            return
        
        self.is_recording = True
        self.start_time = time.time()
        
        # Create event tap
        event_mask = MOUSE_EVENTS | KEYBOARD_EVENTS
        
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
                    # Put in queue instead of emitting signal directly (thread-safe)
                    try:
                        self.action_queue.put_nowait(action)
                    except queue.Full:
                        pass  # Queue full, skip this action
                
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
                    # Get scroll delta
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
                
                # Handle keyboard events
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
                
                # Ignore mouse movements and mouse up events
                # (We only record mouse down events for clicks)
                
            except Exception:
                # Silently ignore errors in callback to prevent crashes
                pass
            
            return event
        
        # Create the event tap
        # CGEventTapCreate(tap, place, options, eventsOfInterest, callback, userInfo)
        # Only listen to clicks, scrolls, and key presses (not mouse movements)
        event_mask = (
            CGEventMaskBit(kCGEventLeftMouseDown) |
            CGEventMaskBit(kCGEventRightMouseDown) |
            CGEventMaskBit(kCGEventScrollWheel) |
            CGEventMaskBit(kCGEventKeyDown)
        )
        
        # Try kCGHeadInsertEventTap to capture events earlier in the chain
        self.event_tap = CGEventTapCreate(
            kCGHIDEventTap,  # tap
            kCGHeadInsertEventTap,  # place - changed to head insert to capture all events
            kCGEventTapOptionDefault,  # options
            event_mask,  # eventsOfInterest
            event_callback,  # callback
            None  # userInfo
        )
        
        if not self.event_tap:
            # Failed to create event tap - likely missing accessibility permissions
            self.recording_finished.emit()
            return
        
        # Create run loop source from event tap
        run_loop_source = CFMachPortCreateRunLoopSource(None, self.event_tap, 0)
        if not run_loop_source:
            # Failed to create run loop source
            self.recording_finished.emit()
            return
        
        run_loop = CFRunLoopGetCurrent()
        CFRunLoopAddSource(run_loop, run_loop_source, kCFRunLoopDefaultMode)
        
        # Enable the event tap
        CGEventTapEnable(self.event_tap, True)
        
        # Keep the run loop running with shorter intervals for responsiveness
        # Also poll the action queue and emit signals from the main thread
        while self.is_recording:
            # Process actions from queue (thread-safe)
            try:
                while True:
                    action = self.action_queue.get_nowait()
                    self.action_recorded.emit(action)  # Safe to emit from QThread
            except queue.Empty:
                pass
            
            # Run for a short time, then check if we should stop
            result = CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, False)
            if result == 2:  # kCFRunLoopRunFinished
                break
            # Small sleep to prevent CPU spinning
            time.sleep(0.01)
        
        # Process any remaining actions in queue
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
            # Disable the event tap immediately
            try:
                CGEventTapEnable(self.event_tap, False)
            except Exception:
                pass


class ReplayThread(QThread):
    """Thread for replaying recorded inputs using Quartz CGEvent."""
    replay_status = Signal(str)
    replay_finished = Signal()
    replay_paused = Signal(str)
    action_executing = Signal(int)  # Emits the current action index
    
    def __init__(self, actions: List[Dict], target_app: Optional[str] = None, repeat_count: int = 1):
        super().__init__()
        self.actions = actions
        self.target_app = target_app
        self.repeat_count = repeat_count
        self.is_replaying = False
        self.is_paused = False
        
    def run(self):
        """Start replaying inputs."""
        self.is_replaying = True
        self.is_paused = False
        
        if not self.actions:
            self.replay_status.emit("No actions to replay")
            self.replay_finished.emit()
            return
        
        # Repeat the macro the specified number of times
        for repeat in range(self.repeat_count):
            if not self.is_replaying:
                break
            
            if self.repeat_count > 1:
                self.replay_status.emit(f"Starting iteration {repeat + 1}/{self.repeat_count}")
            
            previous_time = 0.0
            
            for i, action in enumerate(self.actions):
                if not self.is_replaying:
                    break
                
                # Wait for the delay (check for pause during delay)
                delay = action.get("time", 0.0) - previous_time
                if delay > 0:
                    # Break delay into smaller chunks to check for pause/stop
                    elapsed = 0.0
                    while elapsed < delay and self.is_replaying:
                        chunk = min(0.1, delay - elapsed)
                        time.sleep(chunk)
                        elapsed += chunk
                        # Check if paused
                        while self.is_paused and self.is_replaying:
                            time.sleep(0.1)
                
                # Check if paused before executing action
                while self.is_paused and self.is_replaying:
                    time.sleep(0.1)
                
                # Check if target app is running before each action
                if not self.check_app_focus():
                    self.is_paused = True
                    self.replay_paused.emit(f"Safety Pause: Target app '{self.target_app}' is not running")
                    # Wait until app is running again
                    while self.is_paused and self.is_replaying:
                        time.sleep(0.1)
                        if self.check_app_focus():
                            self.is_paused = False
                            self.replay_status.emit("Resumed replay")
                
                if not self.is_replaying:
                    break
                
                # Emit signal to highlight this action in the table
                self.action_executing.emit(i)
                
                # Execute the action
                try:
                    self.execute_action(action)
                    if self.repeat_count > 1:
                        self.replay_status.emit(f"[Iteration {repeat + 1}/{self.repeat_count}] Step {i+1}/{len(self.actions)}: {self.format_action(action)}")
                    else:
                        self.replay_status.emit(f"[Replaying] Step {i+1}/{len(self.actions)}: {self.format_action(action)}")
                except Exception as e:
                    self.replay_status.emit(f"Error executing action {i+1}: {str(e)}")
                
                previous_time = action.get("time", 0.0)
            
            # Small delay between iterations (except after the last one)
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
        """Resume replaying after pause."""
        self.is_paused = False
    
    def check_app_focus(self) -> bool:
        """Check if target app is running (not necessarily focused)."""
        if not self.target_app:
            return True
        try:
            workspace = NSWorkspace.sharedWorkspace()
            running_apps = workspace.runningApplications()
            for app in running_apps:
                if app.localizedName() == self.target_app:
                    # App is running, allow replay even if not frontmost
                    return True
            # App is not running
            return False
        except Exception:
            pass
        return False
    
    def execute_action(self, action: Dict):
        """Execute a single action using Quartz CGEvent."""
        action_type = action.get("type")
        
        try:
            if action_type == "mouse_move":
                x, y = action.get("x", 0), action.get("y", 0)
                event = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (x, y), 0)
                if event:
                    CGEventPost(kCGSessionEventTap, event)
            
            elif action_type == "mouse_click":
                x, y = action.get("x", 0), action.get("y", 0)
                button = action.get("button", "left")
                
                # First, move the mouse to the position
                move_event = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (x, y), 0)
                if move_event:
                    CGEventPost(kCGSessionEventTap, move_event)
                    time.sleep(0.01)  # Small delay to ensure mouse is positioned
                
                if button == "left":
                    # Left mouse down
                    event = CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, (x, y), 0)
                    if event:
                        CGEventPost(kCGSessionEventTap, event)
                    time.sleep(0.01)
                    # Left mouse up
                    event = CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, (x, y), 0)
                    if event:
                        CGEventPost(kCGSessionEventTap, event)
                elif button == "right":
                    # Right mouse down
                    event = CGEventCreateMouseEvent(None, kCGEventRightMouseDown, (x, y), 0)
                    if event:
                        CGEventPost(kCGSessionEventTap, event)
                    time.sleep(0.01)
                    # Right mouse up
                    event = CGEventCreateMouseEvent(None, kCGEventRightMouseUp, (x, y), 0)
                    if event:
                        CGEventPost(kCGSessionEventTap, event)
            
            elif action_type == "mouse_scroll":
                x, y = action.get("x", 0), action.get("y", 0)
                dx, dy = action.get("dx", 0), action.get("dy", 0)
                event = CGEventCreateMouseEvent(None, kCGEventScrollWheel, (x, y), 0)
                if event:
                    # Set scroll delta
                    CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis1, dy)
                    CGEventSetIntegerValueField(event, kCGScrollWheelEventDeltaAxis2, dx)
                    CGEventPost(kCGSessionEventTap, event)
            
            elif action_type == "key_press":
                key_code = action.get("key_code", 0)
                event = CGEventCreateKeyboardEvent(None, key_code, True)  # keyDown
                if event:
                    CGEventPost(kCGSessionEventTap, event)
                time.sleep(0.01)
                event = CGEventCreateKeyboardEvent(None, key_code, False)  # keyUp
                if event:
                    CGEventPost(kCGSessionEventTap, event)
        except Exception as e:
            # Re-raise to be handled by caller
            raise
    
    def format_action(self, action: Dict) -> str:
        """Format action for display."""
        action_type = action.get("type", "")
        
        if action_type == "mouse_click":
            return f"Click at ({action.get('x', 0)}, {action.get('y', 0)})"
        elif action_type == "mouse_move":
            return f"Move to ({action.get('x', 0)}, {action.get('y', 0)})"
        elif action_type == "key_press":
            return f"Key code: {action.get('key_code', 0)}"
        elif action_type == "mouse_scroll":
            return f"Scroll at ({action.get('x', 0)}, {action.get('y', 0)})"
        else:
            return str(action)


class MacroRecorderApp(QMainWindow):
    """Main application window."""
    
    def __init__(self):
        super().__init__()
        self.actions: List[Dict] = []
        self.recording_thread: Optional[RecordingThread] = None
        self.replay_thread: Optional[ReplayThread] = None
        self.is_recording = False
        self.is_replaying = False
        self.current_highlighted_row = -1
        
        # Check accessibility permissions
        if not check_accessibility_permissions():
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Warning)
            msg.setWindowTitle("Accessibility Permission Required")
            msg.setText("This application requires Accessibility permissions to record inputs.")
            msg.setInformativeText("Click 'Open System Preferences' to grant permissions, then restart the application.")
            msg.addButton("Open System Preferences", QMessageBox.AcceptRole)
            msg.addButton("Cancel", QMessageBox.RejectRole)
            if msg.exec() == 0:
                request_accessibility_permissions()
            return
        
        self.init_ui()
        self.refresh_app_list()
        
        # Timer to periodically refresh app list
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_app_list)
        self.refresh_timer.start(3000)  # Refresh every 3 seconds
    
    def init_ui(self):
        """Initialize the user interface."""
        self.setWindowTitle("macOS Native Input Recorder")
        self.setGeometry(100, 100, 1200, 800)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        
        # App selection
        app_layout = QHBoxLayout()
        app_label = QLabel("Target Application:")
        self.app_combo = QComboBox()
        self.app_combo.setEditable(False)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh_app_list)
        
        app_layout.addWidget(app_label)
        app_layout.addWidget(self.app_combo, stretch=1)
        app_layout.addWidget(refresh_btn)
        layout.addLayout(app_layout)
        
        # Action table
        table_label = QLabel("Action Log:")
        layout.addWidget(table_label)
        
        self.action_table = QTableWidget()
        self.action_table.setColumnCount(4)
        self.action_table.setHorizontalHeaderLabels(["Time (s)", "Action", "X/Key", "Y/Details"])
        self.action_table.horizontalHeader().setStretchLastSection(True)
        self.action_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.action_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        self.action_table.itemChanged.connect(self.on_table_item_changed)
        layout.addWidget(self.action_table)
        
        # Repeat control
        repeat_layout = QHBoxLayout()
        repeat_label = QLabel("Repeat:")
        self.repeat_spinbox = QSpinBox()
        self.repeat_spinbox.setMinimum(1)
        self.repeat_spinbox.setMaximum(9999)
        self.repeat_spinbox.setValue(1)
        repeat_layout.addWidget(repeat_label)
        repeat_layout.addWidget(self.repeat_spinbox)
        repeat_layout.addStretch()
        layout.addLayout(repeat_layout)
        
        # Control buttons
        button_layout = QHBoxLayout()
        
        self.record_btn = QPushButton("Record")
        self.record_btn.clicked.connect(self.start_recording)
        
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self.stop_action)
        self.stop_btn.setEnabled(False)
        
        self.replay_btn = QPushButton("Replay")
        self.replay_btn.clicked.connect(self.start_replay)
        
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self.pause_replay)
        self.pause_btn.setEnabled(False)
        
        self.resume_btn = QPushButton("Resume")
        self.resume_btn.clicked.connect(self.resume_replay)
        self.resume_btn.setEnabled(False)
        
        self.import_btn = QPushButton("Import from JSON")
        self.import_btn.clicked.connect(self.import_from_json)
        
        self.export_btn = QPushButton("Export to JSON")
        self.export_btn.clicked.connect(self.export_to_json)
        
        button_layout.addWidget(self.record_btn)
        button_layout.addWidget(self.stop_btn)
        button_layout.addWidget(self.replay_btn)
        button_layout.addWidget(self.pause_btn)
        button_layout.addWidget(self.resume_btn)
        button_layout.addWidget(self.import_btn)
        button_layout.addWidget(self.export_btn)
        button_layout.addStretch()
        
        layout.addLayout(button_layout)
        
        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")
    
    def refresh_app_list(self):
        """Refresh the list of running applications."""
        try:
            workspace = NSWorkspace.sharedWorkspace()
            running_apps = workspace.runningApplications()
            app_names = [app.localizedName() for app in running_apps if app.localizedName()]
            
            current_selection = self.app_combo.currentText()
            self.app_combo.clear()
            self.app_combo.addItem("(Any Application)")
            self.app_combo.addItems(sorted(set(app_names)))
            
            # Restore selection if it still exists
            index = self.app_combo.findText(current_selection)
            if index >= 0:
                self.app_combo.setCurrentIndex(index)
        except Exception as e:
            self.status_bar.showMessage(f"Error refreshing apps: {str(e)}")
    
    def start_recording(self):
        """Start recording inputs."""
        if self.is_recording:
            return
        
        if not check_accessibility_permissions():
            QMessageBox.warning(self, "Permissions Required", 
                              "Accessibility permissions are required. Please grant them in System Preferences.")
            request_accessibility_permissions()
            return
        
        target_app = self.app_combo.currentText()
        if target_app == "(Any Application)":
            target_app = None
        
        self.is_recording = True
        self.actions.clear()
        self.update_table()
        
        self.recording_thread = RecordingThread(target_app)
        self.recording_thread.action_recorded.connect(self.add_action)
        self.recording_thread.recording_finished.connect(self.on_recording_finished)
        self.recording_thread.start()
        
        self.record_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_bar.showMessage("Recording...")
    
    def stop_recording(self):
        """Stop recording inputs."""
        if not self.is_recording:
            return
        
        if self.recording_thread:
            self.recording_thread.stop()
            self.recording_thread.wait()
        
        self.is_recording = False
        self.record_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status_bar.showMessage(f"Recording stopped. {len(self.actions)} actions recorded.")
    
    def on_recording_finished(self):
        """Handle recording finished signal."""
        self.is_recording = False
        self.record_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
    
    def add_action(self, action: Dict):
        """Add an action to the list and update the table."""
        self.actions.append(action)
        self.update_table()
    
    def update_table(self):
        """Update the action table with current actions."""
        # Block signals to prevent recursion
        self.action_table.blockSignals(True)
        
        self.action_table.setRowCount(len(self.actions))
        
        for i, action in enumerate(self.actions):
            # Time column
            time_item = QTableWidgetItem(f"{action.get('time', 0.0):.3f}")
            time_item.setFlags(time_item.flags() | Qt.ItemIsEditable)
            self.action_table.setItem(i, 0, time_item)
            
            # Action column
            action_type = action.get('type', '')
            action_item = QTableWidgetItem(action_type)
            action_item.setFlags(action_item.flags() & ~Qt.ItemIsEditable)
            self.action_table.setItem(i, 1, action_item)
            
            # X/Key column (editable)
            if action_type == "key_press":
                key_item = QTableWidgetItem(str(action.get('key_code', 0)))
            else:
                key_item = QTableWidgetItem(str(action.get('x', 0)))
            key_item.setFlags(key_item.flags() | Qt.ItemIsEditable)
            self.action_table.setItem(i, 2, key_item)
            
            # Y/Details column (editable)
            if action_type == "key_press":
                details_item = QTableWidgetItem("")
            elif action_type in ["mouse_click", "mouse_move", "mouse_scroll"]:
                details_item = QTableWidgetItem(str(action.get('y', 0)))
            else:
                details_item = QTableWidgetItem("")
            details_item.setFlags(details_item.flags() | Qt.ItemIsEditable)
            self.action_table.setItem(i, 3, details_item)
        
        # Unblock signals
        self.action_table.blockSignals(False)
    
    def on_table_item_changed(self, item: QTableWidgetItem):
        """Handle table item editing."""
        row = item.row()
        col = item.column()
        
        if row >= len(self.actions):
            return
        
        action = self.actions[row]
        action_type = action.get('type', '')
        
        try:
            if col == 0:  # Time column
                new_time = float(item.text())
                action["time"] = new_time
                # Sort actions by time after editing
                self.actions.sort(key=lambda x: x.get("time", 0.0))
                self.update_table()
            
            elif col == 2:  # X/Key column
                if action_type == "key_press":
                    action["key_code"] = int(item.text())
                else:
                    action["x"] = int(item.text())
            
            elif col == 3:  # Y/Details column
                if action_type in ["mouse_click", "mouse_move", "mouse_scroll"]:
                    action["y"] = int(item.text())
                elif action_type == "mouse_scroll":
                    # Could also edit dx/dy here if needed
                    pass
        except ValueError:
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid number")
            self.update_table()
    
    def start_replay(self):
        """Start replaying recorded inputs."""
        if self.is_replaying:
            return
        
        if not self.actions:
            QMessageBox.warning(self, "No Actions", "No actions to replay. Please record some actions first.")
            return
        
        target_app = self.app_combo.currentText()
        if target_app == "(Any Application)":
            target_app = None
        
        repeat_count = self.repeat_spinbox.value()
        
        self.is_replaying = True
        # Use current actions (allows editing during pause)
        self.replay_thread = ReplayThread(self.actions, target_app, repeat_count)
        self.replay_thread.replay_status.connect(self.update_status)
        self.replay_thread.replay_paused.connect(self.on_replay_paused)
        self.replay_thread.replay_finished.connect(self.on_replay_finished)
        self.replay_thread.action_executing.connect(self.highlight_action)
        self.replay_thread.start()
        
        self.record_btn.setEnabled(False)
        self.replay_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.resume_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.action_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        self.status_bar.showMessage("Replaying...")
    
    def on_replay_paused(self, message: str):
        """Handle replay pause."""
        self.status_bar.showMessage(message)
        QMessageBox.warning(self, "Safety Pause", message)
    
    def stop_action(self):
        """Stop current action (recording or replaying)."""
        if self.is_recording:
            self.stop_recording()
        elif self.is_replaying:
            self.stop_replay()
    
    def stop_replay(self):
        """Stop replaying."""
        if not self.is_replaying:
            return
        
        if self.replay_thread:
            self.replay_thread.stop()
            self.replay_thread.wait()
        
        self.is_replaying = False
        self.clear_highlights()  # Clear highlight when stopped
        self.record_btn.setEnabled(True)
        self.replay_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.resume_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.status_bar.showMessage("Replay stopped.")
    
    def pause_replay(self):
        """Pause the replay."""
        if self.is_replaying and self.replay_thread:
            self.replay_thread.pause()
            self.pause_btn.setEnabled(False)
            self.resume_btn.setEnabled(True)
            self.status_bar.showMessage("Replay paused - you can now edit the actions")
    
    def resume_replay(self):
        """Resume the replay."""
        if self.is_replaying and self.replay_thread:
            # Update actions from table in case they were edited
            self.replay_thread.actions = self.actions
            self.replay_thread.resume()
            self.pause_btn.setEnabled(True)
            self.resume_btn.setEnabled(False)
            self.status_bar.showMessage("Replay resumed")
    
    def on_replay_finished(self):
        """Handle replay finished."""
        self.is_replaying = False
        self.clear_highlights()  # Clear highlight when replay finishes
        self.record_btn.setEnabled(True)
        self.replay_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.resume_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        if self.replay_thread:
            self.replay_thread.wait()
    
    def highlight_action(self, action_index: int):
        """Highlight the current action being executed in the table."""
        # Clear previous highlight
        if self.current_highlighted_row >= 0 and self.current_highlighted_row < self.action_table.rowCount():
            for col in range(self.action_table.columnCount()):
                item = self.action_table.item(self.current_highlighted_row, col)
                if item:
                    item.setBackground(Qt.white)
        
        # Highlight current row
        if 0 <= action_index < self.action_table.rowCount():
            self.current_highlighted_row = action_index
            highlight_color = Qt.yellow  # Bright yellow for visibility
            
            for col in range(self.action_table.columnCount()):
                item = self.action_table.item(action_index, col)
                if item:
                    item.setBackground(highlight_color)
                else:
                    # Create item if it doesn't exist
                    item = QTableWidgetItem("")
                    item.setBackground(highlight_color)
                    self.action_table.setItem(action_index, col, item)
            
            # Scroll to the highlighted row
            self.action_table.scrollToItem(
                self.action_table.item(action_index, 0),
                QAbstractItemView.EnsureVisible
            )
            # Select the row for better visibility
            self.action_table.selectRow(action_index)
    
    def clear_highlights(self):
        """Clear all highlights from the table."""
        if self.current_highlighted_row >= 0 and self.current_highlighted_row < self.action_table.rowCount():
            for col in range(self.action_table.columnCount()):
                item = self.action_table.item(self.current_highlighted_row, col)
                if item:
                    item.setBackground(Qt.white)
        self.current_highlighted_row = -1
        self.action_table.clearSelection()
    
    def update_status(self, message: str):
        """Update status bar message."""
        self.status_bar.showMessage(message)
    
    def import_from_json(self):
        """Import actions from JSON file."""
        if self.is_recording or self.is_replaying:
            QMessageBox.warning(self, "Cannot Import", "Please stop recording or replaying before importing.")
            return
        
        from PySide6.QtWidgets import QFileDialog
        
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Import from JSON",
            "",
            "JSON Files (*.json);;All Files (*)"
        )
        
        if filename:
            try:
                with open(filename, 'r') as f:
                    imported_actions = json.load(f)
                
                # Validate that it's a list of action dictionaries
                if not isinstance(imported_actions, list):
                    raise ValueError("JSON file must contain a list of actions")
                
                # Validate each action has required fields
                for i, action in enumerate(imported_actions):
                    if not isinstance(action, dict):
                        raise ValueError(f"Action {i} is not a dictionary")
                    if "type" not in action:
                        raise ValueError(f"Action {i} is missing 'type' field")
                    if "time" not in action:
                        raise ValueError(f"Action {i} is missing 'time' field")
                
                # Sort actions by time to ensure correct order
                imported_actions.sort(key=lambda x: x.get("time", 0.0))
                
                # Replace current actions
                self.actions = imported_actions
                self.update_table()
                
                QMessageBox.information(
                    self, 
                    "Import Successful", 
                    f"Imported {len(self.actions)} actions from {filename}"
                )
                self.status_bar.showMessage(f"Imported {len(self.actions)} actions from {filename}")
            except json.JSONDecodeError as e:
                QMessageBox.critical(self, "Import Failed", f"Invalid JSON file: {str(e)}")
            except ValueError as e:
                QMessageBox.critical(self, "Import Failed", f"Invalid action format: {str(e)}")
            except Exception as e:
                QMessageBox.critical(self, "Import Failed", f"Failed to import: {str(e)}")
    
    def export_to_json(self):
        """Export actions to JSON file."""
        if not self.actions:
            QMessageBox.warning(self, "No Actions", "No actions to export.")
            return
        
        from PySide6.QtWidgets import QFileDialog
        
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Export to JSON",
            f"macro_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            "JSON Files (*.json)"
        )
        
        if filename:
            try:
                with open(filename, 'w') as f:
                    json.dump(self.actions, f, indent=2)
                QMessageBox.information(self, "Export Successful", f"Actions exported to {filename}")
                self.status_bar.showMessage(f"Exported {len(self.actions)} actions to {filename}")
            except Exception as e:
                QMessageBox.critical(self, "Export Failed", f"Failed to export: {str(e)}")
    
    def closeEvent(self, event):
        """Handle window close event."""
        if self.is_recording and self.recording_thread:
            self.recording_thread.stop()
            # Wait with timeout to prevent hanging
            if not self.recording_thread.wait(2000):  # 2 second timeout
                self.recording_thread.terminate()
                self.recording_thread.wait(1000)
        
        if self.is_replaying and self.replay_thread:
            self.replay_thread.stop()
            # Wait with timeout to prevent hanging
            if not self.replay_thread.wait(2000):  # 2 second timeout
                self.replay_thread.terminate()
                self.replay_thread.wait(1000)
        
        event.accept()


def main():
    """Main entry point."""
    app = QApplication(sys.argv)
    window = MacroRecorderApp()
    
    # Handle Ctrl+C gracefully
    def signal_handler(sig, frame):
        if window.is_recording and window.recording_thread:
            window.recording_thread.stop()
        if window.is_replaying and window.replay_thread:
            window.replay_thread.stop()
        window.close()
        app.quit()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
