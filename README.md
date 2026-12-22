# ScreenFit

**A small web app that holds you to a daily screen-time budget you set yourself.**

Summer break leads to doomscrolling. I had tried Opal, a phone app blocker, and wanted something that worked without my
phone. ScreenFit is the earliest app on my GitHub: accounts, a database, a scoring rule and a nightly nudge.

## What it does

- **Budget:** choose categories and a daily limit in minutes for each.
- **Track:** start and stop a timer. Starting a new session ends the last one.
- **Score:** full marks while you are within budget. Over it, the score is budget divided by actual use, so double your limit scores 50.
- **Check in:** confirm each day whether you kept to it, and see your last seven days.
- **Reminder:** `notify_checkin.py` sends a macOS notification if you haven't checked in. Schedule it nightly with `cron` or a LaunchAgent.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py        # then open http://127.0.0.1:5000
```

Set `SCREENFIT_SECRET_KEY` to any long random string to stay signed in when the app restarts.

To run the tests: `pip install pytest && python -m pytest -q`

## Layout

| File | Purpose |
|---|---|
| `app.py` | Flask routes, sign-in and scoring |
| `database.py` | SQLite tables |
| `templates/` | Pages, styled with Tailwind |
| `notify_checkin.py` | macOS reminder |
| `tests/` | End-to-end tests through the web routes |

## Limitations

- Time is logged by hand with a timer. It does not read your real device usage.
- It is meant to run on your own machine. The forms have no CSRF protection, so don't host it publicly as it is.
