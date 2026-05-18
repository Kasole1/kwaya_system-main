from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from datetime import datetime, timedelta
import sqlite3
import json
from werkzeug.security import generate_password_hash, check_password_hash
import os
import calendar

app = Flask(__name__)
app.secret_key = 'kwaya_bonifasi_system_2026'

DATABASE = 'kwaya.db'

# Create uploads folder if not exists
os.makedirs('static/uploads', exist_ok=True)
os.makedirs('static/images', exist_ok=True)

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn
# ============ PERMISSIONS DECORATOR ============

def has_permission(permission):
    """Check if current user has specific permission"""
    if 'user_id' not in session:
        return False
    
    with get_db() as conn:
        user = conn.execute('SELECT role_id FROM watumiaji WHERE id = ?', (session['user_id'],)).fetchone()
        if not user:
            return False
        
        # Admin has all permissions
        if user['role_id'] == 1:
            return True
        
        perm = conn.execute('SELECT id FROM user_permissions WHERE role_id = ? AND permission = ?', (user['role_id'], permission)).fetchone()
        return perm is not None

def require_permission(permission):
    """Decorator to require permission for a route"""
    from functools import wraps
    
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('Tafadhali ingia kwanza!', 'warning')
                return redirect(url_for('login'))
            
            if not has_permission(permission):
                flash('Huna ruhusa ya kufanya hii!', 'error')
                return redirect(url_for('dashboard'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def get_user_role():
    """Get current user's role name"""
    if 'user_id' not in session:
        return None
    
    with get_db() as conn:
        user = conn.execute('''
            SELECT w.*, r.name as role_name, r.level 
            FROM watumiaji w
            JOIN user_roles r ON w.role_id = r.id
            WHERE w.id = ?
        ''', (session['user_id'],)).fetchone()
        return user

def init_db():
    with get_db() as conn:
        # Meza ya wanakwaya
        conn.execute('''CREATE TABLE IF NOT EXISTS wanakwaya (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jina TEXT NOT NULL,
            simu TEXT NOT NULL,
            sauti TEXT,
            anwani TEXT,
            tarehe_jiunga DATE DEFAULT CURRENT_DATE,
            status TEXT DEFAULT 'active'
        )''')
        
        # Meza ya mahudhurio ya awali (simple)
        conn.execute('''CREATE TABLE IF NOT EXISTS mahudhurio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            tarehe DATE NOT NULL,
            alihudhuria BOOLEAN DEFAULT 1,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id)
        )''')
        
        # Meza ya ada (old - tunabakisha kwa compatibility)
        conn.execute('''CREATE TABLE IF NOT EXISTS ada (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            kiasi REAL NOT NULL,
            mwezi TEXT NOT NULL,
            mwaka INTEGER NOT NULL,
            imelipwa BOOLEAN DEFAULT 0,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id)
        )''')
        
        # ============ MEZA MPYA ZA ADA (ENHANCED) ============
        
        # Ada settings (kiasi cha mwezi na penalty)
        conn.execute('''CREATE TABLE IF NOT EXISTS ada_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kiasi_kwa_mwezi REAL DEFAULT 5000,
            tarehe_penalty INTEGER DEFAULT 15,
            penalty_asilimia REAL DEFAULT 10,
            mwaka INTEGER,
            mwezi INTEGER,
            imeanzishwa DATE DEFAULT CURRENT_DATE
        )''')
        
        # Ada monthly records (auto-generated kila mwezi)
        conn.execute('''CREATE TABLE IF NOT EXISTS ada_monthly (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            mwezi TEXT NOT NULL,
            mwaka INTEGER NOT NULL,
            kiasi_kinachotakiwa REAL DEFAULT 0,
            kiasi_kilicholipwa REAL DEFAULT 0,
            deni_awali REAL DEFAULT 0,
            penalty REAL DEFAULT 0,
            jumla_ya_deni REAL DEFAULT 0,
            imelipwa INTEGER DEFAULT 0,
            tarehe_malipo DATE,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id)
        )''')
        
        # Ada payment transactions
        conn.execute('''CREATE TABLE IF NOT EXISTS ada_malipo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            kiasi REAL NOT NULL,
            tarehe DATE DEFAULT CURRENT_DATE,
            maelezo TEXT,
            monthly_id INTEGER,
            receipt_no TEXT,
            imechapishwa INTEGER DEFAULT 0,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id),
            FOREIGN KEY (monthly_id) REFERENCES ada_monthly(id)
        )''')

        # Ada Calendar (mwaka mzima view)
        conn.execute('''CREATE TABLE IF NOT EXISTS ada_calendar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            mwaka INTEGER NOT NULL,
            mwezi INTEGER NOT NULL,
            kiasi_kinachotakiwa REAL DEFAULT 0,
            kiasi_kilicholipwa REAL DEFAULT 0,
            overpayment REAL DEFAULT 0,
            imelipwa INTEGER DEFAULT 0,
            tarehe_malipo DATE,
            receipt_no TEXT,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id)
        )''')
        
        # Mapato (existing)
        conn.execute('''CREATE TABLE IF NOT EXISTS mapato (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chanzo TEXT NOT NULL,
            kiasi REAL NOT NULL,
            maelezo TEXT,
            tarehe DATE DEFAULT CURRENT_DATE
        )''')
        
        # Ratiba (events)
        conn.execute('''CREATE TABLE IF NOT EXISTS ratiba (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tukio TEXT NOT NULL,
            tarehe DATE NOT NULL,
            mahali TEXT,
            maelezo TEXT
        )''')
        
        # Albamu
        conn.execute('''CREATE TABLE IF NOT EXISTS albamu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jina_albamu TEXT NOT NULL,
            mwaka INTEGER,
            nyimbo TEXT,
            maelezo TEXT
        )''')
        
        # Nyimbo
        conn.execute('''CREATE TABLE IF NOT EXISTS nyimbo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jina TEXT NOT NULL,
            mtunzi TEXT,
            maneno TEXT,
            key TEXT,
            time_signature TEXT,
            tempo TEXT,
            kundi TEXT NOT NULL,
            nota_pdf TEXT,
            midi_file TEXT,
            tarehe_ongezwa DATE DEFAULT CURRENT_DATE
        )''')
        
        # Watumiaji
        conn.execute('''CREATE TABLE IF NOT EXISTS watumiaji (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'user'
        )''')
        
        # Timetable saved
        conn.execute('''CREATE TABLE IF NOT EXISTS timetable_saved (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tukio TEXT NOT NULL,
            tarehe TEXT NOT NULL,
            jumapili_ngapi TEXT,
            mwaka_kanisa TEXT,
            data TEXT NOT NULL,
            tarehe_kuundwa DATE DEFAULT CURRENT_DATE
        )''')
        
        # Mahudhurio detailed
        conn.execute('''CREATE TABLE IF NOT EXISTS mahudhurio_detailed (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mwanakwaya_id INTEGER NOT NULL,
            mwanakwaya_jina TEXT NOT NULL,
            sauti TEXT NOT NULL,
            tukio TEXT NOT NULL,
            tarehe DATE DEFAULT CURRENT_DATE,
            status TEXT DEFAULT 'absent',
            dakika_chelewa INTEGER DEFAULT 0,
            penalty REAL DEFAULT 0,
            imelipwa BOOLEAN DEFAULT 0,
            tarehe_penalty_double DATE,
            FOREIGN KEY (mwanakwaya_id) REFERENCES wanakwaya(id)
        )''')
        
        # Penalty settings
        conn.execute('''CREATE TABLE IF NOT EXISTS penalty_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tukio TEXT UNIQUE NOT NULL,
            penalty_utoro REAL DEFAULT 20000,
            penalty_kwa_dakika REAL DEFAULT 1000,
            siku_za_kudouble INTEGER DEFAULT 10
        )''')
        
        # Current event
        conn.execute('''CREATE TABLE IF NOT EXISTS current_event (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tukio TEXT NOT NULL,
            tarehe DATE DEFAULT CURRENT_DATE
        )''')
        
        # Mahudhurio penalties
        conn.execute('''CREATE TABLE IF NOT EXISTS mahudhurio_penalties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            penalty_amount REAL DEFAULT 0,
            penalty_type TEXT,
            tukio TEXT,
            tarehe_penalty DATE DEFAULT CURRENT_DATE,
            imelipwa INTEGER DEFAULT 0,
            remaining_amount REAL DEFAULT 0,
            FOREIGN KEY (member_id) REFERENCES wanakwaya(id)
        )''')
        
        # Penalty payments
        conn.execute('''CREATE TABLE IF NOT EXISTS penalty_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            penalty_id INTEGER NOT NULL,
            member_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            note TEXT,
            receipt_no TEXT,
            tarehe DATE DEFAULT CURRENT_DATE,
            FOREIGN KEY (penalty_id) REFERENCES mahudhurio_penalties(id),
            FOREIGN KEY (member_id) REFERENCES wanakwaya(id)
        )''')
        
        # Mapato sources
        conn.execute('''CREATE TABLE IF NOT EXISTS mapato_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            color TEXT DEFAULT '#1a2a6e',
            target REAL DEFAULT 0,
            description TEXT,
            icon TEXT DEFAULT '💰',
            created_at DATE DEFAULT CURRENT_DATE
        )''')
        
        # Mapato records
        conn.execute('''CREATE TABLE IF NOT EXISTS mapato_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            date DATE DEFAULT CURRENT_DATE,
            note TEXT,
            FOREIGN KEY (source_id) REFERENCES mapato_sources(id)
        )''')
        
        # System settings
        conn.execute('''CREATE TABLE IF NOT EXISTS system_settings (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at DATE DEFAULT CURRENT_DATE
        )''')
        
        # User roles table
        conn.execute('''CREATE TABLE IF NOT EXISTS user_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT,
            level INTEGER DEFAULT 1
        )''')
        
        # User permissions table
        conn.execute('''CREATE TABLE IF NOT EXISTS user_permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_id INTEGER NOT NULL,
            permission TEXT NOT NULL,
            FOREIGN KEY (role_id) REFERENCES user_roles(id)
        )''')
        
        # Update watumiaji table to include role_id
        # First check if column exists, if not add it
        cursor = conn.execute("PRAGMA table_info(watumiaji)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'role_id' not in columns:
            conn.execute('ALTER TABLE watumiaji ADD COLUMN role_id INTEGER DEFAULT 1')
        if 'full_name' not in columns:
            conn.execute('ALTER TABLE watumiaji ADD COLUMN full_name TEXT')
        if 'last_login' not in columns:
            conn.execute('ALTER TABLE watumiaji ADD COLUMN last_login DATETIME')
        
        # Insert default roles
        default_roles = [
            (1, 'Admin', 'Full access to everything', 100),
            (2, 'Treasurer', 'Manage income, ada, penalties', 80),
            (3, 'Conductor', 'Record attendance only', 50),
            (4, 'Viewer', 'View only', 10)
        ]
        for role in default_roles:
            conn.execute('INSERT OR IGNORE INTO user_roles (id, name, description, level) VALUES (?, ?, ?, ?)', role)
        
        # Insert default permissions
        default_permissions = [
            (1, 'view_dashboard'),
            (1, 'view_wanakwaya'), (1, 'edit_wanakwaya'), (1, 'delete_wanakwaya'),
            (1, 'view_mahudhurio'), (1, 'edit_mahudhurio'),
            (1, 'view_mapato'), (1, 'edit_mapato'), (1, 'delete_mapato'),
            (1, 'view_ada'), (1, 'edit_ada'), (1, 'delete_ada'),
            (1, 'view_penalty'), (1, 'edit_penalty'), (1, 'delete_penalty'),
            (1, 'view_ripoti'), (1, 'export_ripoti'),
            (1, 'manage_users'), (1, 'manage_roles'),
            (2, 'view_dashboard'),
            (2, 'view_wanakwaya'),
            (2, 'view_mahudhurio'), (2, 'edit_mahudhurio'),
            (2, 'view_mapato'), (2, 'edit_mapato'),
            (2, 'view_ada'), (2, 'edit_ada'),
            (2, 'view_penalty'), (2, 'edit_penalty'),
            (2, 'view_ripoti'), (2, 'export_ripoti'),
            (3, 'view_dashboard'),
            (3, 'view_wanakwaya'),
            (3, 'view_mahudhurio'), (3, 'edit_mahudhurio'),
            (4, 'view_dashboard'), (4, 'view_wanakwaya'), (4, 'view_mahudhurio'),
            (4, 'view_mapato'), (4, 'view_ada'), (4, 'view_penalty'), (4, 'view_ripoti')
        ]
        for perm in default_permissions:
            conn.execute('INSERT OR IGNORE INTO user_permissions (role_id, permission) VALUES (?, ?)', perm)
        
        # Update admin user to have role_id = 1
        conn.execute("UPDATE watumiaji SET role_id = 1 WHERE username = 'admin'")
        # Insert default penalty settings if not exists
        default_settings = [
            ('Misa', 20000, 1000, 10),
            ('Mazishi', 15000, 500, 10),
            ('Harusi', 25000, 1500, 10),
            ('Sherehe', 30000, 2000, 10),
            ('Mashindano', 50000, 3000, 10),
            ('Mazoezi', 5000, 500, 10),
            ('Mazoezi Ya Kwaya', 5000, 500, 10),
            ('Kwaya Ya Jumapili', 10000, 800, 10),
            ('Dominica', 10000, 800, 10)
        ]
        for setting in default_settings:
            conn.execute("INSERT OR IGNORE INTO penalty_settings (tukio, penalty_utoro, penalty_kwa_dakika, siku_za_kudouble) VALUES (?, ?, ?, ?)", setting)
        
        # Insert default mapato sources
        default_sources = [
            ('Ada za Kwaya', '#1a2a6e', 5000000, 'Ada za kila mwezi kwa wanakwaya', '💰'),
            ('Penalty (Utoro)', '#dc3545', 2000000, 'Faini za kutokuhudhuria (Mtoro)', '❌'),
            ('Penalty (Chelewa)', '#fd7e14', 1000000, 'Faini za kuchelewa', '⏱️'),
            ('Wafadhili', '#28a745', 3000000, 'Michango kutoka kwa wafadhili', '🤝'),
            ('Mauzo (T-Shirts)', '#17a2b8', 1500000, 'Mauzo ya T-Shirts', '👕'),
            ('Mauzo (CD/DVD)', '#9b59b6', 500000, 'Mauzo ya CD na DVD', '💿'),
            ('Digital Platforms', '#e83e8c', 1000000, 'YouTube, Spotify, TikTok', '📱'),
            ('Marafiki wa Kwaya', '#20c997', 1000000, 'Michango ya marafiki', '👥'),
            ('Faini za Nidhamu', '#6f42c1', 500000, 'Faini za mashauri ya nidhamu', '⚖️')
        ]
        for source in default_sources:
            conn.execute("INSERT OR IGNORE INTO mapato_sources (name, color, target, description, icon) VALUES (?, ?, ?, ?, ?)", source)
        
        # Insert default global target
        conn.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES ('global_target', '10000000')")
        
        # Check if current_event has data
        current = conn.execute("SELECT * FROM current_event").fetchone()
        if not current:
            conn.execute("INSERT INTO current_event (tukio, tarehe) VALUES (?, date('now'))", ('Misa',))
        
        # Insert default ada settings
        existing_settings = conn.execute("SELECT * FROM ada_settings LIMIT 1").fetchone()
        if not existing_settings:
            now = datetime.now()
            conn.execute("INSERT INTO ada_settings (kiasi_kwa_mwezi, tarehe_penalty, penalty_asilimia, mwaka, mwezi, imeanzishwa) VALUES (?, ?, ?, ?, ?, ?)", (5000, 15, 10, now.year, now.month, now.date()))
        
        # Ongeza admin default
        admin = conn.execute("SELECT * FROM watumiaji WHERE username = 'admin'").fetchone()
        if not admin:
            conn.execute("INSERT INTO watumiaji (username, password, role) VALUES (?, ?, ?)", ('admin', generate_password_hash('admin123'), 'admin'))
            print("✅ Admin created!")
        
        # Ongeza wanakwaya wa mfano kama hakuna
        waliopo = conn.execute("SELECT COUNT(*) as idadi FROM wanakwaya").fetchone()
        if waliopo['idadi'] == 0:
            wanakwaya_mfano = [
                ('Maria John', '0712345678', 'Soprano', 'Sombetini', 'active'),
                ('Anna Peter', '0723456789', 'Alto', 'Kijenge', 'active'),
                ('John Mushi', '0734567890', 'Tenor', 'Sombetini', 'active'),
                ('Peter Massawe', '0745678901', 'Bass', 'Kaloleni', 'active'),
                ('Esther Joseph', '0756789012', 'Soprano', 'Njiro', 'active'),
                ('Grace Lucy', '0767890123', 'Alto', 'Sombetini', 'active'),
                ('James Mboi', '0771234567', 'Tenor', 'Sekei', 'active'),
                ('Hadii Jane', '0781234567', 'Soprano', 'Themi', 'active'),
                ('John Kasole', '0791234567', 'Bass', 'Levolosi', 'active'),
            ]
            for w in wanakwaya_mfano:
                conn.execute("INSERT INTO wanakwaya (jina, simu, sauti, anwani, status) VALUES (?, ?, ?, ?, ?)", w)
        
        conn.commit()
        print("✅ Database ready!")

init_db()

# ============ AUTHENTICATION ROUTES ============

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        with get_db() as conn:
            user = conn.execute("SELECT * FROM watumiaji WHERE username = ?", (username,)).fetchone()
            
            if user and check_password_hash(user['password'], password):
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']
                flash(f'Karibu {username}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Username au password si sahihi!', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Umefanikiwa kutoka!', 'success')
    return redirect(url_for('login'))

# ============ DASHBOARD ============

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        wanakwaya_count = conn.execute("SELECT COUNT(*) as count FROM wanakwaya WHERE status = 'active'").fetchone()
    
    return render_template('dashboard.html', wanakwaya_count=wanakwaya_count['count'], username=session['username'])

# ============ KWAYA YETU ROUTES ============

@app.route('/kwaya_yetu/historia')
def historia_kwaya():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('historia_kwaya.html')

@app.route('/kwaya_yetu/somo_msimamizi')
def somo_msimamizi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('somo_msimamizi.html')

@app.route('/kwaya_yetu/mwanzilishi')
def mwanzilishi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mwanzilishi.html')

@app.route('/kwaya_yetu/sifa/mwanakwaya')
def kuwa_mwanakwaya():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/sifa/mwalimu')
def kuwa_mwalimu():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/sifa/kiongozi')
def kuwa_kiongozi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/sifa/mfadhili')
def kuwa_mfadhili():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/sifa/rafiki')
def kuwa_rafiki():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/sifa/mlezi')
def kuwa_mlezi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('sifa_vigezo.html')

@app.route('/kwaya_yetu/malengo/mfupi')
def malengo_mfupi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('malengo.html')

@app.route('/kwaya_yetu/malengo/kati')
def malengo_kati():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('malengo.html')

@app.route('/kwaya_yetu/malengo/mrefu')
def malengo_mrefu():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('malengo.html')

@app.route('/mission')
def mission():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/vision')
def vision():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/core-values')
def core_values():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/falsafa')
def falsafa():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/principles')
def principles():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/code-of-conduct')
def code_of_conduct():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mission_vision.html')

@app.route('/weekly-calendar')
def weekly_calendar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('calendar.html')

@app.route('/monthly-calendar')
def monthly_calendar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('calendar.html')

@app.route('/yearly-calendar')
def yearly_calendar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('calendar.html')

# ============ API ROUTES FOR WANAKWAYA ============

@app.route('/api/wanakwaya')
def api_wanakwaya():
    if 'user_id' not in session:
        return jsonify([])
    
    with get_db() as conn:
        wanakwaya = conn.execute("SELECT * FROM wanakwaya ORDER BY id").fetchall()
        result = []
        
        voice_counts = {'Soprano': 0, 'Alto': 0, 'Tenor': 0, 'Bass': 0}
        for w in wanakwaya:
            if w['sauti'] in voice_counts:
                voice_counts[w['sauti']] += 1
        
        voice_current = {'Soprano': 0, 'Alto': 0, 'Tenor': 0, 'Bass': 0}
        
        for w in wanakwaya:
            if w['sauti'] in voice_current:
                voice_current[w['sauti']] += 1
            
            prefix = {'Soprano': 'S', 'Alto': 'A', 'Tenor': 'T', 'Bass': 'B'}.get(w['sauti'], 'X')
            member_number = f"{prefix}{str(voice_current[w['sauti']]).zfill(3)}"
            
            total_debt = conn.execute("SELECT SUM(jumla_ya_deni) as total FROM ada_monthly WHERE mwanakwaya_id = ? AND imelipwa < 1", (w['id'],)).fetchone()
            
            result.append({
                'id': w['id'],
                'jina': w['jina'],
                'simu': w['simu'],
                'sauti': w['sauti'],
                'anwani': w['anwani'],
                'tarehe_jiunga': w['tarehe_jiunga'],
                'member_number': member_number,
                'total_fees': 0,
                'paid_fees': 0,
                'deni': total_debt['total'] or 0,
                'status': w['status']
            })
        return jsonify(result)

@app.route('/api/wanakwaya/save', methods=['POST'])
def api_save_wanakwaya():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    member_id = request.form.get('member_id')
    jina = request.form['jina']
    simu = request.form['simu']
    sauti = request.form['sauti']
    anwani = request.form.get('anwani', '')
    
    with get_db() as conn:
        if member_id:
            conn.execute("UPDATE wanakwaya SET jina=?, simu=?, sauti=?, anwani=? WHERE id=?", (jina, simu, sauti, anwani, member_id))
        else:
            conn.execute("INSERT INTO wanakwaya (jina, simu, sauti, anwani, status) VALUES (?, ?, ?, ?, 'active')", (jina, simu, sauti, anwani))
        conn.commit()
    return jsonify({'success': True, 'message': 'Mwanakwaya amehifadhiwa kikamilifu'})

@app.route('/api/wanakwaya/suspend', methods=['POST'])
def api_suspend_wanakwaya():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('id')
    status = data.get('status')
    
    with get_db() as conn:
        conn.execute("UPDATE wanakwaya SET status = ? WHERE id = ?", (status, member_id))
        conn.commit()
    
    status_text = 'activated' if status == 'active' else 'suspended'
    return jsonify({'success': True, 'message': f'Mwanakwaya ame{status_text} kikamilifu', 'new_status': status})

@app.route('/api/get_wimbo/<int:id>')
def api_get_wimbo(id):
    if 'user_id' not in session:
        return jsonify({})
    
    with get_db() as conn:
        wimbo = conn.execute("SELECT * FROM nyimbo WHERE id = ?", (id,)).fetchone()
        if wimbo:
            return jsonify({
                'id': wimbo['id'],
                'jina': wimbo['jina'],
                'mtunzi': wimbo['mtunzi'],
                'key': wimbo['key'],
                'time_signature': wimbo['time_signature'],
                'tempo': wimbo['tempo'],
                'kundi': wimbo['kundi']
            })
    return jsonify({})

# ============ WANAKWAYA ROUTES ============

@app.route('/wanakwaya', methods=['GET', 'POST'])
def wanakwaya():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        jina = request.form['jina']
        simu = request.form['simu']
        sauti = request.form['sauti']
        anwani = request.form.get('anwani', '')
        
        with get_db() as conn:
            conn.execute("INSERT INTO wanakwaya (jina, simu, sauti, anwani, status) VALUES (?, ?, ?, ?, 'active')", (jina, simu, sauti, anwani))
            conn.commit()
        flash('Mwanakwaya ameongezwa!', 'success')
        return redirect(url_for('wanakwaya'))
    
    with get_db() as conn:
        orodha = conn.execute("SELECT * FROM wanakwaya ORDER BY id DESC").fetchall()
    
    return render_template('wanakwaya.html', wanakwaya=orodha)

@app.route('/futa_mwanakwaya/<int:id>')
def futa_mwanakwaya(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        conn.execute("DELETE FROM wanakwaya WHERE id = ?", (id,))
        conn.commit()
    flash('Mwanakwaya amefutwa!', 'success')
    return redirect(url_for('wanakwaya'))

@app.route('/edit_wanakwaya', methods=['POST'])
def edit_wanakwaya():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    wanakwaya_id = request.form['wanakwaya_id']
    jina = request.form['jina']
    simu = request.form['simu']
    sauti = request.form['sauti']
    anwani = request.form.get('anwani', '')
    
    with get_db() as conn:
        conn.execute("UPDATE wanakwaya SET jina = ?, simu = ?, sauti = ?, anwani = ? WHERE id = ?", (jina, simu, sauti, anwani, wanakwaya_id))
        conn.commit()
    flash('Taarifa za mwanakwaya zimehaririwa!', 'success')
    return redirect(url_for('wanakwaya'))

# ============ MAHUDHURIO SIMPLE ROUTES ============

@app.route('/mahudhurio_simple', methods=['GET', 'POST'])
def mahudhurio_simple():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    tarehe_leo = datetime.now().strftime('%Y-%m-%d')
    
    if request.method == 'POST':
        mwanakwaya_id = request.form['mwanakwaya_id']
        tarehe = request.form['tarehe']
        
        with get_db() as conn:
            kipo = conn.execute("SELECT * FROM mahudhurio WHERE mwanakwaya_id = ? AND tarehe = ?", (mwanakwaya_id, tarehe)).fetchone()
            if not kipo:
                conn.execute("INSERT INTO mahudhurio (mwanakwaya_id, tarehe) VALUES (?, ?)", (mwanakwaya_id, tarehe))
                conn.commit()
                flash('Mahudhurio yamerekodiwa!', 'success')
            else:
                flash('Mwanakwaya huyo amesharekodiwa kwa tarehe hii!', 'info')
        
        return redirect(url_for('mahudhurio_simple'))
    
    with get_db() as conn:
        wanakwaya = conn.execute("SELECT * FROM wanakwaya WHERE status = 'active'").fetchall()
        mahudhurio_leo = conn.execute("SELECT m.*, w.jina FROM mahudhurio m JOIN wanakwaya w ON m.mwanakwaya_id = w.id WHERE m.tarehe = ? ORDER BY w.jina", (tarehe_leo,)).fetchall()
    
    return render_template('mahudhurio_simple.html', wanakwaya=wanakwaya, mahudhurio=mahudhurio_leo, tarehe_leo=tarehe_leo)

# ============ MAHUDHURIO DETAILED ROUTES ============

@app.route('/mahudhurio')
def mahudhurio_enhanced():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        current_event = conn.execute("SELECT * FROM current_event ORDER BY id DESC LIMIT 1").fetchone()
        if not current_event:
            current_event = {'tukio': 'Misa', 'tarehe': datetime.now().strftime('%Y-%m-%d')}
        
        penalty_settings = conn.execute("SELECT * FROM penalty_settings").fetchall()
        
        wanakwaya_soprano = conn.execute("SELECT * FROM wanakwaya WHERE sauti = 'Soprano' AND status = 'active' ORDER BY jina").fetchall()
        wanakwaya_alto = conn.execute("SELECT * FROM wanakwaya WHERE sauti = 'Alto' AND status = 'active' ORDER BY jina").fetchall()
        wanakwaya_tenor = conn.execute("SELECT * FROM wanakwaya WHERE sauti = 'Tenor' AND status = 'active' ORDER BY jina").fetchall()
        wanakwaya_bass = conn.execute("SELECT * FROM wanakwaya WHERE sauti = 'Bass' AND status = 'active' ORDER BY jina").fetchall()
        
        today = datetime.now().strftime('%Y-%m-%d')
        attendance = {}
        records = conn.execute("SELECT * FROM mahudhurio_detailed WHERE tarehe = ? AND tukio = ?", (today, current_event['tukio'])).fetchall()
        for rec in records:
            attendance[rec['mwanakwaya_id']] = {
                'status': rec['status'],
                'dakika_chelewa': rec['dakika_chelewa'],
                'penalty': rec['penalty']
            }
    
    return render_template('mahudhurio.html', soprano=wanakwaya_soprano, alto=wanakwaya_alto, tenor=wanakwaya_tenor, bass=wanakwaya_bass, current_event=current_event, penalty_settings=penalty_settings, attendance=attendance)

@app.route('/api/mahudhurio/update', methods=['POST'])
def api_update_attendance():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('member_id')
    status = data.get('status')
    dakika_chelewa = data.get('dakika_chelewa', 0)
    tukio = data.get('tukio')
    member_name = data.get('member_name')
    sauti = data.get('sauti')
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM penalty_settings WHERE tukio = ?", (tukio,)).fetchone()
        if not settings:
            settings = {'penalty_utoro': 20000, 'penalty_kwa_dakika': 1000, 'siku_za_kudouble': 10}
        
        penalty = 0
        penalty_type = None
        
        if status == 'absent':
            penalty = settings['penalty_utoro']
            penalty_type = 'utoro'
        elif status == 'late' and dakika_chelewa > 0:
            penalty = dakika_chelewa * settings['penalty_kwa_dakika']
            penalty_type = 'chelewa'
        
        double_date = (datetime.now() + timedelta(days=settings['siku_za_kudouble'])).strftime('%Y-%m-%d')
        
        existing = conn.execute("SELECT * FROM mahudhurio_detailed WHERE mwanakwaya_id = ? AND tarehe = ? AND tukio = ?", (member_id, today, tukio)).fetchone()
        
        if existing:
            conn.execute("UPDATE mahudhurio_detailed SET status = ?, dakika_chelewa = ?, penalty = ?, tarehe_penalty_double = ? WHERE mwanakwaya_id = ? AND tarehe = ? AND tukio = ?", (status, dakika_chelewa, penalty, double_date, member_id, today, tukio))
        else:
            conn.execute("INSERT INTO mahudhurio_detailed (mwanakwaya_id, mwanakwaya_jina, sauti, tukio, tarehe, status, dakika_chelewa, penalty, tarehe_penalty_double) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (member_id, member_name, sauti, tukio, today, status, dakika_chelewa, penalty, double_date))
        
        if penalty > 0:
            existing_penalty = conn.execute("SELECT id FROM mahudhurio_penalties WHERE member_id = ? AND tukio = ? AND tarehe_penalty = ?", (member_id, tukio, today)).fetchone()
            if existing_penalty:
                conn.execute("UPDATE mahudhurio_penalties SET penalty_amount = ?, penalty_type = ?, remaining_amount = ?, imelipwa = 0 WHERE id = ?", (penalty, penalty_type, penalty, existing_penalty['id']))
            else:
                conn.execute("INSERT INTO mahudhurio_penalties (member_id, penalty_amount, penalty_type, tukio, tarehe_penalty, imelipwa, remaining_amount) VALUES (?, ?, ?, ?, ?, 0, ?)", (member_id, penalty, penalty_type, tukio, today, penalty))
        else:
            conn.execute("UPDATE mahudhurio_penalties SET imelipwa = 1, remaining_amount = 0 WHERE member_id = ? AND tukio = ? AND tarehe_penalty = ? AND imelipwa = 0", (member_id, tukio, today))
        
        conn.commit()
    
    return jsonify({'success': True, 'penalty': penalty, 'double_date': double_date})

@app.route('/api/mahudhurio/settings/update', methods=['POST'])
def api_update_penalty_settings():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    tukio = data.get('tukio')
    penalty_utoro = data.get('penalty_utoro')
    penalty_kwa_dakika = data.get('penalty_kwa_dakika')
    siku_za_kudouble = data.get('siku_za_kudouble')
    
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO penalty_settings (tukio, penalty_utoro, penalty_kwa_dakika, siku_za_kudouble) VALUES (?, ?, ?, ?)", (tukio, penalty_utoro, penalty_kwa_dakika, siku_za_kudouble))
        conn.commit()
    
    return jsonify({'success': True})

@app.route('/api/mahudhurio/event/update', methods=['POST'])
def api_update_current_event():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    tukio = data.get('tukio')
    tarehe = data.get('tarehe')
    
    with get_db() as conn:
        conn.execute("DELETE FROM current_event")
        conn.execute("INSERT INTO current_event (tukio, tarehe) VALUES (?, ?)", (tukio, tarehe))
        conn.commit()
    
    return jsonify({'success': True})

@app.route('/api/mahudhurio/member/<int:id>')
def api_get_member_attendance(id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        member = conn.execute("SELECT * FROM wanakwaya WHERE id = ?", (id,)).fetchone()
        records = conn.execute("SELECT * FROM mahudhurio_detailed WHERE mwanakwaya_id = ? ORDER BY tarehe DESC", (id,)).fetchall()
        
        total_penalty = 0
        for rec in records:
            if not rec['imelipwa']:
                total_penalty += rec['penalty']
        
        last_penalty_date = None
        if records:
            last_penalty_date = records[0]['tarehe']
            days_since = (datetime.now() - datetime.strptime(last_penalty_date, '%Y-%m-%d')).days
        else:
            days_since = 0
        
        records_list = []
        for rec in records:
            records_list.append({
                'id': rec['id'],
                'tukio': rec['tukio'],
                'tarehe': rec['tarehe'],
                'status': rec['status'],
                'dakika_chelewa': rec['dakika_chelewa'],
                'penalty': rec['penalty'],
                'imelipwa': rec['imelipwa'],
                'double_date': rec['tarehe_penalty_double']
            })
        
        return jsonify({
            'success': True,
            'member': {
                'id': member['id'],
                'jina': member['jina'],
                'sauti': member['sauti'],
                'status': member['status']
            },
            'records': records_list,
            'total_penalty': total_penalty,
            'days_since_last_penalty': days_since,
            'should_be_suspended': days_since >= 30 and total_penalty > 0
        })

# ============ RATIBA EVENTS ROUTES ============

@app.route('/ratiba_events', methods=['GET', 'POST'])
def ratiba_events():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        tukio = request.form['tukio']
        tarehe = request.form['tarehe']
        mahali = request.form.get('mahali', '')
        maelezo = request.form.get('maelezo', '')
        
        with get_db() as conn:
            conn.execute("INSERT INTO ratiba (tukio, tarehe, mahali, maelezo) VALUES (?, ?, ?, ?)", (tukio, tarehe, mahali, maelezo))
            conn.commit()
        flash('Ratiba imeongezwa!', 'success')
        return redirect(url_for('ratiba_events'))
    
    with get_db() as conn:
        orodha = conn.execute("SELECT * FROM ratiba WHERE tarehe >= DATE('now') ORDER BY tarehe ASC").fetchall()
    
    return render_template('ratiba_events.html', ratiba=orodha)

# ============ ADA OLD ROUTES (backward compatible) ============

@app.route('/ada_old', methods=['GET', 'POST'])
def ada_old():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        mwanakwaya_id = request.form['mwanakwaya_id']
        kiasi = request.form['kiasi']
        mwezi = request.form['mwezi']
        mwaka = request.form['mwaka']
        
        with get_db() as conn:
            conn.execute("INSERT INTO ada (mwanakwaya_id, kiasi, mwezi, mwaka) VALUES (?, ?, ?, ?)", (mwanakwaya_id, kiasi, mwezi, mwaka))
            conn.commit()
        flash('Ada imeongezwa!', 'success')
        return redirect(url_for('ada_old'))
    
    with get_db() as conn:
        wanakwaya = conn.execute("SELECT * FROM wanakwaya WHERE status = 'active'").fetchall()
        orodha_ada = conn.execute("SELECT a.*, w.jina FROM ada a JOIN wanakwaya w ON a.mwanakwaya_id = w.id ORDER BY a.id DESC").fetchall()
    
    return render_template('ada_old.html', wanakwaya=wanakwaya, ada=orodha_ada)

@app.route('/lipa_ada/<int:id>')
def lipa_ada(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        conn.execute("UPDATE ada SET imelipwa = 1 WHERE id = ?", (id,))
        conn.commit()
    flash('Ada imelipwa kikamilifu!', 'success')
    return redirect(url_for('ada_old'))

# ============ ADA ENHANCED ROUTES (NEW) ============

@app.route('/ada')
def ada_enhanced():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        if not settings:
            settings = {'kiasi_kwa_mwezi': 5000, 'tarehe_penalty': 15, 'penalty_asilimia': 10}
        
        now = datetime.now()
        current_mwezi = now.strftime('%B')
        current_mwaka = now.year
        
        existing = conn.execute("SELECT * FROM ada_monthly WHERE mwezi = ? AND mwaka = ? LIMIT 1", (current_mwezi, current_mwaka)).fetchone()
        if not existing:
            wanakwaya = conn.execute("SELECT id FROM wanakwaya WHERE status = 'active'").fetchall()
            for w in wanakwaya:
                conn.execute("INSERT INTO ada_monthly (mwanakwaya_id, mwezi, mwaka, kiasi_kinachotakiwa, jumla_ya_deni) VALUES (?, ?, ?, ?, ?)", (w['id'], current_mwezi, current_mwaka, settings['kiasi_kwa_mwezi'], settings['kiasi_kwa_mwezi']))
            conn.commit()
        
        ada_records = conn.execute("""
            SELECT w.id, w.jina, w.simu, w.sauti, w.status,
                   COALESCE(a.kiasi_kinachotakiwa, ?) as kinachotakiwa,
                   COALESCE(a.kiasi_kilicholipwa, 0) as imelipwa,
                   COALESCE(a.penalty, 0) as penalty,
                   COALESCE(a.jumla_ya_deni, ?) as deni,
                   a.id as monthly_id,
                   a.imelipwa as status_ada
            FROM wanakwaya w
            LEFT JOIN ada_monthly a ON w.id = a.mwanakwaya_id AND a.mwezi = ? AND a.mwaka = ?
            WHERE w.status = 'active'
            ORDER BY w.jina
        """, (settings['kiasi_kwa_mwezi'], settings['kiasi_kwa_mwezi'], current_mwezi, current_mwaka)).fetchall()
        
        total_kiasi = sum(r['kinachotakiwa'] for r in ada_records)
        total_kilolipwa = sum(r['imelipwa'] for r in ada_records)
        total_deni = sum(r['deni'] for r in ada_records)
        total_penalty = sum(r['penalty'] for r in ada_records)
        
        payment_history = conn.execute("""
            SELECT m.*, w.jina, w.sauti, w.simu
            FROM ada_malipo m
            JOIN wanakwaya w ON m.mwanakwaya_id = w.id
            ORDER BY m.tarehe DESC LIMIT 50
        """).fetchall()
    
    return render_template('ada.html', ada_records=ada_records, settings=settings, total_kiasi=total_kiasi, total_kilolipwa=total_kilolipwa, total_deni=total_deni, total_penalty=total_penalty, payment_history=payment_history, current_mwezi=current_mwezi, current_mwaka=current_mwaka)

@app.route('/ada_settings', methods=['GET', 'POST'])
def ada_settings_page():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Sehemu hii ni kwa admin pekee!', 'error')
        return redirect(url_for('ada_enhanced'))
    
    with get_db() as conn:
        if request.method == 'POST':
            kiasi = float(request.form['kiasi_kwa_mwezi'])
            tarehe_penalty = int(request.form['tarehe_penalty'])
            penalty_asilimia = float(request.form['penalty_asilimia'])
            
            now = datetime.now()
            conn.execute("INSERT INTO ada_settings (kiasi_kwa_mwezi, tarehe_penalty, penalty_asilimia, mwaka, mwezi, imeanzishwa) VALUES (?, ?, ?, ?, ?, ?)", (kiasi, tarehe_penalty, penalty_asilimia, now.year, now.month, now.date()))
            conn.commit()
            
            flash('Mpangilio wa ada umebadilishwa kikamilifu!', 'success')
            return redirect(url_for('ada_enhanced'))
        
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        if not settings:
            settings = {'kiasi_kwa_mwezi': 5000, 'tarehe_penalty': 15, 'penalty_asilimia': 10}
        
        history = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 10").fetchall()
    
    return render_template('ada_settings.html', settings=settings, history=history)

@app.route('/api/ada/make_payment', methods=['POST'])
def api_make_payment():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('member_id')
    kiasi = float(data.get('kiasi', 0))
    monthly_id = data.get('monthly_id')
    maelezo = data.get('maelezo', 'Malipo ya ada')
    
    if kiasi <= 0:
        return jsonify({'success': False, 'message': 'Kiasi lazima kiwe kikubwa kuliko sifuri'}), 400
    
    with get_db() as conn:
        ada_record = conn.execute("SELECT * FROM ada_monthly WHERE id = ?", (monthly_id,)).fetchone()
        if not ada_record:
            return jsonify({'success': False, 'message': 'Ada record haipatikani'}), 404
        
        new_paid = ada_record['kiasi_kilicholipwa'] + kiasi
        new_debt = ada_record['jumla_ya_deni'] - kiasi
        if new_debt < 0:
            new_debt = 0
        
        if new_debt <= 0:
            imelipwa = 1
            tarehe_malipo = datetime.now().date()
        else:
            imelipwa = 2
            tarehe_malipo = None
        
        conn.execute("UPDATE ada_monthly SET kiasi_kilicholipwa = ?, jumla_ya_deni = ?, imelipwa = ?, tarehe_malipo = ? WHERE id = ?", (new_paid, new_debt, imelipwa, tarehe_malipo, monthly_id))
        
        receipt_no = f"RCP-{datetime.now().strftime('%Y%m%d%H%M%S')}-{member_id}"
        
        conn.execute("INSERT INTO ada_malipo (mwanakwaya_id, kiasi, tarehe, maelezo, monthly_id, receipt_no) VALUES (?, ?, ?, ?, ?, ?)", (member_id, kiasi, datetime.now().date(), maelezo, monthly_id, receipt_no))
        conn.execute("INSERT INTO mapato (chanzo, kiasi, maelezo, tarehe) VALUES (?, ?, ?, ?)", ('Ada - ' + ada_record['mwezi'] + ' ' + str(ada_record['mwaka']), kiasi, f"Malipo ya ada kutoka kwa member #{member_id}", datetime.now().date()))
        conn.commit()
        
        return jsonify({'success': True, 'message': f'Malipo ya TSh {kiasi:,.0f} yamekamilika!', 'receipt_no': receipt_no, 'new_debt': new_debt, 'imelipwa': imelipwa})

@app.route('/api/ada/apply_penalty', methods=['POST'])
def api_apply_penalty():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        penalty_asilimia = settings['penalty_asilimia'] / 100
        tarehe_penalty = settings['tarehe_penalty']
        
        now = datetime.now()
        today = now.day
        
        if today >= tarehe_penalty:
            records = conn.execute("SELECT * FROM ada_monthly WHERE imelipwa < 1 AND jumla_ya_deni > 0").fetchall()
            for rec in records:
                penalty_amount = rec['jumla_ya_deni'] * penalty_asilimia
                new_total = rec['jumla_ya_deni'] + penalty_amount
                new_penalty = rec['penalty'] + penalty_amount
                conn.execute("UPDATE ada_monthly SET penalty = ?, jumla_ya_deni = ? WHERE id = ?", (new_penalty, new_total, rec['id']))
            conn.commit()
            return jsonify({'success': True, 'message': f'Penalty imeongezwa kwa wanakwaya wote wanaodaiwa'})
        else:
            return jsonify({'success': False, 'message': f'Penalty inaanza tarehe {tarehe_penalty} ya kila mwezi'})

@app.route('/ada/receipt/<receipt_no>')
def ada_receipt(receipt_no):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        payment = conn.execute("""
            SELECT m.*, w.jina, w.simu, w.sauti, a.mwezi, a.mwaka, a.kiasi_kinachotakiwa
            FROM ada_malipo m
            JOIN wanakwaya w ON m.mwanakwaya_id = w.id
            LEFT JOIN ada_monthly a ON m.monthly_id = a.id
            WHERE m.receipt_no = ?
        """, (receipt_no,)).fetchone()
        
        if not payment:
            flash('Receipt haipatikani!', 'error')
            return redirect(url_for('ada_enhanced'))
    
    return render_template('ada_receipt.html', payment=payment)

@app.route('/ada/report')
def ada_report():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    year = request.args.get('year', datetime.now().year, type=int)
    month = request.args.get('month', None)
    
    with get_db() as conn:
        if month:
            records = conn.execute("SELECT a.*, w.jina, w.sauti, w.simu FROM ada_monthly a JOIN wanakwaya w ON a.mwanakwaya_id = w.id WHERE a.mwaka = ? AND a.mwezi = ? ORDER BY a.jumla_ya_deni DESC", (year, month)).fetchall()
            summary = conn.execute("SELECT SUM(kiasi_kinachotakiwa) as total_expected, SUM(kiasi_kilicholipwa) as total_paid, SUM(jumla_ya_deni) as total_debt, SUM(penalty) as total_penalty, COUNT(CASE WHEN imelipwa = 1 THEN 1 END) as fully_paid, COUNT(CASE WHEN imelipwa = 2 THEN 1 END) as partial_paid, COUNT(CASE WHEN imelipwa = 0 THEN 1 END) as not_paid FROM ada_monthly WHERE mwaka = ? AND mwezi = ?", (year, month)).fetchone()
        else:
            records = conn.execute("SELECT a.*, w.jina, w.sauti, w.simu FROM ada_monthly a JOIN wanakwaya w ON a.mwanakwaya_id = w.id WHERE a.mwaka = ? ORDER BY a.mwezi, a.jumla_ya_deni DESC", (year,)).fetchall()
            summary = conn.execute("SELECT SUM(kiasi_kinachotakiwa) as total_expected, SUM(kiasi_kilicholipwa) as total_paid, SUM(jumla_ya_deni) as total_debt, SUM(penalty) as total_penalty FROM ada_monthly WHERE mwaka = ?", (year,)).fetchone()
        
        top_payers = conn.execute("SELECT w.jina, w.sauti, SUM(m.kiasi) as total_paid, COUNT(m.id) as payment_count FROM ada_malipo m JOIN wanakwaya w ON m.mwanakwaya_id = w.id WHERE strftime('%Y', m.tarehe) = ? GROUP BY m.mwanakwaya_id ORDER BY total_paid DESC LIMIT 10", (str(year),)).fetchall()
        
        months_list = ['Januari', 'Februari', 'Machi', 'Aprili', 'Mei', 'Juni', 'Julai', 'Agosti', 'Septemba', 'Oktoba', 'Novemba', 'Desemba']
    
    return render_template('ada_report.html', records=records, summary=summary, top_payers=top_payers, year=year, month=month, months=months_list)

@app.route('/api/ada/send_reminder', methods=['POST'])
def api_send_reminder():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('member_id')
    
    with get_db() as conn:
        if member_id:
            member = conn.execute("SELECT * FROM wanakwaya WHERE id = ?", (member_id,)).fetchone()
            debt = conn.execute("SELECT SUM(jumla_ya_deni) as total FROM ada_monthly WHERE mwanakwaya_id = ? AND imelipwa < 1", (member_id,)).fetchone()
            return jsonify({'success': True, 'message': f'Reminder imetumwa kwa {member["jina"]}', 'debt': debt['total'] or 0})
        else:
            debtors = conn.execute("SELECT w.id, w.jina, w.simu, SUM(a.jumla_ya_deni) as total_debt FROM wanakwaya w JOIN ada_monthly a ON w.id = a.mwanakwaya_id WHERE a.imelipwa < 1 AND a.jumla_ya_deni > 0 GROUP BY w.id").fetchall()
            return jsonify({'success': True, 'message': f'Reminder imetumwa kwa {len(debtors)} wanakwaya wanaodaiwa.', 'count': len(debtors)})

# ============ MAPATO ROUTES ============

@app.route('/mapato', methods=['GET', 'POST'])
def mapato():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        chanzo = request.form['chanzo']
        kiasi = request.form['kiasi']
        maelezo = request.form.get('maelezo', '')
        
        with get_db() as conn:
            conn.execute("INSERT INTO mapato (chanzo, kiasi, maelezo) VALUES (?, ?, ?)", (chanzo, kiasi, maelezo))
            conn.commit()
        flash('Mapato yameongezwa!', 'success')
        return redirect(url_for('mapato'))
    
    with get_db() as conn:
        orodha = conn.execute("SELECT * FROM mapato ORDER BY tarehe DESC").fetchall()
        jumla = conn.execute("SELECT SUM(kiasi) as jumla FROM mapato").fetchone()
    
    return render_template('mapato.html', mapato=orodha, jumla=jumla['jumla'] or 0)

# ============ ALBAMU ROUTES ============

@app.route('/albamu', methods=['GET', 'POST'])
def albamu():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        jina_albamu = request.form['jina_albamu']
        mwaka = request.form['mwaka']
        nyimbo = request.form.get('nyimbo', '')
        maelezo = request.form.get('maelezo', '')
        
        with get_db() as conn:
            conn.execute("INSERT INTO albamu (jina_albamu, mwaka, nyimbo, maelezo) VALUES (?, ?, ?, ?)", (jina_albamu, mwaka, nyimbo, maelezo))
            conn.commit()
        flash('Albamu imeongezwa!', 'success')
        return redirect(url_for('albamu'))
    
    with get_db() as conn:
        orodha = conn.execute("SELECT * FROM albamu ORDER BY mwaka DESC").fetchall()
    
    return render_template('albamu.html', albamu=orodha)

# ============ UONGOZI, KAMATI KUU, ASSETS ============

@app.route('/uongozi')
def uongozi():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('uongozi.html')

@app.route('/kamati_kuu')
def kamati_kuu():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('kamati_kuu.html')

@app.route('/assets')
def assets():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('assets.html')

# ============ RATIBA YA NYIMBO ROUTES ============

@app.route('/ratiba/mwaka/<mwaka>')
def ratiba_mwaka_kanisa(mwaka):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('mwaka_kanisa.html', mwaka=mwaka)

@app.route('/ratiba/makundi/<kundi>')
def ratiba_makundi_nyimbo(kundi):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        nyimbo = conn.execute("SELECT * FROM nyimbo WHERE kundi = ? ORDER BY id DESC", (kundi,)).fetchall()
    
    return render_template('makundi_nyimbo.html', kundi=kundi, nyimbo=nyimbo)

@app.route('/ratiba/tengeneza')
def ratiba_tengeneza():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        makundi_yote = ['Mwanzo', 'Shangilio', 'Zaburi', 'Maandamano', 'Misa', 'Antifona', 'Sadaka', 'Komunyo', 'Shukrani', 'Mwisho']
        nyimbo_kwa_kundi = {}
        for k in makundi_yote:
            nyimbo_kwa_kundi[k] = conn.execute("SELECT id, jina FROM nyimbo WHERE kundi = ? ORDER BY jina", (k,)).fetchall()
    
    today = datetime.now().strftime('%Y-%m-%d')
    return render_template('tengeneza_ratiba.html', nyimbo_kwa_kundi=nyimbo_kwa_kundi, today=today)

@app.route('/ratiba/ongezwa_wimbo', methods=['GET', 'POST'])
def ratiba_ongezwa_wimbo():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        jina = request.form['jina']
        mtunzi = request.form.get('mtunzi', '')
        maneno = request.form.get('maneno', '')
        key = request.form.get('key', '')
        time_signature = request.form.get('time_signature', '')
        tempo = request.form.get('tempo', '')
        kundi = request.form['kundi']
        
        nota_pdf = ''
        midi_file = ''
        
        if 'nota_pdf' in request.files and request.files['nota_pdf'].filename:
            nota_pdf = request.files['nota_pdf'].filename
            request.files['nota_pdf'].save(f'static/uploads/{nota_pdf}')
        
        if 'midi_file' in request.files and request.files['midi_file'].filename:
            midi_file = request.files['midi_file'].filename
            request.files['midi_file'].save(f'static/uploads/{midi_file}')
        
        with get_db() as conn:
            conn.execute("INSERT INTO nyimbo (jina, mtunzi, maneno, key, time_signature, tempo, kundi, nota_pdf, midi_file) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (jina, mtunzi, maneno, key, time_signature, tempo, kundi, nota_pdf, midi_file))
            conn.commit()
        
        flash('Wimbo umeongezwa kikamilifu!', 'success')
        return redirect(url_for('ratiba_makundi_nyimbo', kundi=kundi))
    
    return render_template('ongezwa_wimbo.html')

@app.route('/ratiba/wimbo/<int:id>')
def ratiba_view_wimbo(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        wimbo = conn.execute("SELECT * FROM nyimbo WHERE id = ?", (id,)).fetchone()
    
    return render_template('view_wimbo.html', wimbo=wimbo)

@app.route('/ratiba/futa_wimbo/<int:id>')
def ratiba_futa_wimbo(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db() as conn:
        wimbo = conn.execute("SELECT kundi FROM nyimbo WHERE id = ?", (id,)).fetchone()
        kundi = wimbo['kundi']
        conn.execute("DELETE FROM nyimbo WHERE id = ?", (id,))
        conn.commit()
    
    flash('Wimbo umefutwa!', 'success')
    return redirect(url_for('ratiba_makundi_nyimbo', kundi=kundi))

# ============ API ROUTES FOR TIMETABLE ============

@app.route('/api/generate_timetable_v2', methods=['POST'])
def generate_timetable_v2():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    timetable = []
    
    section_names = {
        'mwanzo': 'MWANZO', 'kyrie': 'KYRIE', 'gloria': 'GLORIA',
        'sanctus': 'SANCTUS', 'agnus': 'AGNUS DEI', 'shangilio': 'SHANGILIO',
        'zaburi': 'ZABURI', 'sadaka': 'SADAKA', 'komunyo': 'KOMUNYO',
        'shukrani': 'SHUKRANI', 'mwisho': 'MWISHO'
    }
    
    songs_data = data.get('songsData', {})
    
    with get_db() as conn:
        for section, songs in songs_data.items():
            if songs and len(songs) > 0:
                for idx, song in enumerate(songs):
                    if 'mtunzi' in song and song['mtunzi']:
                        timetable.append({
                            'section': section,
                            'sehemu': section_names.get(section, section),
                            'wimbo_id': song['id'],
                            'wimbo_jina': song['jina'],
                            'number': idx + 1,
                            'mtunzi': song.get('mtunzi', '-'),
                            'key': song.get('key', '-'),
                            'time_sig': song.get('time_sig', '-'),
                            'tempo': song.get('tempo', '-')
                        })
                    else:
                        wimbo = conn.execute("SELECT jina, mtunzi, key, time_signature, tempo FROM nyimbo WHERE id = ?", (song['id'],)).fetchone()
                        if wimbo:
                            timetable.append({
                                'section': section,
                                'sehemu': section_names.get(section, section),
                                'wimbo_id': song['id'],
                                'wimbo_jina': song['jina'],
                                'number': idx + 1,
                                'mtunzi': wimbo['mtunzi'] or '-',
                                'key': wimbo['key'] or '-',
                                'time_sig': wimbo['time_signature'] or '-',
                                'tempo': wimbo['tempo'] or '-'
                            })
    
    tukio = data.get('tukio', '')
    tarehe = data.get('tarehe', '')
    jumapili = data.get('jumapili', '')
    mwaka = data.get('mwaka', '')
    tukio_text = data.get('tukioText', '')
    
    with get_db() as conn:
        conn.execute("INSERT INTO timetable_saved (tukio, tarehe, jumapili_ngapi, mwaka_kanisa, data) VALUES (?, ?, ?, ?, ?)", (tukio_text, tarehe, jumapili, mwaka, json.dumps(timetable)))
        conn.commit()
    
    return jsonify({'success': True, 'timetable': timetable, 'tukio_text': tukio_text, 'tarehe': tarehe})

@app.route('/api/generate_timetable', methods=['POST'])
def generate_timetable():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    timetable = []
    
    section_names = {
        'mwanzo': 'MWANZO', 'kyrie': 'KYRIE', 'gloria': 'GLORIA',
        'sanctus': 'SANCTUS', 'agnus': 'AGNUS DEI', 'shangilio': 'SHANGILIO',
        'zaburi': 'ZABURI', 'sadaka': 'SADAKA', 'komunyo': 'KOMUNYO',
        'shukrani': 'SHUKRANI', 'mwisho': 'MWISHO'
    }
    
    with get_db() as conn:
        for section, songs in data.items():
            if songs and len(songs) > 0:
                for idx, song in enumerate(songs):
                    wimbo = conn.execute("SELECT jina, mtunzi, key, time_signature, tempo FROM nyimbo WHERE id = ?", (song['id'],)).fetchone()
                    if wimbo:
                        timetable.append({
                            'section': section,
                            'sehemu': section_names.get(section, section),
                            'wimbo_id': song['id'],
                            'wimbo_jina': song['jina'],
                            'number': idx + 1,
                            'mtunzi': wimbo['mtunzi'] or '-',
                            'key': wimbo['key'] or '-',
                            'time_sig': wimbo['time_signature'] or '-',
                            'tempo': wimbo['tempo'] or '-'
                        })
    
    return jsonify({'success': True, 'timetable': timetable})

@app.route('/ratiba/view_only')
def ratiba_view_only():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('view_only_timetable.html')

# ============ API MAPATO SOURCES ============

@app.route('/api/mapato/source/add', methods=['POST'])
def api_add_mapato_source():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.json
    name = data.get('name')
    color = data.get('color', '#1a2a6e')
    target = data.get('target', 0)
    description = data.get('description', '')
    
    with get_db() as conn:
        conn.execute("INSERT INTO mapato_sources (name, color, target, description) VALUES (?, ?, ?, ?)", (name, color, target, description))
        conn.commit()
        return jsonify({'success': True, 'message': 'Chanzo kimeongezwa'})

@app.route('/api/mapato/income/add', methods=['POST'])
def api_add_mapato_income():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.json
    source_id = data.get('source_id')
    amount = data.get('amount')
    date = data.get('date')
    note = data.get('note', '')
    
    if not source_id or not amount or amount <= 0 or not date:
        return jsonify({'success': False, 'message': 'Tafadhali weka taarifa zote'}), 400
    
    with get_db() as conn:
        source = conn.execute("SELECT name FROM mapato_sources WHERE id = ?", (source_id,)).fetchone()
        if not source:
            return jsonify({'success': False, 'message': 'Chanzo hakipo'}), 404
        
        conn.execute("INSERT INTO mapato_records (source_id, amount, date, note) VALUES (?, ?, ?, ?)", (source_id, amount, date, note))
        conn.execute("INSERT INTO mapato (chanzo, kiasi, maelezo, tarehe) VALUES (?, ?, ?, ?)", (source['name'], amount, note, date))
        conn.commit()
        return jsonify({'success': True, 'message': 'Mapato yameongezwa kikamilifu!'})

@app.route('/api/mapato/settings/get', methods=['GET'])
def api_get_target_settings():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        global_target = conn.execute('SELECT value FROM system_settings WHERE key = "global_target"').fetchone()
        global_value = global_target[0] if global_target else 10000000
        return jsonify({'success': True, 'global_target': global_value})

@app.route('/api/mapato/settings/save', methods=['POST'])
def api_save_target_settings():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.json
    global_target = data.get('global_target', 10000000)
    source_targets = data.get('source_targets', [])
    
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO system_settings (key, value) VALUES ('global_target', ?)", (global_target,))
        for st in source_targets:
            conn.execute("UPDATE mapato_sources SET target = ? WHERE id = ?", (st.get('target', 0), st.get('source_id')))
        conn.commit()
        return jsonify({'success': True, 'message': 'Malengo yamehifadhiwa'})

@app.route('/api/mapato/data')
def api_mapato_data():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        sources = conn.execute("SELECT * FROM mapato_sources ORDER BY id").fetchall()
        sources_list = []
        for s in sources:
            sources_list.append({
                'id': s['id'],
                'name': s['name'],
                'color': s['color'],
                'target': s['target'] or 0,
                'description': s['description'],
                'icon': s['icon'] if 'icon' in s.keys() else '💰'
            })
        
        records_list = []
        
        # From mapato_records
        custom_records = conn.execute("SELECT r.id, r.source_id, r.amount, r.date, r.note, s.name as source_name FROM mapato_records r JOIN mapato_sources s ON r.source_id = s.id ORDER BY r.date DESC").fetchall()
        for r in custom_records:
            records_list.append({'id': r['id'], 'source_id': r['source_id'], 'source_name': r['source_name'], 'amount': r['amount'], 'date': r['date'], 'note': r['note']})
        
        # From penalty_payments
        penalty_payments = conn.execute("SELECT pp.id, pp.member_id, pp.amount, pp.tarehe as date, pp.note, p.penalty_type FROM penalty_payments pp JOIN mahudhurio_penalties p ON pp.penalty_id = p.id WHERE pp.amount > 0 ORDER BY pp.tarehe DESC").fetchall()
        utoro_source = conn.execute("SELECT id FROM mapato_sources WHERE name = 'Penalty (Utoro)'").fetchone()
        chelewa_source = conn.execute("SELECT id FROM mapato_sources WHERE name = 'Penalty (Chelewa)'").fetchone()
        utoro_id = utoro_source[0] if utoro_source else 2
        chelewa_id = chelewa_source[0] if chelewa_source else 3
        
        for p in penalty_payments:
            source_id = utoro_id if p['penalty_type'] == 'utoro' else chelewa_id
            source_name = 'Penalty (Utoro)' if p['penalty_type'] == 'utoro' else 'Penalty (Chelewa)'
            records_list.append({'id': f'penalty_{p["id"]}', 'source_id': source_id, 'source_name': source_name, 'amount': p['amount'], 'date': p['date'], 'note': p['note'] or f'Malipo ya {source_name}'})
        
        # From ada_monthly
        ada_payments = conn.execute("SELECT am.id, am.kiasi_kilicholipwa as amount, am.tarehe_malipo as date, am.mwezi || ' ' || am.mwaka as note FROM ada_monthly am WHERE am.kiasi_kilicholipwa > 0 AND am.tarehe_malipo IS NOT NULL ORDER BY am.tarehe_malipo DESC").fetchall()
        ada_source = conn.execute("SELECT id FROM mapato_sources WHERE name = 'Ada za Kwaya'").fetchone()
        ada_id = ada_source[0] if ada_source else 1
        for a in ada_payments:
            records_list.append({'id': f'ada_{a["id"]}', 'source_id': ada_id, 'source_name': 'Ada za Kwaya', 'amount': a['amount'], 'date': a['date'], 'note': f'Malipo ya ada - {a["note"]}'})
        
        # Remove duplicates
        unique_records = {}
        for r in records_list:
            key = f"{r['source_id']}_{r['amount']}_{r['date']}"
            if key not in unique_records:
                unique_records[key] = r
        records_list = list(unique_records.values())
        records_list.sort(key=lambda x: x['date'], reverse=True)
        
        return jsonify({'success': True, 'sources': sources_list, 'records': records_list})

# ============ PENALTY APIs ============

@app.route('/api/mahudhurio/penalty_settings')
def api_get_penalty_settings():
    if 'user_id' not in session:
        return jsonify([]), 401
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM penalty_settings").fetchall()
        result = [{'tukio': s['tukio'], 'penalty_utoro': s['penalty_utoro'], 'penalty_kwa_dakika': s['penalty_kwa_dakika'], 'siku_za_kudouble': s['siku_za_kudouble']} for s in settings]
        return jsonify(result)

@app.route('/api/mahudhurio/penalty_list')
def api_penalty_list():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    with get_db() as conn:
        conn.execute("DELETE FROM mahudhurio_penalties WHERE id NOT IN (SELECT MIN(id) FROM mahudhurio_penalties GROUP BY member_id, tarehe_penalty, tukio)")
        conn.commit()
        
        penalties = conn.execute("""
            SELECT p.id as penalty_id, p.member_id, p.penalty_amount, p.penalty_type, p.tukio,
                   p.tarehe_penalty, p.remaining_amount, w.jina, w.sauti,
                   (10 - CAST((julianday('now') - julianday(p.tarehe_penalty)) AS INTEGER)) as days_until_double
            FROM mahudhurio_penalties p JOIN wanakwaya w ON p.member_id = w.id
            WHERE (p.imelipwa = 0 OR p.imelipwa IS NULL) AND (p.remaining_amount > 0 OR p.remaining_amount IS NULL)
            GROUP BY p.member_id, p.tukio ORDER BY p.tarehe_penalty DESC
        """).fetchall()
        
        all_penalties = []
        for p in penalties:
            remaining = p['remaining_amount'] if p['remaining_amount'] and p['remaining_amount'] > 0 else p['penalty_amount']
            voice = p['sauti']
            prefix = {'Soprano': 'S', 'Alto': 'A', 'Tenor': 'T', 'Bass': 'B'}.get(voice, 'X')
            count = conn.execute("SELECT COUNT(*) as c FROM wanakwaya WHERE sauti = ? AND id <= ? AND status = 'active'", (voice, p['member_id'])).fetchone()
            member_number = f"{prefix}{str(count['c']).zfill(3)}"
            days_until = p['days_until_double'] if p['days_until_double'] and p['days_until_double'] >= 0 else 10
            
            all_penalties.append({
                'penalty_id': p['penalty_id'], 'member_id': p['member_id'], 'jina': p['jina'],
                'sauti': p['sauti'], 'member_number': member_number, 'penalty_amount': p['penalty_amount'],
                'penalty_type': p['penalty_type'], 'tukio': p['tukio'], 'tarehe_penalty': p['tarehe_penalty'],
                'days_until_double': days_until, 'remaining_amount': remaining
            })
        
        return jsonify({'success': True, 'penalties': all_penalties})

@app.route('/api/mahudhurio/pay_penalty', methods=['POST'])
def api_pay_penalty():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    data = request.json
    penalty_id = data.get('penalty_id')
    member_id = data.get('member_id')
    amount = float(data.get('amount', 0))
    note = data.get('note', 'Malipo ya penalty')
    
    if amount <= 0:
        return jsonify({'success': False, 'message': 'Kiasi lazima kiwe kikubwa'})
    
    with get_db() as conn:
        penalty = conn.execute("SELECT id, penalty_amount, remaining_amount, imelipwa FROM mahudhurio_penalties WHERE id = ?", (penalty_id,)).fetchone()
        if not penalty:
            return jsonify({'success': False, 'message': 'Penalty haipatikani'})
        if penalty['imelipwa'] == 1:
            return jsonify({'success': False, 'message': 'Penalty tayari imelipwa'})
        
        remaining = penalty['remaining_amount'] or penalty['penalty_amount']
        if amount >= remaining:
            new_remaining, imelipwa, message = 0, 1, f'Penalty imelipwa kikamilifu! TSh {amount:,.0f}'
        else:
            new_remaining, imelipwa, message = remaining - amount, 0, f'Malipo ya TSh {amount:,.0f} yamepokelewa. Deni: TSh {new_remaining:,.0f}'
        
        conn.execute("UPDATE mahudhurio_penalties SET remaining_amount = ?, imelipwa = ? WHERE id = ?", (new_remaining, imelipwa, penalty_id))
        receipt_no = f'PNL-{datetime.now().strftime("%Y%m%d%H%M%S")}-{member_id}'
        conn.execute("INSERT INTO penalty_payments (penalty_id, member_id, amount, note, receipt_no, tarehe) VALUES (?, ?, ?, ?, ?, date('now'))", (penalty_id, member_id, amount, note, receipt_no))
        conn.execute("INSERT INTO mapato (chanzo, kiasi, maelezo, tarehe) VALUES (?, ?, ?, date('now'))", (f'Penalty - {receipt_no}', amount, f'Malipo ya penalty kutoka member #{member_id}'))
        conn.commit()
        
        return jsonify({'success': True, 'message': message, 'remaining': new_remaining, 'receipt_no': receipt_no})

@app.route('/api/mahudhurio/frequent_offenders')
def api_frequent_offenders():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    with get_db() as conn:
        offenders_by_voice = {}
        for voice in ['Soprano', 'Alto', 'Tenor', 'Bass']:
            offenders = conn.execute("""
                SELECT w.id, w.jina, w.sauti, COUNT(p.id) as offence_count, SUM(p.penalty_amount) as total_penalty, SUM(p.remaining_amount) as remaining_debt
                FROM wanakwaya w JOIN mahudhurio_penalties p ON w.id = p.member_id
                WHERE w.sauti = ? AND p.imelipwa = 0 GROUP BY w.id
                ORDER BY offence_count DESC, remaining_debt DESC LIMIT 5
            """, (voice,)).fetchall()
            if len(offenders) == 0:
                offenders = conn.execute("""
                    SELECT w.id, w.jina, w.sauti, COUNT(d.id) as offence_count, SUM(d.penalty) as total_penalty, SUM(d.penalty) as remaining_debt
                    FROM wanakwaya w JOIN mahudhurio_detailed d ON w.id = d.mwanakwaya_id
                    WHERE w.sauti = ? AND d.penalty > 0 AND d.penalty IS NOT NULL GROUP BY w.id
                    ORDER BY offence_count DESC, remaining_debt DESC LIMIT 5
                """, (voice,)).fetchall()
            offenders_by_voice[voice] = [dict(o) for o in offenders]
        
        return jsonify({'success': True, 'offenders': offenders_by_voice})

# ============ ADA CALENDAR ROUTES ============

@app.route('/ada/calendar')
def ada_calendar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    year = request.args.get('year', type=int)
    if not year:
        year = datetime.now().year
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        if not settings:
            settings = {'kiasi_kwa_mwezi': 5000, 'tarehe_penalty': 15, 'penalty_asilimia': 10}
        
        for month in range(1, 13):
            existing = conn.execute("SELECT * FROM ada_calendar WHERE mwaka = ? AND mwezi = ? LIMIT 1", (year, month)).fetchone()
            if not existing:
                wanakwaya = conn.execute("SELECT id FROM wanakwaya WHERE status = 'active'").fetchall()
                for w in wanakwaya:
                    conn.execute("INSERT INTO ada_calendar (mwanakwaya_id, mwaka, mwezi, kiasi_kinachotakiwa, imelipwa) VALUES (?, ?, ?, ?, 0)", (w['id'], year, month, settings['kiasi_kwa_mwezi']))
                conn.commit()
        
        members_by_voice = {}
        for voice in ['Soprano', 'Alto', 'Tenor', 'Bass']:
            members = conn.execute("SELECT w.id, w.jina, w.simu, w.sauti FROM wanakwaya w WHERE w.sauti = ? AND w.status = 'active' ORDER BY w.jina", (voice,)).fetchall()
            members_list = []
            for idx, m in enumerate(members, 1):
                prefix = {'Soprano': 'S', 'Alto': 'A', 'Tenor': 'T', 'Bass': 'B'}.get(voice, 'X')
                member_number = f"{prefix}{str(idx).zfill(3)}"
                members_list.append({'id': m['id'], 'jina': m['jina'], 'simu': m['simu'], 'sauti': m['sauti'], 'member_number': member_number})
            members_by_voice[voice] = members_list
        
        payment_data = {}
        records = conn.execute("SELECT mwanakwaya_id, mwezi, kiasi_kilicholipwa, imelipwa, overpayment, receipt_no, tarehe_malipo FROM ada_calendar WHERE mwaka = ?", (year,)).fetchall()
        for rec in records:
            if rec['mwanakwaya_id'] not in payment_data:
                payment_data[rec['mwanakwaya_id']] = {}
            payment_data[rec['mwanakwaya_id']][rec['mwezi']] = {
                'kilicholipwa': rec['kiasi_kilicholipwa'], 'imelipwa': rec['imelipwa'],
                'overpayment': rec['overpayment'], 'receipt_no': rec['receipt_no'], 'tarehe_malipo': rec['tarehe_malipo']
            }
        
        months = ['Januari', 'Februari', 'Machi', 'Aprili', 'Mei', 'Juni', 'Julai', 'Agosti', 'Septemba', 'Oktoba', 'Novemba', 'Desemba']
    
    return render_template('ada_calendar.html', members_by_voice=members_by_voice, payment_data=payment_data, months=months, current_year=year, settings=settings)

@app.route('/api/ada/get_month_data', methods=['POST'])
def api_get_month_data():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('member_id')
    mwaka = data.get('mwaka')
    mwezi = data.get('mwezi')
    
    with get_db() as conn:
        record = conn.execute("SELECT * FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi = ?", (member_id, mwaka, mwezi)).fetchone()
        member = conn.execute("SELECT id, jina, sauti, simu FROM wanakwaya WHERE id = ?", (member_id,)).fetchone()
        
        voice = member['sauti']
        prefix = {'Soprano': 'S', 'Alto': 'A', 'Tenor': 'T', 'Bass': 'B'}.get(voice, 'X')
        count = conn.execute("SELECT COUNT(*) as c FROM wanakwaya WHERE sauti = ? AND id <= ? AND status = 'active'", (voice, member_id)).fetchone()
        member_number = f"{prefix}{str(count['c']).zfill(3)}"
        
        if not record:
            settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
            kiasi = settings['kiasi_kwa_mwezi'] if settings else 5000
            return jsonify({'success': True, 'member': {'jina': member['jina'], 'sauti': member['sauti'], 'simu': member['simu'], 'member_number': member_number}, 'record': {'kiasi_kinachotakiwa': kiasi, 'kiasi_kilicholipwa': 0, 'imelipwa': 0, 'overpayment': 0}, 'previous_debt': 0})
        
        previous_debt = conn.execute("SELECT SUM(kiasi_kinachotakiwa - kiasi_kilicholipwa) as debt FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi < ? AND (kiasi_kinachotakiwa - kiasi_kilicholipwa) > 0", (member_id, mwaka, mwezi)).fetchone()
        
        return jsonify({
            'success': True,
            'member': {'jina': member['jina'], 'sauti': member['sauti'], 'simu': member['simu'], 'member_number': member_number},
            'record': {'id': record['id'], 'kiasi_kinachotakiwa': record['kiasi_kinachotakiwa'], 'kiasi_kilicholipwa': record['kiasi_kilicholipwa'], 'imelipwa': record['imelipwa'], 'overpayment': record['overpayment'], 'receipt_no': record['receipt_no'], 'tarehe_malipo': record['tarehe_malipo']},
            'previous_debt': previous_debt['debt'] if previous_debt and previous_debt['debt'] else 0
        })

@app.route('/api/ada/pay_month', methods=['POST'])
def api_pay_month():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    member_id = data.get('member_id')
    mwaka = data.get('mwaka')
    mwezi = data.get('mwezi')
    kiasi = float(data.get('kiasi', 0))
    maelezo = data.get('maelezo', 'Malipo ya ada')
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        kiasi_kwa_mwezi = settings['kiasi_kwa_mwezi'] if settings else 5000
        
        previous_months = conn.execute("SELECT id, mwezi, kiasi_kinachotakiwa, kiasi_kilicholipwa FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi < ? AND (kiasi_kinachotakiwa - kiasi_kilicholipwa) > 0 ORDER BY mwezi ASC", (member_id, mwaka, mwezi)).fetchall()
        
        remaining = kiasi
        receipt_no = f"RCP-{datetime.now().strftime('%Y%m%d%H%M%S')}-{member_id}"
        
        for prev in previous_months:
            debt = prev['kiasi_kinachotakiwa'] - prev['kiasi_kilicholipwa']
            if remaining <= 0:
                break
            if remaining >= debt:
                new_paid = prev['kiasi_kilicholipwa'] + debt
                conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = 1, tarehe_malipo = ?, receipt_no = ? WHERE id = ?", (new_paid, datetime.now().date().isoformat(), receipt_no, prev['id']))
                remaining -= debt
            else:
                new_paid = prev['kiasi_kilicholipwa'] + remaining
                conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = 2, tarehe_malipo = ?, receipt_no = ? WHERE id = ?", (new_paid, datetime.now().date().isoformat(), receipt_no, prev['id']))
                remaining = 0
                break
        
        current = conn.execute("SELECT * FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi = ?", (member_id, mwaka, mwezi)).fetchone()
        
        if not current:
            conn.execute("INSERT INTO ada_calendar (mwanakwaya_id, mwaka, mwezi, kiasi_kinachotakiwa) VALUES (?, ?, ?, ?)", (member_id, mwaka, mwezi, kiasi_kwa_mwezi))
            current = conn.execute("SELECT * FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi = ?", (member_id, mwaka, mwezi)).fetchone()
        
        current_debt = current['kiasi_kinachotakiwa'] - current['kiasi_kilicholipwa']
        
        if remaining >= current_debt:
            new_paid = current['kiasi_kilicholipwa'] + current_debt
            overpayment = remaining - current_debt
            imelipwa = 1 if overpayment <= 0 else 3
            conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = ?, overpayment = ?, tarehe_malipo = ?, receipt_no = ? WHERE id = ?", (new_paid, imelipwa, max(0, overpayment), datetime.now().date().isoformat(), receipt_no, current['id']))
            
            if overpayment > 0:
                future_months = conn.execute("SELECT id, mwezi, kiasi_kinachotakiwa, kiasi_kilicholipwa FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi > ? ORDER BY mwezi ASC", (member_id, mwaka, mwezi)).fetchall()
                remaining_over = overpayment
                for future in future_months:
                    if remaining_over <= 0:
                        break
                    future_debt = future['kiasi_kinachotakiwa'] - future['kiasi_kilicholipwa']
                    if remaining_over >= future_debt:
                        new_future_paid = future['kiasi_kilicholipwa'] + future_debt
                        remaining_over -= future_debt
                        conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = 1 WHERE id = ?", (new_future_paid, future['id']))
                    else:
                        new_future_paid = future['kiasi_kilicholipwa'] + remaining_over
                        conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = 2 WHERE id = ?", (new_future_paid, future['id']))
                        remaining_over = 0
        else:
            new_paid = current['kiasi_kilicholipwa'] + remaining
            conn.execute("UPDATE ada_calendar SET kiasi_kilicholipwa = ?, imelipwa = 2, tarehe_malipo = ?, receipt_no = ? WHERE id = ?", (new_paid, datetime.now().date().isoformat(), receipt_no, current['id']))
        
        conn.execute("INSERT INTO mapato (chanzo, kiasi, maelezo, tarehe) VALUES (?, ?, ?, ?)", (f"Ada - Mwezi {mwezi}/{mwaka}", kiasi, f"Malipo kutoka member #{member_id}", datetime.now().date().isoformat()))
        conn.commit()
        
        return jsonify({'success': True, 'message': 'Malipo yamekamilika!', 'receipt_no': receipt_no})

@app.route('/api/ada/get_voice_stats', methods=['POST'])
def api_get_voice_stats():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    voice = data.get('voice')
    mwaka = data.get('mwaka')
    mwezi = data.get('mwezi')
    
    with get_db() as conn:
        members = conn.execute("SELECT id FROM wanakwaya WHERE sauti = ? AND status = 'active'", (voice,)).fetchall()
        total_members = len(members)
        if total_members == 0:
            return jsonify({'success': True, 'percentage': 0, 'total_members': 0})
        
        paid_count = partial_count = unpaid_count = 0
        total_amount = paid_amount = 0
        
        for member in members:
            record = conn.execute("SELECT kiasi_kinachotakiwa, kiasi_kilicholipwa, imelipwa FROM ada_calendar WHERE mwanakwaya_id = ? AND mwaka = ? AND mwezi = ?", (member['id'], mwaka, mwezi)).fetchone()
            if record:
                total_amount += record['kiasi_kinachotakiwa']
                paid_amount += record['kiasi_kilicholipwa']
                if record['imelipwa'] == 1:
                    paid_count += 1
                elif record['imelipwa'] == 2:
                    partial_count += 1
                else:
                    unpaid_count += 1
            else:
                unpaid_count += 1
                settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
                default_amount = settings['kiasi_kwa_mwezi'] if settings else 5000
                total_amount += default_amount
        
        percentage = (paid_amount / total_amount * 100) if total_amount > 0 else 0
        
        return jsonify({'success': True, 'percentage': percentage, 'total_members': total_members, 'paid_count': paid_count, 'partial_count': partial_count, 'unpaid_count': unpaid_count, 'total_amount': total_amount, 'paid_amount': paid_amount})

@app.route('/api/ada/get_settings', methods=['GET'])
def api_get_settings():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        settings = conn.execute("SELECT * FROM ada_settings ORDER BY id DESC LIMIT 1").fetchone()
        if not settings:
            settings = {'kiasi_kwa_mwezi': 5000, 'tarehe_penalty': 15, 'penalty_asilimia': 10}
        return jsonify({'kiasi_kwa_mwezi': settings['kiasi_kwa_mwezi'], 'tarehe_penalty': settings['tarehe_penalty'], 'penalty_asilimia': settings['penalty_asilimia']})

@app.route('/api/ada/update_settings', methods=['POST'])
def api_update_settings():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.get_json()
    kiasi_kwa_mwezi = data.get('kiasi_kwa_mwezi')
    tarehe_penalty = data.get('tarehe_penalty')
    penalty_asilimia = data.get('penalty_asilimia')
    
    with get_db() as conn:
        now = datetime.now()
        conn.execute("INSERT INTO ada_settings (kiasi_kwa_mwezi, tarehe_penalty, penalty_asilimia, mwaka, mwezi, imeanzishwa) VALUES (?, ?, ?, ?, ?, ?)", (kiasi_kwa_mwezi, tarehe_penalty, penalty_asilimia, now.year, now.month, now.date()))
        conn.commit()
        return jsonify({'success': True, 'message': 'Mipangilio imehifadhiwa'})

@app.route('/api/wanakwaya/details/<int:id>')
def api_wanakwaya_details(id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    with get_db() as conn:
        member = conn.execute("""
            SELECT w.*, COALESCE(SUM(a.kiasi_kinachotakiwa), 0) as total_fees, COALESCE(SUM(m.kiasi), 0) as paid_fees
            FROM wanakwaya w
            LEFT JOIN ada_monthly a ON a.mwanakwaya_id = w.id AND a.mwaka = strftime('%Y', 'now')
            LEFT JOIN ada_malipo m ON m.mwanakwaya_id = w.id
            WHERE w.id = ? GROUP BY w.id
        """, (id,)).fetchone()
        
        if member:
            return jsonify(dict(member))
        return jsonify({'error': 'Member not found'}), 404

# ============ RIPOTI NA ANALYTICS ============

@app.route('/ripoti')
def ripoti_page():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('ripoti.html')

@app.route('/api/ripoti/data')
def api_ripoti_data():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    start_date = request.args.get('start', '2026-01-01')
    end_date = request.args.get('end', '2026-12-31')
    voice = request.args.get('voice', 'all')
    
    with get_db() as conn:
        voice_filter = ""
        if voice != 'all':
            voice_filter = f"AND w.sauti = '{voice}'"
        
                # Attendance data by month - fix ambiguous column
        attendance_data = conn.execute(f"""
            SELECT strftime('%Y-%m', d.tarehe) as month,
                   COUNT(*) as total_attendance,
                   SUM(CASE WHEN d.status = 'present' THEN 1 ELSE 0 END) as present_count,
                   ROUND(CAST(SUM(CASE WHEN d.status = 'present' THEN 1 ELSE 0 END) AS FLOAT) / COUNT(*) * 100, 1) as percentage
            FROM mahudhurio_detailed d
            JOIN wanakwaya w ON d.mwanakwaya_id = w.id
            WHERE d.tarehe BETWEEN ? AND ? AND w.status = 'active' {voice_filter}
            GROUP BY strftime('%Y-%m', d.tarehe)
            ORDER BY month
        """, (start_date, end_date)).fetchall()
        
        # Income data by month
        income_data = conn.execute("""
            SELECT strftime('%Y-%m', date) as month, SUM(amount) as total_income
            FROM mapato_records r
            JOIN mapato_sources s ON r.source_id = s.id
            WHERE date BETWEEN ? AND ?
            GROUP BY strftime('%Y-%m', date)
            ORDER BY month
        """, (start_date, end_date)).fetchall()
        
        # Income by source
        source_income = conn.execute("""
            SELECT s.name, SUM(r.amount) as total
            FROM mapato_records r
            JOIN mapato_sources s ON r.source_id = s.id
            WHERE date BETWEEN ? AND ?
            GROUP BY s.name
            ORDER BY total DESC
        """, (start_date, end_date)).fetchall()
        
        # Active members count
        active_members = conn.execute("SELECT COUNT(*) as count FROM wanakwaya WHERE status = 'active'").fetchone()
        
        # Combine data
        months = sorted(list(set([a['month'] for a in attendance_data] + [i['month'] for i in income_data])))
        attendance_dict = {a['month']: {'total': a['total_attendance'], 'percentage': a['percentage']} for a in attendance_data}
        income_dict = {i['month']: i['total_income'] for i in income_data}
        
        attendance_vals = []
        income_vals = []
        monthly_data = []
        
        for month in months:
            att = attendance_dict.get(month, {'total': 0, 'percentage': 0})
            inc = income_dict.get(month, 0)
            attendance_vals.append(att['total'])
            income_vals.append(inc)
            monthly_data.append({
                'month': month,
                'attendance': att['total'],
                'percentage': att['percentage'],
                'income': inc,
                'penalty': 0
            })
        
        total_attendance = sum(attendance_vals)
        total_income = sum(income_vals)
        
        return jsonify({
            'success': True,
            'months': months,
            'attendance_data': attendance_vals,
            'income_data': income_vals,
            'income_labels': [s['name'] for s in source_income],
            'income_by_source': [s['total'] for s in source_income],
            'monthly_data': monthly_data,
            'stats': {
                'total_attendance': total_attendance,
                'total_income': total_income,
                'total_penalty': 0,
                'active_members': active_members['count']
            }
        })

@app.template_filter('format_number')
def format_number(value):
    try:
        return f"{int(value):,}"
    except:
        return str(value)

# ============ USER MANAGEMENT APIs ============

@app.route('/users')
def users_page():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('users.html')

@app.route('/api/users')
def api_get_users():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        users = conn.execute('''
            SELECT w.id, w.username, w.full_name, w.role_id, r.name as role_name, w.last_login
            FROM watumiaji w JOIN user_roles r ON w.role_id = r.id ORDER BY w.id
        ''').fetchall()
        return jsonify({'success': True, 'users': [dict(u) for u in users]})

@app.route('/api/users/<int:id>')
def api_get_user(id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    with get_db() as conn:
        user = conn.execute('SELECT id, username, full_name, role_id FROM watumiaji WHERE id = ?', (id,)).fetchone()
        if not user:
            return jsonify({'success': False, 'message': 'User not found'}), 404
        return jsonify({'success': True, 'user': dict(user)})

@app.route('/api/users', methods=['POST'])
def api_create_user():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.json
    username = data.get('username')
    password = data.get('password')
    full_name = data.get('full_name', '')
    role_id = data.get('role_id', 4)
    
    if not username or not password:
        return jsonify({'success': False, 'message': 'Username na password zinahitajika'}), 400
    
    with get_db() as conn:
        existing = conn.execute('SELECT id FROM watumiaji WHERE username = ?', (username,)).fetchone()
        if existing:
            return jsonify({'success': False, 'message': 'Username tayari ipo'}), 400
        
        conn.execute('INSERT INTO watumiaji (username, password, full_name, role_id) VALUES (?, ?, ?, ?)',
                    (username, generate_password_hash(password), full_name, role_id))
        conn.commit()
        return jsonify({'success': True, 'message': 'Mtumiaji ameongezwa'})

@app.route('/api/users/<int:id>', methods=['PUT'])
def api_update_user(id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    data = request.json
    username = data.get('username')
    password = data.get('password')
    full_name = data.get('full_name', '')
    role_id = data.get('role_id', 4)
    
    with get_db() as conn:
        if password:
            conn.execute('UPDATE watumiaji SET username = ?, password = ?, full_name = ?, role_id = ? WHERE id = ?',
                        (username, generate_password_hash(password), full_name, role_id, id))
        else:
            conn.execute('UPDATE watumiaji SET username = ?, full_name = ?, role_id = ? WHERE id = ?',
                        (username, full_name, role_id, id))
        conn.commit()
        return jsonify({'success': True, 'message': 'Mtumiaji amehaririwa'})

@app.route('/api/users/<int:id>', methods=['DELETE'])
def api_delete_user(id):
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    if id == session['user_id']:
        return jsonify({'success': False, 'message': 'Huwezi kujifuta mwenyewe!'}), 400
    
    with get_db() as conn:
        conn.execute('DELETE FROM watumiaji WHERE id = ?', (id,))
        conn.commit()
        return jsonify({'success': True, 'message': 'Mtumiaji amefutwa'})

if __name__ == '__main__':
    print("\n" + "=" * 50)
    print("🚀 MFUMO WA KWAYA MT. BONIFASI")
    print("📍 http://127.0.0.1:5000")
    print("👤 admin | 🔑 admin123")
    print("=" * 50 + "\n")
    app.run(debug=True, port=5000)