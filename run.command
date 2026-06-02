#!/bin/zsh
cd "$(dirname "$0")"
"/Library/Frameworks/Python.framework/Versions/3.13/bin/python3" flow_math_app.py || python3 flow_math_app.py
