#!/usr/bin/env python3
"""Habit Hero server.

Phase 1 core app: schema, auth, RPG rules, quest/habit/goal/fitness/reward
management, backlog, GM actions, dashboard compatibility layer.

Run: python heroes.py
"""
import os
import sys

PORT = int(os.environ.get("HABIT_HERO_PORT", "8097"))
DATA_DIR = os.environ.get("HABIT_HERO_DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
DB_PATH = os.path.join(DATA_DIR, "habithero.db")

if __name__ == "__main__":
    print(f"Habit Hero coming soon on port {PORT}")
    sys.exit(0)
