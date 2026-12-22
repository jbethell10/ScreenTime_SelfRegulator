import functools
import os
import secrets
from datetime import date, datetime, timedelta

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db, init_db

app = Flask(__name__)
# Set SCREENFIT_SECRET_KEY to stay signed in across restarts. Without it each run
# gets a fresh random key, so no usable key ever lives in the repository.
app.secret_key = os.environ.get('SCREENFIT_SECRET_KEY') or secrets.token_hex(32)


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def login_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def category_score(actual, budget):
    if budget == 0:
        return 100
    if actual <= budget:
        return 100
    return round(budget / actual * 100)


def _day_stats(db, user_id, day):
    budgets = db.execute(
        'SELECT * FROM budgets WHERE user_id = ? ORDER BY category', (user_id,)
    ).fetchall()
    day_sessions = db.execute(
        'SELECT * FROM sessions WHERE user_id = ? AND date = ? AND ended_at IS NOT NULL',
        (user_id, day),
    ).fetchall()

    usage = {}
    for s in day_sessions:
        usage[s['category']] = usage.get(s['category'], 0) + (s['duration_minutes'] or 0)

    stats = []
    for b in budgets:
        cat = b['category']
        budget_mins = b['minutes_per_day']
        used_mins = usage.get(cat, 0)
        score = category_score(used_mins, budget_mins)
        pct = min(100, round(used_mins / budget_mins * 100)) if budget_mins > 0 else 0
        stats.append({
            'category': cat,
            'budget': budget_mins,
            'used': round(used_mins, 1),
            'score': score,
            'over': used_mins > budget_mins,
            'pct': pct,
        })
    return stats


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------

@app.route('/')
def index():
    return redirect(url_for('home') if 'user_id' in session else url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        db.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('home'))
        error = 'Invalid username or password'
    return render_template('login.html', error=error)


@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        if not username or not password:
            error = 'Username and password are required'
        else:
            db = get_db()
            try:
                db.execute(
                    'INSERT INTO users (username, password_hash) VALUES (?, ?)',
                    (username, generate_password_hash(password)),
                )
                db.commit()
                user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
                session['user_id'] = user['id']
                session['username'] = user['username']
                db.close()
                return redirect(url_for('budget'))
            except Exception:
                error = 'Username already taken'
                db.close()
    return render_template('register.html', error=error)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------

@app.route('/budget', methods=['GET', 'POST'])
@login_required
def budget():
    db = get_db()
    if request.method == 'POST':
        categories = request.form.getlist('category')
        minutes = request.form.getlist('minutes')
        db.execute('DELETE FROM budgets WHERE user_id = ?', (session['user_id'],))
        for cat, mins in zip(categories, minutes):
            cat = cat.strip()
            if cat and mins:
                try:
                    db.execute(
                        'INSERT OR REPLACE INTO budgets (user_id, category, minutes_per_day) VALUES (?, ?, ?)',
                        (session['user_id'], cat, int(mins)),
                    )
                except ValueError:
                    pass
        db.commit()
        db.close()
        return redirect(url_for('home'))

    budgets = db.execute(
        'SELECT * FROM budgets WHERE user_id = ? ORDER BY category',
        (session['user_id'],),
    ).fetchall()
    db.close()
    return render_template('budget.html', budgets=budgets, username=session['username'])


# ---------------------------------------------------------------------------
# Home
# ---------------------------------------------------------------------------

@app.route('/home')
@login_required
def home():
    db = get_db()
    today = date.today().isoformat()

    budgets = db.execute(
        'SELECT * FROM budgets WHERE user_id = ? ORDER BY category',
        (session['user_id'],),
    ).fetchall()

    active_session = db.execute(
        'SELECT * FROM sessions WHERE user_id = ? AND ended_at IS NULL',
        (session['user_id'],),
    ).fetchone()

    checked_in = db.execute(
        'SELECT * FROM checkins WHERE user_id = ? AND date = ?',
        (session['user_id'], today),
    ).fetchone()

    stats = _day_stats(db, session['user_id'], today)
    db.close()

    overall_score = round(sum(s['score'] for s in stats) / len(stats)) if stats else 0

    return render_template(
        'home.html',
        stats=stats,
        overall_score=overall_score,
        active_session=active_session,
        budgets=budgets,
        username=session['username'],
        today=today,
        checked_in=checked_in,
    )


# ---------------------------------------------------------------------------
# Session control
# ---------------------------------------------------------------------------

def _stop_active(db, user_id):
    active = db.execute(
        'SELECT * FROM sessions WHERE user_id = ? AND ended_at IS NULL', (user_id,)
    ).fetchone()
    if active:
        ended_at = datetime.now().isoformat()
        started = datetime.fromisoformat(active['started_at'])
        duration = (datetime.fromisoformat(ended_at) - started).total_seconds() / 60
        db.execute(
            'UPDATE sessions SET ended_at = ?, duration_minutes = ? WHERE id = ?',
            (ended_at, duration, active['id']),
        )


@app.route('/start', methods=['POST'])
@login_required
def start():
    category = request.form['category']
    db = get_db()
    _stop_active(db, session['user_id'])
    db.execute(
        'INSERT INTO sessions (user_id, category, started_at, date) VALUES (?, ?, ?, ?)',
        (session['user_id'], category, datetime.now().isoformat(), date.today().isoformat()),
    )
    db.commit()
    db.close()
    return redirect(url_for('home'))


@app.route('/stop', methods=['POST'])
@login_required
def stop():
    db = get_db()
    _stop_active(db, session['user_id'])
    db.commit()
    db.close()
    return redirect(url_for('home'))


# ---------------------------------------------------------------------------
# Self-regulation check-in
# ---------------------------------------------------------------------------

@app.route('/checkin', methods=['GET', 'POST'])
@login_required
def checkin():
    db = get_db()
    today = date.today().isoformat()

    if request.method == 'POST':
        stats = _day_stats(db, session['user_id'], today)
        complied = 1 if stats and not any(s['over'] for s in stats) else 0
        db.execute(
            'INSERT OR REPLACE INTO checkins (user_id, date, complied, confirmed_at) VALUES (?, ?, ?, ?)',
            (session['user_id'], today, complied, datetime.now().isoformat()),
        )
        db.commit()
        db.close()
        return redirect(url_for('checkin'))

    stats = _day_stats(db, session['user_id'], today)
    existing = db.execute(
        'SELECT * FROM checkins WHERE user_id = ? AND date = ?',
        (session['user_id'], today),
    ).fetchone()
    db.close()

    violations = [s for s in stats if s['over']]

    return render_template(
        'checkin.html',
        stats=stats,
        violations=violations,
        compliant=len(violations) == 0,
        existing=existing,
        today=today,
        username=session['username'],
    )


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------

@app.route('/history')
@login_required
def history():
    db = get_db()
    today = date.today()

    budgets = db.execute(
        'SELECT * FROM budgets WHERE user_id = ?', (session['user_id'],)
    ).fetchall()

    days = []
    for i in range(7):
        d = (today - timedelta(days=i)).isoformat()
        day_sessions = db.execute(
            'SELECT * FROM sessions WHERE user_id = ? AND date = ? AND ended_at IS NOT NULL',
            (session['user_id'], d),
        ).fetchall()

        usage = {}
        for s in day_sessions:
            usage[s['category']] = usage.get(s['category'], 0) + (s['duration_minutes'] or 0)

        scores = [category_score(usage.get(b['category'], 0), b['minutes_per_day']) for b in budgets]
        score = round(sum(scores) / len(scores)) if scores else 0
        total_mins = round(sum(usage.values()), 1)

        if i == 0:
            label = 'Today'
        elif i == 1:
            label = 'Yesterday'
        else:
            label = (today - timedelta(days=i)).strftime('%A')

        days.append({'date': d, 'label': label, 'score': score, 'total_mins': total_mins})

    db.close()
    return render_template('history.html', days=days, username=session['username'])


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    init_db()
    app.run(debug=os.environ.get('SCREENFIT_DEBUG') == '1', port=5000)
