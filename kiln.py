#!/usr/bin/env python3
"""Inboxkiln: cold domains in, warm Google Workspace inboxes out. No mailbox logins.

    python3 kiln.py -h
    python3 kiln.py plan --leads 5000 --touches 3 --days 30
"""
from engine.cli import main

if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
