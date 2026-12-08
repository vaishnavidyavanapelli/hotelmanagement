from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3, os
from functools import wraps
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'hotel.db')
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change-this-secret-key')
ROOM_TYPES = {
    'single_ac': 'Single AC', 'single_non_ac': 'Single Non-AC',
    'double_ac': 'Double AC', 'double_non_ac': 'Double Non-AC'
}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def init_db():
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS rooms (
          id INTEGER PRIMARY KEY AUTOINCREMENT, room_number TEXT UNIQUE NOT NULL,
          room_type TEXT NOT NULL, price REAL NOT NULL CHECK(price >= 0),
          status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available','occupied'))
        );
        CREATE TABLE IF NOT EXISTS bookings (
          id INTEGER PRIMARY KEY AUTOINCREMENT, customer_name TEXT NOT NULL,
          phone TEXT NOT NULL, place TEXT NOT NULL, members INTEGER NOT NULL,
          room_id INTEGER NOT NULL REFERENCES rooms(id), duration INTEGER NOT NULL,
          check_in TEXT NOT NULL, total_bill REAL NOT NULL, paid_amount REAL NOT NULL,
          status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','checked_out')),
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS payments (
          id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL REFERENCES bookings(id),
          amount REAL NOT NULL, paid_at TEXT NOT NULL
        );
        ''')

def manager_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('manager'):
            flash('Please log in as manager.', 'warning')
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapped

@app.route('/')
def dashboard():
    with db() as con:
        total = con.execute('SELECT COUNT(*) FROM rooms').fetchone()[0]
        available = con.execute("SELECT COUNT(*) FROM rooms WHERE status='available'").fetchone()[0]
        occupied = total - available
        active = con.execute("SELECT COUNT(*) FROM bookings WHERE status='active'").fetchone()[0]
        revenue = con.execute('SELECT COALESCE(SUM(paid_amount),0) FROM bookings').fetchone()[0]
        due = con.execute("SELECT COALESCE(SUM(total_bill-paid_amount),0) FROM bookings WHERE status='active'").fetchone()[0]
        recent = con.execute('''SELECT b.*, r.room_number, r.room_type FROM bookings b JOIN rooms r ON r.id=b.room_id
                                ORDER BY b.id DESC LIMIT 8''').fetchall()
        counts = con.execute('''SELECT room_type, COUNT(*) total,
          SUM(CASE WHEN status='available' THEN 1 ELSE 0 END) available,
          MIN(price) price FROM rooms GROUP BY room_type''').fetchall()
    return render_template('dashboard.html', total=total, available=available, occupied=occupied,
                           active=active, revenue=revenue, due=due, recent=recent, counts=counts,
                           room_types=ROOM_TYPES)

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        # Demo credentials; change before deployment.
        if request.form.get('username') == 'admin' and request.form.get('password') == 'admin123':
            session['manager'] = True
            flash('Welcome, manager!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid manager username or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/configure', methods=['GET','POST'])
@manager_required
def configure():
    if request.method == 'POST':
        try:
            plans = {}
            total = 0
            for key in ROOM_TYPES:
                count = int(request.form.get('count_'+key, 0))
                price = float(request.form.get('price_'+key, 0))
                if count < 0 or price < 0: raise ValueError
                plans[key] = (count, price)
                total += count
            if total <= 0: raise ValueError
            with db() as con:
                # Prevent reconfiguration from deleting occupied rooms or booking history.
                occupied = con.execute("SELECT COUNT(*) FROM rooms WHERE status='occupied'").fetchone()[0]
                if occupied:
                    flash('Checkout all occupied rooms before changing room inventory.', 'danger')
                    return redirect(url_for('configure'))
                if con.execute('SELECT COUNT(*) FROM bookings').fetchone()[0]:
                    flash('Room inventory is locked after the first booking to preserve booking history.', 'warning')
                    return redirect(url_for('configure'))
                con.execute('DELETE FROM rooms')
                prefixes = {'single_ac':'S-AC-', 'single_non_ac':'S-NAC-', 'double_ac':'D-AC-', 'double_non_ac':'D-NAC-'}
                for key, (count, price) in plans.items():
                    for i in range(1, count+1):
                        con.execute('INSERT INTO rooms(room_number,room_type,price) VALUES(?,?,?)',
                                    (f'{prefixes[key]}{i:02d}', key, price))
            flash(f'Hotel configured successfully with {total} rooms.', 'success')
            return redirect(url_for('dashboard'))
        except (ValueError, TypeError):
            flash('Enter valid non-negative room counts and prices. At least one room is required.', 'danger')
    with db() as con:
        existing = {r['room_type']: r for r in con.execute('SELECT room_type, COUNT(*) count, MIN(price) price FROM rooms GROUP BY room_type')}
    return render_template('configure.html', room_types=ROOM_TYPES, existing=existing)

@app.route('/rooms')
def rooms():
    status = request.args.get('status', 'all')
    query = 'SELECT * FROM rooms'
    args = []
    if status in ('available','occupied'):
        query += ' WHERE status=?'; args.append(status)
    query += ' ORDER BY room_type, room_number'
    with db() as con: rows = con.execute(query, args).fetchall()
    return render_template('rooms.html', rooms=rows, room_types=ROOM_TYPES, status=status)

@app.route('/book', methods=['GET','POST'])
def book():
    if request.method == 'POST':
        try:
            name = request.form['customer_name'].strip(); phone = request.form['phone'].strip()
            place = request.form['place'].strip(); members = int(request.form['members'])
            room_id = int(request.form['room_id']); duration = int(request.form['duration'])
            paid = float(request.form['paid_amount'])
            if not name or not phone or not place or members < 1 or duration < 1 or paid < 0: raise ValueError
            with db() as con:
                # Atomic conditional update prevents two customers booking the same room.
                room = con.execute("SELECT * FROM rooms WHERE id=? AND status='available'", (room_id,)).fetchone()
                if not room:
                    flash('Sorry, this room is no longer available. Please choose another.', 'danger')
                    return redirect(url_for('book'))
                total = round(room['price'] * duration, 2)
                if paid > total: raise ValueError
                cur = con.execute("UPDATE rooms SET status='occupied' WHERE id=? AND status='available'", (room_id,))
                if cur.rowcount != 1:
                    flash('Room was just booked by another customer. Select another room.', 'danger')
                    return redirect(url_for('book'))
                cur = con.execute('''INSERT INTO bookings(customer_name,phone,place,members,room_id,duration,check_in,total_bill,paid_amount,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?)''', (name,phone,place,members,room_id,duration,datetime.now().strftime('%Y-%m-%d'),total,paid,datetime.now().isoformat(timespec='seconds')))
                if paid > 0: con.execute('INSERT INTO payments(booking_id,amount,paid_at) VALUES(?,?,?)', (cur.lastrowid,paid,datetime.now().isoformat(timespec='seconds')))
            flash(f'Booking confirmed! Total bill: ₹{total:.2f}; due: ₹{total-paid:.2f}.', 'success')
            return redirect(url_for('bookings'))
        except (ValueError, KeyError, TypeError):
            flash('Please enter valid customer, room, duration and payment details. Paid amount cannot exceed the bill.', 'danger')
    with db() as con: available = con.execute("SELECT * FROM rooms WHERE status='available' ORDER BY room_type,room_number").fetchall()
    return render_template('book.html', rooms=available, room_types=ROOM_TYPES)

@app.route('/bookings')
@manager_required
def bookings():
    with db() as con:
        rows = con.execute('''SELECT b.*,r.room_number,r.room_type,r.price FROM bookings b JOIN rooms r ON r.id=b.room_id
                              ORDER BY b.id DESC''').fetchall()
    return render_template('bookings.html', bookings=rows, room_types=ROOM_TYPES)

@app.route('/payment/<int:booking_id>', methods=['POST'])
@manager_required
def payment(booking_id):
    try: amount = float(request.form.get('amount', 0))
    except ValueError: amount = -1
    with db() as con:
        booking = con.execute("SELECT * FROM bookings WHERE id=? AND status='active'", (booking_id,)).fetchone()
        if not booking:
            flash('Active booking not found.', 'danger')
        elif amount <= 0 or amount > round(booking['total_bill']-booking['paid_amount'],2):
            flash('Enter a payment greater than zero and no more than the outstanding due.', 'danger')
        else:
            con.execute('UPDATE bookings SET paid_amount=paid_amount+? WHERE id=?', (amount,booking_id))
            con.execute('INSERT INTO payments(booking_id,amount,paid_at) VALUES(?,?,?)', (booking_id,amount,datetime.now().isoformat(timespec='seconds')))
            flash('Payment recorded successfully.', 'success')
    return redirect(url_for('bookings'))

@app.route('/checkout/<int:booking_id>', methods=['POST'])
@manager_required
def checkout(booking_id):
    with db() as con:
        booking = con.execute("SELECT * FROM bookings WHERE id=? AND status='active'", (booking_id,)).fetchone()
        if not booking: flash('Active booking not found.', 'danger')
        elif round(booking['total_bill']-booking['paid_amount'],2) > 0:
            flash('Checkout blocked: clear the pending due amount first.', 'danger')
        else:
            con.execute("UPDATE bookings SET status='checked_out' WHERE id=?", (booking_id,))
            con.execute("UPDATE rooms SET status='available' WHERE id=?", (booking['room_id'],))
            flash('Checkout complete. The room is now available again.', 'success')
    return redirect(url_for('bookings'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
