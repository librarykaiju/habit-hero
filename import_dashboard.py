#!/usr/bin/env python3
"""One-time import from family-dashboard SQLite + settings.json people list."""
import json
import os
import sqlite3
import sys


def import_dashboard(family_db_path, settings_json_path):
    """Read family.db and settings.json, populate habithero.db."""
    raise NotImplementedError("Import not implemented yet.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: python import_dashboard.py family.db settings.json")
        sys.exit(1)
    import_dashboard(sys.argv[1], sys.argv[2])
