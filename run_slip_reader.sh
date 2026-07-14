#!/bin/bash
# Invoked by the systemd service. Argument: kernel device name (e.g. ttyUSB0)
DEVICE="/dev/$1"
OUTPUT_DIR="/home/pi/dev/dronetag/rider-logs"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOG_FILE="${OUTPUT_DIR}/${TIMESTAMP}_$1.log"
exec "/home/pi/dev/dronetag/rider-connect-demo/venv/bin/python" "/home/pi/dev/dronetag/rider-connect-demo/odid_slip_reader.py"     -p "$DEVICE" --init "2A0A0A" --storage "/home/pi/dev/dronetag/rider-logs" >> "$LOG_FILE" 2>&1
