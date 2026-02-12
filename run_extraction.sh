#!/bin/bash
# Wrapper script to run the extraction from a shortcut.
# You can bind this script to a custom keyboard shortcut.

# Ensure we are in the correct directory
cd "$(dirname "$0")"

# Activate environment and run script
./venv/bin/python extract.py

# Optional: Send a notification when done (requires notify-send)
if command -v notify-send &> /dev/null; then
    notify-send "Extraction Complete" "Check your Downloads folder."
fi
