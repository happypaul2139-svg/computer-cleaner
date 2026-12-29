#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -I -c 'import sys,runpy,os;sys.path.insert(0,os.path.abspath("scripts"));runpy.run_path("scripts/cleaner.py",run_name="__main__")' "$@"
