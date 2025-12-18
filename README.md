# Cross-Platform Macro Recorder

A Python application using PySide6 that records and replays mouse/keyboard inputs with platform-specific native implementations for macOS and Windows.

## Features

- **Cross-Platform**: Works on macOS and Windows with native implementations
- **Safe Replay**: Automatically pauses replay if the target application is not running
- **Window Tracking**: Dropdown list of all currently open windows/applications
- **Action Log**: Table view showing all recorded actions with time, type, and details
- **Editable Actions**: Double-click any row to edit timestamps, coordinates, or key values
- **Visual Feedback**: Highlights current action during replay with auto-scrolling
- **Pause/Resume**: Pause replay to edit actions, then resume
- **Repeat**: Replay macros multiple times (1-9999)
- **Threading**: Recording and replaying run in separate threads to keep the GUI responsive
- **JSON Import/Export**: Save and load recorded actions

## Architecture

The codebase is modular and organized for easy maintenance:

- `platform_utils.py` - Platform detection utilities
- `window_manager.py` - Cross-platform window/application management
- `recorder_base.py` - Base class for recorders
- `recorder_macos.py` - macOS recording (Quartz CGEventTap)
- `recorder_windows.py` - Windows recording (pynput)
- `replayer_base.py` - Base class for replayers
- `replayer_macos.py` - macOS replay (Quartz CGEvent)
- `replayer_windows.py` - Windows replay (pynput)
- `recorder_factory.py` - Factory pattern for creating platform-specific instances
- `macro_recorder.py` - Main application UI

## Installation

### macOS

1. Create a virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Grant Accessibility permissions:
   - Run the application once
   - It will prompt you to open System Preferences
   - Enable the application in Privacy & Security > Accessibility

### Windows

1. Create a virtual environment:
```bash
python -m venv venv
venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

1. Run the application:
```bash
python macro_recorder.py
```

2. **Select Target Application**: Choose the application from the dropdown (or select "(Any Application)" to record regardless of focus)

3. **Record Actions**:
   - Click "Record" to start recording
   - Perform your mouse/keyboard actions
   - Click "Stop" when finished

4. **Edit Actions** (optional):
   - Double-click any row in the table to edit:
     - Time column: Edit the timestamp
     - X/Key column: Edit coordinates or key codes
     - Y/Details column: Edit Y coordinates

5. **Replay Actions**:
   - Set repeat count (default: 1)
   - Click "Replay" to start replaying
   - The current action will be highlighted in yellow
   - Use "Pause" to edit actions during replay
   - Use "Resume" to continue
   - Use "Stop" to stop replaying

6. **Import/Export**: Use "Import from JSON" or "Export to JSON" to save/load macros

## Data Format

Actions are stored as JSON-compatible dictionaries:

```json
{
  "time": 0.45,
  "type": "mouse_click",
  "x": 100,
  "y": 200,
  "button": "left"
}
```

```json
{
  "time": 1.10,
  "type": "key_press",
  "key": "enter"
}
```

## Platform-Specific Notes

### macOS
- Uses native Quartz CGEventTap for recording (most stable)
- Uses Quartz CGEvent for replay (works with games)
- Requires Accessibility permissions

### Windows
- Uses pynput library for both recording and replay
- No special permissions required
- Works with most applications and games

## Requirements

- Python 3.7+
- PySide6 (GUI framework)
- Platform-specific:
  - macOS: pyobjc (for Quartz/AppKit APIs)
  - Windows: pynput, pygetwindow

## Safety Features

- **App Running Check**: Before every action during replay, verifies that the target app is running
- **Automatic Pause**: If the app isn't running, replay immediately pauses
- **Resume**: Replay automatically resumes when the app is running again
