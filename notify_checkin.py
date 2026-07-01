#!/usr/bin/env python3
"""Fires a macOS notification if today's self-regulation check-in is missing.

Run daily at 22:00 by the com.screenfit.checkin-reminder LaunchAgent.
"""
import sqlite3
import subprocess
from datetime import date
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / 'screentime.db'


def missing_checkins():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    today = date.today().isoformat()

    users = conn.execute('SELECT id, username FROM users').fetchall()
    pending = []
    for u in users:
        has_budget = conn.execute(
            'SELECT 1 FROM budgets WHERE user_id = ? LIMIT 1', (u['id'],)
        ).fetchone()
        if not has_budget:
            continue
        already_checked_in = conn.execute(
            'SELECT 1 FROM checkins WHERE user_id = ? AND date = ?', (u['id'], today)
        ).fetchone()
        if not already_checked_in:
            pending.append(u['username'])
    conn.close()
    return pending


NOTIFY_SCRIPT = '''
on run argv
    display notification (item 1 of argv) with title (item 2 of argv) sound name "Glass"
end run
'''


def notify(usernames):
    names = ', '.join(usernames)
    message = f'Check-in not logged for: {names}. Confirm at 127.0.0.1:5000/checkin'
    subprocess.run(
        ['osascript', '-e', NOTIFY_SCRIPT, message, 'SCREENFIT — SELF-REGULATION'],
        check=False,
    )


if __name__ == '__main__':
    pending = missing_checkins()
    if pending:
        notify(pending)
