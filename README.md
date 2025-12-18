# Secure Targeted Macro Recorder

A Python application using PySide6 that records and replays mouse/keyboard inputs only when a specific application is focused.

## Features

- **Safe Replay**: Automatically pauses replay if the active window doesn't match the selected target window
- **Window Tracking**: Dropdown list of all currently open windows (refreshes every 2 seconds)
- **Action Log**: Table view showing all recorded actions with time, type, and details
- **Editable Actions**: Double-click any row to edit timestamps, coordinates, or key values
- **Threading**: Recording and replaying run in separate threads to keep the GUI responsive
- **JSON Export**: Export recorded actions to JSON files for later use

## Installation

1. Create a virtual environment (recommended):
```bash
python3.14 -m venv venv
```

2. Activate the virtual environment:
```bash
source venv/bin/activate
```

3. Install the required dependencies:
```bash
pip install -r requirements.txt
```

## Usage

1. Activate the virtual environment (if not already activated):
```bash
source venv/bin/activate
```

2. Run the application:
```bash
python macro_recorder.py
```

Alternatively, you can run it directly with the venv Python:
```bash
./venv/bin/python macro_recorder.py
```

2. **Select Target Window**: Choose the application window from the dropdown (or select "(Any Window)" to record regardless of focus)

3. **Record Actions**:
   - Click "Record" to start recording
   - Perform your mouse/keyboard actions
   - Click "Stop" when finished

4. **Edit Actions** (optional):
   - Double-click any row in the table to edit:
     - Time column: Edit the timestamp
     - Details column: Edit coordinates, keys, or button values (format: `x=100, y=200, button=left`)

5. **Replay Actions**:
   - Click "Replay" to start replaying
   - The application will automatically pause if the active window doesn't match the target
   - Status bar shows progress: `[Replaying] Step 5/20: Click at (120, 500)`

6. **Export to JSON**: Click "Export to JSON" to save your recorded actions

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

## Safety Features

- **Window Focus Check**: Before every action during replay, the application verifies that the target window is active
- **Automatic Pause**: If the window doesn't match, replay immediately pauses and shows a warning
- **Resume**: Replay automatically resumes when the correct window is focused again

## Requirements

- Python 3.7+
- PySide6
- pynput
- pygetwindow

