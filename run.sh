#!/bin/bash

source venv/bin/activate

nohup python odid_slip_reader.py -p /dev/ttyDRI --init "2A0A0A" > output.log 2L>&1 &
