"""
Cross-Platform Macro Recorder
Records and replays mouse/keyboard inputs with platform-specific implementations.
"""

import sys
import json
import signal
from typing import List, Dict, Optional
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QTableWidget, QTableWidgetItem, QPushButton, QLabel,
    QStatusBar, QMessageBox, QHeaderView, QAbstractItemView, QSpinBox, QFileDialog
)
from PySide6.QtCore import QThread, Signal, Qt, QTimer

# Platform-specific modules
from platform_utils import IS_MACOS, IS_WINDOWS, get_platform
from window_manager import get_running_applications, check_permissions, request_permissions
from recorder_factory import create_recorder, create_replayer
from recorder_base import BaseRecorder
from replayer_base import BaseReplayer


class MacroRecorderApp(QMainWindow):
    """Main application window."""
    
    def __init__(self):
        super().__init__()
        self.actions: List[Dict] = []
        self.recording_thread: Optional[BaseRecorder] = None
        self.replay_thread: Optional[BaseReplayer] = None
        self.is_recording = False
        self.is_replaying = False
        self.current_highlighted_row = -1
        
        # Check permissions
        has_permission, message = check_permissions()
        if not has_permission:
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Warning)
            msg.setWindowTitle("Permission Required")
            msg.setText(message)
            if IS_MACOS:
                msg.setInformativeText("Click 'Open System Preferences' to grant permissions, then restart the application.")
                msg.addButton("Open System Preferences", QMessageBox.AcceptRole)
                msg.addButton("Cancel", QMessageBox.RejectRole)
                if msg.exec() == 0:
                    request_permissions()
            else:
                msg.addButton("OK", QMessageBox.AcceptRole)
                msg.exec()
            if not has_permission:
                return
        
        self.init_ui()
        self.refresh_app_list()
        
        # Timer to periodically refresh app list
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_app_list)
        self.refresh_timer.start(3000)
    
    def init_ui(self):
        """Initialize the user interface."""
        platform_name = get_platform().title()
        self.setWindowTitle(f"Cross-Platform Macro Recorder ({platform_name})")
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
            app_names = get_running_applications()
            current_selection = self.app_combo.currentText()
            self.app_combo.clear()
            self.app_combo.addItem("(Any Application)")
            self.app_combo.addItems(sorted(set(app_names)))
            
            index = self.app_combo.findText(current_selection)
            if index >= 0:
                self.app_combo.setCurrentIndex(index)
        except Exception as e:
            self.status_bar.showMessage(f"Error refreshing apps: {str(e)}")
    
    def start_recording(self):
        """Start recording inputs."""
        if self.is_recording:
            return
        
        has_permission, message = check_permissions()
        if not has_permission:
            QMessageBox.warning(self, "Permissions Required", message)
            if IS_MACOS:
                request_permissions()
            return
        
        target_app = self.app_combo.currentText()
        if target_app == "(Any Application)":
            target_app = None
        
        self.is_recording = True
        self.actions.clear()
        self.update_table()
        
        self.recording_thread = create_recorder(target_app)
        if not self.recording_thread:
            QMessageBox.critical(self, "Error", f"Recording not supported on {get_platform()}")
            self.is_recording = False
            return
        
        self.recording_thread.action_recorded.connect(self.add_action)
        self.recording_thread.recording_finished.connect(self.on_recording_finished)
        self.recording_thread.start()
        
        self.record_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_bar.showMessage("Recording...")
    
    def stop_action(self):
        """Stop current action (recording or replaying)."""
        if self.is_recording:
            self.stop_recording()
        elif self.is_replaying:
            self.stop_replay()
    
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
                key_value = action.get('key', action.get('key_code', 0))
                key_item = QTableWidgetItem(str(key_value))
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
                self.actions.sort(key=lambda x: x.get("time", 0.0))
                self.update_table()
            elif col == 2:  # X/Key column
                if action_type == "key_press":
                    action["key"] = item.text()
                else:
                    action["x"] = int(item.text())
            elif col == 3:  # Y/Details column
                if action_type in ["mouse_click", "mouse_move", "mouse_scroll"]:
                    action["y"] = int(item.text())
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
        self.replay_thread = create_replayer(self.actions, target_app, repeat_count)
        if not self.replay_thread:
            QMessageBox.critical(self, "Error", f"Replay not supported on {get_platform()}")
            self.is_replaying = False
            return
        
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
    
    def stop_replay(self):
        """Stop replaying."""
        if not self.is_replaying:
            return
        
        if self.replay_thread:
            self.replay_thread.stop()
            self.replay_thread.wait()
        
        self.is_replaying = False
        self.clear_highlights()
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
            self.replay_thread.actions = self.actions
            self.replay_thread.resume()
            self.pause_btn.setEnabled(True)
            self.resume_btn.setEnabled(False)
            self.status_bar.showMessage("Replay resumed")
    
    def on_replay_paused(self, message: str):
        """Handle replay pause."""
        self.status_bar.showMessage(message)
        QMessageBox.warning(self, "Safety Pause", message)
    
    def on_replay_finished(self):
        """Handle replay finished."""
        self.is_replaying = False
        self.clear_highlights()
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
            highlight_color = Qt.yellow
            
            for col in range(self.action_table.columnCount()):
                item = self.action_table.item(action_index, col)
                if item:
                    item.setBackground(highlight_color)
                else:
                    item = QTableWidgetItem("")
                    item.setBackground(highlight_color)
                    self.action_table.setItem(action_index, col, item)
            
            self.action_table.scrollToItem(
                self.action_table.item(action_index, 0),
                QAbstractItemView.EnsureVisible
            )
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
                
                if not isinstance(imported_actions, list):
                    raise ValueError("JSON file must contain a list of actions")
                
                for i, action in enumerate(imported_actions):
                    if not isinstance(action, dict):
                        raise ValueError(f"Action {i} is not a dictionary")
                    if "type" not in action:
                        raise ValueError(f"Action {i} is missing 'type' field")
                    if "time" not in action:
                        raise ValueError(f"Action {i} is missing 'time' field")
                
                imported_actions.sort(key=lambda x: x.get("time", 0.0))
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
            self.recording_thread.wait(2000)
        
        if self.is_replaying and self.replay_thread:
            self.replay_thread.stop()
            self.replay_thread.wait(2000)
        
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
