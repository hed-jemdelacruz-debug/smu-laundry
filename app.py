import sqlite3
import hashlib
import time
import math
import os
from flask import Flask, request, render_template_string, redirect, url_for, session, flash, Response

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'smu_laundry_secret_key_2026_change_me')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, 'smu_laundry_web.db')

LOAD_KG = 8
RATES = {'Wash & Fold': 80.0, 'Wash & Dry': 100.0, 'Dry Cleaning': 150.0}

DEFAULT_DETERGENT = 'Shop Detergent'
DEFAULT_FABCON = 'Shop Fabcon'

DETERGENTS = {DEFAULT_DETERGENT: 0.0, 'Ariel': 8.0, 'Breeze': 8.0, 'Tide': 6.0, 'Surf': 5.0, 'Pride': 5.0}
FABCONS = {DEFAULT_FABCON: 0.0, 'Downy': 6.0, 'Comfort': 5.0, 'Surf Fabcon': 4.0, 'Del Fabcon': 4.0}

NO_ADDON_SERVICES = ['Dry Cleaning']
 
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            weight_kg REAL NOT NULL,
            total_amount REAL NOT NULL,
            payment_status TEXT NOT NULL,
            order_status TEXT NOT NULL,
            created_by TEXT DEFAULT 'Staff',
            payment_method TEXT,
            release_type TEXT DEFAULT 'Pick-up',
            delivery_address TEXT,
            detergent TEXT DEFAULT 'Shop Detergent',
            fabcon TEXT DEFAULT 'Shop Fabcon',
            addon_total REAL DEFAULT 0
        )
    """)

    cur.execute("PRAGMA table_info(orders)")
    columns = [c[1] for c in cur.fetchall()]
    new_columns = {
        'payment_method': 'TEXT',
        'release_type': "TEXT DEFAULT 'Pick-up'",
        'delivery_address': 'TEXT',
        'detergent': "TEXT DEFAULT 'Shop Detergent'",
        'fabcon': "TEXT DEFAULT 'Shop Fabcon'",
        'addon_total': 'REAL DEFAULT 0',
    }
    for name, col_type in new_columns.items():
        if name not in columns:
            cur.execute(f"ALTER TABLE orders ADD COLUMN {name} {col_type}")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    for username, password, role in [("admin", "admin123", "Admin"), ("staff", "staff123", "Staff")]:
        pwd_hash = hashlib.sha256(password.encode()).hexdigest()
        cur.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, pwd_hash, role)
        )

    conn.commit()
    conn.close()

THEME_SCRIPT = """
<script>
function applyTheme() {
    var mode = localStorage.getItem('theme') || 'system';
    var systemDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    var dark = (mode === 'dark') || (mode === 'system' && systemDark);
    document.documentElement.setAttribute('data-bs-theme', dark ? 'dark' : 'light');
    var box = document.getElementById('themeSelect');
    if (box) { box.value = mode; }
}
function setTheme(mode) {
    localStorage.setItem('theme', mode);
    applyTheme();
}
applyTheme();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);
document.addEventListener('DOMContentLoaded', applyTheme);
</script>
"""

THEME_SELECT = """
<select id="themeSelect" class="form-select form-select-sm" style="width:auto;" onchange="setTheme(this.value)">
    <option value="light">Light</option>
    <option value="dark">Dark</option>
    <option value="system">System</option>
</select>
"""

LOGIN_HTML = """
<!DOCTYPE html>
<html lang="en" data-bs-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SMU Laundry - Login</title>
    <!--THEME_SCRIPT-->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            background: radial-gradient(circle at 18% 35%, #4d3f85 0%, #2a2247 55%, #171329 100%);
            background-image: url('{{ url_for("brand") }}');
            background-repeat: no-repeat;
            background-position: 12% center;
            background-size: 420px auto;
        }
        @media (min-width: 992px) { body { justify-content: flex-end; padding-right: 9vw; } }
        @media (max-width: 991px) { body { background-position: center 20px; background-size: 160px auto; padding-top: 165px; } }
        .login-card {
            width: 100%;
            max-width: 420px;
            margin: 20px;
            border: 1px solid rgba(255, 199, 44, 0.28);
            border-radius: 16px;
            box-shadow: 0 20px 45px rgba(0,0,0,0.45);
            backdrop-filter: blur(10px);
        }
        .card-top {
            text-align: center;
            padding: 20px;
            background: linear-gradient(135deg, #002B49 0%, #00416e 100%);
            color: #fff;
            border-top-left-radius: 16px;
            border-top-right-radius: 16px;
            border-bottom: 4px solid #FFC72C;
        }
        .btn-smu { background: linear-gradient(135deg, #002B49, #004777); color: #FFC72C; font-weight: 700; border: 1px solid rgba(255,199,44,0.4); }
        .btn-smu:hover { background: linear-gradient(135deg, #001f35, #003357); color: #ffd454; }
        .theme-corner { position: fixed; top: 12px; right: 12px; z-index: 10; }
        [data-bs-theme="dark"] {
            --bs-body-bg: #252f42;       --bs-body-bg-rgb: 37, 47, 66;
            --bs-secondary-bg: #323f57;  --bs-secondary-bg-rgb: 50, 63, 87;
            --bs-tertiary-bg: #2c384e;   --bs-tertiary-bg-rgb: 44, 56, 78;
            --bs-border-color: #4d5d7a;
            --bs-body-color: #f1f5fb;
            --bs-secondary-color: rgba(241, 245, 251, 0.72);
        }
    </style>
</head>
<body>
    <div class="theme-corner"><!--THEME_SELECT--></div>

    <div class="card login-card bg-body">
        <div class="card-top">
            <h5 class="fw-bold mb-0">SAINT MARY'S UNIVERSITY</h5>
            <small class="fw-bold" style="color:#FFC72C;">LAUNDRY MANAGEMENT SYSTEM</small>
        </div>
        <div class="card-body p-4">
            <h5 class="fw-bold mb-3">Account Login</h5>

            {% with messages = get_flashed_messages(with_categories=true) %}
              {% for category, message in messages %}
                <div class="alert alert-{{ category }} py-2 text-center small">{{ message }}</div>
              {% endfor %}
            {% endwith %}

            <form action="/login" method="POST">
                <div class="mb-3">
                    <label class="form-label small fw-semibold">Username</label>
                    <input type="text" name="username" class="form-control" required placeholder="Enter username">
                </div>
                <div class="mb-3">
                    <label class="form-label small fw-semibold">Password</label>
                    <input type="password" name="password" class="form-control" required placeholder="Enter password">
                </div>
                <button type="submit" class="btn btn-smu w-100 py-2">LOG IN</button>
            </form>

            <div class="text-center text-secondary mt-4 small">
                <strong>Default accounts:</strong><br>
                Admin: <code>admin / admin123</code><br>
                Staff: <code>staff / staff123</code>
            </div>
        </div>
    </div>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en" data-bs-theme="light">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SMU Laundry Management System</title>
    <!--THEME_SCRIPT-->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        [data-bs-theme="dark"] {
            --bs-body-bg: #252f42;       --bs-body-bg-rgb: 37, 47, 66;
            --bs-secondary-bg: #323f57;  --bs-secondary-bg-rgb: 50, 63, 87;
            --bs-tertiary-bg: #2c384e;   --bs-tertiary-bg-rgb: 44, 56, 78;
            --bs-border-color: #4d5d7a;
            --bs-body-color: #f1f5fb;
            --bs-secondary-color: rgba(241, 245, 251, 0.72);
        }
        .navbar-smu { border-bottom: 4px solid #FFC72C; }
        .btn-smu { background: linear-gradient(135deg, #002B49, #004777); color: #FFC72C; font-weight: 600; border: 1px solid rgba(255,199,44,0.35); }
        .btn-smu:hover { background: linear-gradient(135deg, #001f35, #003357); color: #ffd454; }
        .table th { background-color: #002B49 !important; color: #FFC72C !important; font-size: 0.8rem; letter-spacing: 0.03em; white-space: nowrap; }
        .badge-status { font-size: 0.74rem; padding: 5px 10px; border-radius: 999px; }
        .stat-card { border-radius: 14px; transition: transform 0.15s ease, box-shadow 0.15s ease; }
        .stat-card:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(0,0,0,0.12); }
        .main-card { border-radius: 14px; border: 1px solid var(--bs-border-color); }
        @media print {
            nav, .no-print, .btn, .alert { display: none !important; }
            .card { border: none !important; box-shadow: none !important; }
        }
    </style>
</head>
<body class="bg-body-tertiary">

    <nav class="navbar navbar-smu bg-body py-2 shadow-sm">
        <div class="container-fluid px-4">
            <div class="d-flex align-items-center">
                <img src="{{ url_for('brand') }}" alt="logo" style="height:46px; border-radius:10px;">
                <div class="ms-3">
                    <div class="fw-bold">SAINT MARY'S UNIVERSITY</div>
                    <small class="text-secondary fw-bold">LAUNDRY MANAGEMENT SYSTEM</small>
                </div>
            </div>
            <div class="d-flex align-items-center gap-2 flex-wrap">
                <!--THEME_SELECT-->
                <span class="badge text-bg-dark py-2 px-3">[{{ session['role'] }}] {{ session['username'] }}</span>
                <button type="button" class="btn btn-outline-secondary btn-sm fw-semibold no-print" onclick="window.print()">Print</button>
                <a href="/logout" class="btn btn-danger btn-sm fw-bold">Log Out</a>
            </div>
        </div>
    </nav>

    <div class="container-fluid px-4 py-4">

        {% with messages = get_flashed_messages(with_categories=true) %}
          {% for category, message in messages %}
            <div class="alert alert-{{ category }} alert-dismissible fade show">
                {{ message }}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
          {% endfor %}
        {% endwith %}

        <div class="row g-3 mb-4">
            <div class="col-md-4">
                <div class="card stat-card p-3 border-start border-primary border-4">
                    <div class="small fw-bold text-secondary">TOTAL ORDERS</div>
                    <div class="fs-3 fw-bold">{{ orders|length }}</div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card stat-card p-3 border-start border-success border-4">
                    <div class="small fw-bold text-secondary">TOTAL REVENUE</div>
                    <div class="fs-3 fw-bold text-success">₱{{ "%.2f"|format(total_revenue) }}</div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card stat-card p-3 border-start border-warning border-4">
                    <div class="small fw-bold text-secondary">READY FOR RELEASE</div>
                    <div class="fs-3 fw-bold text-warning">{{ pending_count }}</div>
                </div>
            </div>
        </div>

        <div class="row g-4">
            <div class="col-lg-4 col-xl-3 no-print">
                <div class="card main-card p-3">
                    <h5 class="fw-bold mb-3">New Order</h5>
                    <form action="/add_order" method="POST">
                        <div class="mb-3">
                            <label class="form-label small fw-bold text-secondary">Customer Name</label>
                            <input type="text" name="customer_name" class="form-control" required placeholder="e.g. Juan Dela Cruz">
                        </div>
                        <div class="mb-3">
                            <label class="form-label small fw-bold text-secondary">Service</label>
                            <select name="service_type" id="serviceType" class="form-select">
                                {% for name, rate in rates.items() %}
                                <option value="{{ name }}">{{ name }} ₱{{ "%.0f"|format(rate) }} per load, max {{ load_kg }}kg</option>
                                {% endfor %}
                            </select>
                        </div>
                        <div class="mb-3">
                            <label class="form-label small fw-bold text-secondary">Weight kg</label>
                            <input type="number" step="0.1" min="0.1" name="weight_kg" id="weightKg" class="form-control" required placeholder="0.0">
                        </div>

                        <div id="addonBox">
                            <div class="mb-3">
                                <label class="form-label small fw-bold text-secondary">Detergent</label>
                                <select name="detergent" id="detergent" class="form-select">
                                    {% for name, price in detergents.items() %}
                                    <option value="{{ name }}">{{ name }}{% if price > 0 %} +₱{{ "%.0f"|format(price) }}{% else %} free{% endif %}</option>
                                    {% endfor %}
                                </select>
                            </div>
                            <div class="mb-3">
                                <label class="form-label small fw-bold text-secondary">Fabric Conditioner</label>
                                <select name="fabcon" id="fabcon" class="form-select">
                                    {% for name, price in fabcons.items() %}
                                    <option value="{{ name }}">{{ name }}{% if price > 0 %} +₱{{ "%.0f"|format(price) }}{% else %} free{% endif %}</option>
                                    {% endfor %}
                                </select>
                            </div>
                        </div>

                        <div class="mb-3">
                            <label class="form-label small fw-bold text-secondary">Pick-up or Delivery</label>
                            <select name="release_type" id="releaseType" class="form-select">
                                <option value="Pick-up">Pick-up</option>
                                <option value="Delivery">Free Delivery</option>
                            </select>
                        </div>
                        <div class="mb-3" id="addressBox" style="display:none;">
                            <label class="form-label small fw-bold text-secondary">Delivery Address</label>
                            <textarea name="delivery_address" id="deliveryAddress" class="form-control" rows="2" placeholder="Room / Dorm / Street"></textarea>
                        </div>

                        <div class="border rounded-3 p-2 mb-3 small bg-body-secondary">
                            <div class="d-flex justify-content-between"><span>Service <span id="pvLoads">0</span> load</span><span id="pvBase">₱0.00</span></div>
                            <div class="d-flex justify-content-between"><span>Detergent</span><span id="pvDet">₱0.00</span></div>
                            <div class="d-flex justify-content-between"><span>Fabcon</span><span id="pvFab">₱0.00</span></div>
                            <hr class="my-1">
                            <div class="d-flex justify-content-between fw-bold text-success fs-6"><span>TOTAL</span><span id="pvTotal">₱0.00</span></div>
                        </div>

                        <button type="submit" class="btn btn-smu w-100 py-2">+ Add Order</button>
                    </form>
                </div>

                {% if session['role'] == 'Admin' %}
                <div class="card main-card p-3 mt-4">
                    <h5 class="fw-bold mb-3">Add User</h5>
                    <form action="/add_user" method="POST">
                        <input type="text" name="new_username" class="form-control form-control-sm mb-2" placeholder="Username" required>
                        <input type="password" name="new_password" class="form-control form-control-sm mb-2" placeholder="Password" required>
                        <select name="new_role" class="form-select form-select-sm mb-3">
                            <option value="Staff">Staff</option>
                            <option value="Admin">Admin</option>
                        </select>
                        <button type="submit" class="btn btn-success btn-sm w-100 fw-bold">+ Add Account</button>
                    </form>
                </div>
                {% endif %}
            </div>

            <div class="col-lg-8 col-xl-9">
                <div class="card main-card p-3">
                    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                        <h5 class="fw-bold m-0">Orders</h5>
                        <div class="d-flex align-items-center gap-2 no-print">
                            <input type="text" id="orderSearch" class="form-control form-control-sm" placeholder="Search order, name, status..." style="width:220px;">
                            <a href="/" class="btn btn-outline-secondary btn-sm">Refresh</a>
                        </div>
                    </div>

                    {% if orders %}
                    <div class="table-responsive">
                        <table class="table table-hover align-middle" id="ordersTable">
                            <thead>
                                <tr>
                                    <th>ID</th><th>ORDER</th><th>CUSTOMER</th><th>SERVICE</th><th>DETERGENT / FABCON</th>
                                    <th>WEIGHT</th><th>TOTAL</th><th>PAYMENT</th><th>METHOD</th>
                                    <th>PICK-UP / DELIVERY</th><th>STATUS</th><th>ENCODER</th><th class="text-center no-print">ACTIONS</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for o in orders %}
                                <tr>
                                    <td>{{ o[0] }}</td>
                                    <td><strong class="text-primary">{{ o[1] }}</strong></td>
                                    <td class="fw-semibold">{{ o[2] }}</td>
                                    <td>{{ o[3] }}</td>
                                    <td>
                                        <div class="small">{{ o[12] }}</div>
                                        <div class="small text-secondary">{{ o[13] }}</div>
                                        {% if o[14] > 0 %}<div class="small text-success fw-bold">+₱{{ "%.2f"|format(o[14]) }}</div>{% endif %}
                                    </td>
                                    <td>{{ o[4] }} kg</td>
                                    <td class="fw-bold">₱{{ "%.2f"|format(o[5]) }}</td>
                                    <td>
                                        {% if o[6] == 'PAID' %}
                                            <span class="badge bg-success badge-status">PAID</span>
                                        {% else %}
                                            <span class="badge bg-danger badge-status">UNPAID</span>
                                        {% endif %}
                                    </td>
                                    <td>
                                        {% if o[9] %}<span class="badge bg-secondary badge-status">{{ o[9] }}</span>{% else %}-{% endif %}
                                    </td>
                                    <td>
                                        {% if o[10] == 'Delivery' %}
                                            <span class="badge bg-warning text-dark badge-status">Free Delivery</span>
                                            <div class="small text-secondary mt-1" style="max-width:170px;">{{ o[11] }}</div>
                                        {% else %}
                                            <span class="badge bg-dark badge-status">Pick-up</span>
                                        {% endif %}
                                    </td>
                                    <td>
                                        {% if o[7] == 'RELEASED' %}
                                            <span class="badge bg-primary badge-status">RELEASED</span>
                                        {% else %}
                                            <span class="badge bg-info text-dark badge-status">{{ o[7] }}</span>
                                        {% endif %}
                                    </td>
                                    <td><small class="text-secondary">{{ o[8] }}</small></td>
                                    <td class="text-center no-print">
                                        <div class="btn-group btn-group-sm">
                                            {% if o[6] == 'UNPAID' %}
                                                <button type="button" class="btn btn-warning fw-bold"
                                                        data-bs-toggle="modal" data-bs-target="#payModal"
                                                        data-order-id="{{ o[0] }}" data-order-no="{{ o[1] }}"
                                                        data-amount="{{ '%.2f'|format(o[5]) }}">Pay</button>
                                            {% elif o[7] != 'RELEASED' %}
                                                <a href="/release/{{ o[0] }}" class="btn btn-info text-white fw-bold">{% if o[10] == 'Delivery' %}Deliver{% else %}Release{% endif %}</a>
                                            {% else %}
                                                <span class="btn btn-outline-success disabled">Done</span>
                                            {% endif %}

                                            {% if session['role'] == 'Admin' %}
                                                <a href="/delete/{{ o[0] }}" class="btn btn-danger" onclick="return confirm('Delete order {{ o[1] }}?');">Delete</a>
                                            {% endif %}
                                        </div>
                                    </td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                    {% else %}
                    <div class="text-center py-5 text-secondary">No orders yet. Use the form to add one.</div>
                    {% endif %}
                </div>
            </div>
        </div>
    </div>

    <div class="modal fade" id="payModal" tabindex="-1">
        <div class="modal-dialog modal-dialog-centered modal-sm">
            <div class="modal-content">
                <form id="payForm" method="POST" action="">
                    <div class="modal-header">
                        <h6 class="modal-title fw-bold">Process Payment</h6>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body">
                        <div class="small text-secondary fw-bold">ORDER</div>
                        <div class="fw-bold text-primary mb-2" id="payOrderNo"></div>
                        <div class="small text-secondary fw-bold">AMOUNT TO PAY</div>
                        <div class="fs-4 fw-bold text-success mb-3" id="payAmount"></div>
                        <label class="form-label small fw-bold text-secondary">Payment Method</label>
                        <select name="payment_method" class="form-select">
                            <option value="Cash">Cash</option>
                            <option value="GCash">GCash</option>
                            <option value="Bank Transfer">Bank Transfer</option>
                        </select>
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-secondary btn-sm" data-bs-dismiss="modal">Cancel</button>
                        <button type="submit" class="btn btn-smu btn-sm">Confirm Payment</button>
                    </div>
                </form>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script>
        var RATES = {{ rates|tojson }};
        var DETERGENTS = {{ detergents|tojson }};
        var FABCONS = {{ fabcons|tojson }};
        var NO_ADDON = {{ no_addon|tojson }};
        var LOAD_KG = {{ load_kg }};

        var serviceType = document.getElementById('serviceType');
        var weightKg = document.getElementById('weightKg');
        var detergent = document.getElementById('detergent');
        var fabcon = document.getElementById('fabcon');
        var releaseType = document.getElementById('releaseType');

        function updatePrice() {
            var service = serviceType.value;
            var noAddon = NO_ADDON.indexOf(service) !== -1;

            document.getElementById('addonBox').style.display = noAddon ? 'none' : 'block';
            if (noAddon) {
                detergent.selectedIndex = 0;
                fabcon.selectedIndex = 0;
            }

            var weight = parseFloat(weightKg.value) || 0;
            var loads = weight > 0 ? Math.ceil(weight / LOAD_KG) : 0;
            var base = loads * RATES[service];
            document.getElementById('pvLoads').textContent = loads;
            var det = DETERGENTS[detergent.value] || 0;
            var fab = FABCONS[fabcon.value] || 0;

            document.getElementById('pvBase').textContent = '₱' + base.toFixed(2);
            document.getElementById('pvDet').textContent = '₱' + det.toFixed(2);
            document.getElementById('pvFab').textContent = '₱' + fab.toFixed(2);
            document.getElementById('pvTotal').textContent = '₱' + (base + det + fab).toFixed(2);
        }
        serviceType.addEventListener('change', updatePrice);
        weightKg.addEventListener('input', updatePrice);
        detergent.addEventListener('change', updatePrice);
        fabcon.addEventListener('change', updatePrice);
        updatePrice();

        releaseType.addEventListener('change', function () {
            var isDelivery = releaseType.value === 'Delivery';
            document.getElementById('addressBox').style.display = isDelivery ? 'block' : 'none';
            document.getElementById('deliveryAddress').required = isDelivery;
        });

        document.getElementById('payModal').addEventListener('show.bs.modal', function (event) {
            var btn = event.relatedTarget;
            document.getElementById('payOrderNo').textContent = btn.getAttribute('data-order-no');
            document.getElementById('payAmount').textContent = '₱' + btn.getAttribute('data-amount');
            document.getElementById('payForm').action = '/pay/' + btn.getAttribute('data-order-id');
        });

        var searchInput = document.getElementById('orderSearch');
        if (searchInput) {
            searchInput.addEventListener('input', function () {
                var q = this.value.toLowerCase().trim();
                var rows = document.querySelectorAll('#ordersTable tbody tr');
                rows.forEach(function (row) {
                    row.style.display = row.textContent.toLowerCase().indexOf(q) !== -1 ? '' : 'none';
                });
            });
        }
    </script>
</body>
</html>
"""

LOGIN_HTML = LOGIN_HTML.replace('<!--THEME_SCRIPT-->', THEME_SCRIPT).replace('<!--THEME_SELECT-->', THEME_SELECT)
DASHBOARD_HTML = DASHBOARD_HTML.replace('<!--THEME_SCRIPT-->', THEME_SCRIPT).replace('<!--THEME_SELECT-->', THEME_SELECT)

BRAND_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240" width="240" height="240">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#002B49"/>
      <stop offset="100%" stop-color="#352d58"/>
    </linearGradient>
  </defs>
  <rect x="16" y="16" width="208" height="208" rx="34" fill="url(#bgGrad)" stroke="#FFC72C" stroke-width="8"/>
  <circle cx="72" cy="52" r="8" fill="#FFC72C"/>
  <circle cx="98" cy="52" r="8" fill="#4cd964"/>
  <rect x="132" y="44" width="52" height="16" rx="8" fill="#1e243b" stroke="#FFC72C" stroke-width="2"/>
  <circle cx="120" cy="134" r="58" fill="#181c30" stroke="#FFC72C" stroke-width="7"/>
  <circle cx="120" cy="134" r="42" fill="none" stroke="#64b5f6" stroke-width="3" stroke-dasharray="14 8"/>
  <path d="M84 138 Q102 118 120 138 T156 138 L156 164 Q120 176 84 164 Z" fill="#29b6f6" opacity="0.85"/>
  <circle cx="104" cy="122" r="6" fill="#ffffff" opacity="0.7"/>
  <circle cx="136" cy="116" r="4" fill="#ffffff" opacity="0.65"/>
</svg>"""

@app.after_request
def no_cache(resp):
    if request.endpoint != 'brand':
        resp.headers['Cache-Control'] = 'no-store'
    return resp

@app.route('/brand.svg')
def brand():
    return Response(BRAND_SVG, mimetype='image/svg+xml')

@app.route('/')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        SELECT order_id, order_number, customer_name, service_type, weight_kg, total_amount,
               payment_status, order_status, created_by, payment_method,
               COALESCE(release_type, 'Pick-up'), COALESCE(delivery_address, ''),
               COALESCE(detergent, ?), COALESCE(fabcon, ?), COALESCE(addon_total, 0)
        FROM orders ORDER BY order_id DESC
    """, (DEFAULT_DETERGENT, DEFAULT_FABCON))
    orders = cur.fetchall()

    cur.execute("SELECT SUM(total_amount) FROM orders WHERE payment_status = 'PAID'")
    total_revenue = cur.fetchone()[0] or 0.0

    cur.execute("SELECT COUNT(*) FROM orders WHERE order_status = 'READY FOR RELEASE'")
    pending_count = cur.fetchone()[0]
    conn.close()

    return render_template_string(
        DASHBOARD_HTML,
        orders=orders,
        total_revenue=total_revenue,
        pending_count=pending_count,
        rates=RATES,
        detergents=DETERGENTS,
        fabcons=FABCONS,
        no_addon=NO_ADDON_SERVICES,
        load_kg=LOAD_KG
    )

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        pwd_hash = hashlib.sha256(password.encode()).hexdigest()

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT username, role FROM users WHERE username = ? AND password_hash = ?", (username, pwd_hash))
        account = cur.fetchone()
        conn.close()

        if account:
            session['username'] = account[0]
            session['role'] = account[1]
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'danger')

    return render_template_string(LOGIN_HTML)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/add_order', methods=['POST'])
def add_order():
    if 'username' not in session:
        return redirect(url_for('login'))

    customer_name = request.form['customer_name'].strip()
    if not customer_name:
        flash('Customer name is required.', 'danger')
        return redirect(url_for('dashboard'))

    service_type = request.form['service_type']
    if service_type not in RATES:
        service_type = 'Wash & Fold'

    try:
        weight_kg = float(request.form['weight_kg'])
    except ValueError:
        weight_kg = 0.0
    if weight_kg <= 0:
        flash('Weight must be greater than 0.', 'danger')
        return redirect(url_for('dashboard'))

    release_type = request.form.get('release_type', 'Pick-up')
    if release_type not in ('Pick-up', 'Delivery'):
        release_type = 'Pick-up'
    delivery_address = request.form.get('delivery_address', '').strip()
    if release_type == 'Delivery' and not delivery_address:
        flash('Delivery address is required for delivery orders.', 'danger')
        return redirect(url_for('dashboard'))
    if release_type == 'Pick-up':
        delivery_address = ''

    detergent = request.form.get('detergent', DEFAULT_DETERGENT)
    fabcon = request.form.get('fabcon', DEFAULT_FABCON)
    if detergent not in DETERGENTS:
        detergent = DEFAULT_DETERGENT
    if fabcon not in FABCONS:
        fabcon = DEFAULT_FABCON
    if service_type in NO_ADDON_SERVICES:
        detergent = DEFAULT_DETERGENT
        fabcon = DEFAULT_FABCON

    addon_total = DETERGENTS[detergent] + FABCONS[fabcon]
    loads = math.ceil(weight_kg / LOAD_KG)
    total_amount = loads * RATES[service_type] + addon_total
    order_number = "SMU-" + str(int(time.time() * 1000))[-6:]

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (
            order_number, customer_name, service_type, weight_kg, total_amount,
            payment_status, order_status, created_by, payment_method,
            release_type, delivery_address, detergent, fabcon, addon_total
        )
        VALUES (?, ?, ?, ?, ?, 'UNPAID', 'IN PROGRESS', ?, NULL, ?, ?, ?, ?, ?)
    """, (
        order_number, customer_name, service_type, weight_kg, total_amount,
        session['username'], release_type, delivery_address, detergent, fabcon, addon_total
    ))
    conn.commit()
    conn.close()

    flash(f'Order {order_number} added for {customer_name} ₱{total_amount:.2f}.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/pay/<int:order_id>', methods=['POST'])
def pay_order(order_id):
    if 'username' not in session:
        return redirect(url_for('login'))

    method = request.form.get('payment_method', 'Cash')
    if method not in ('Cash', 'GCash', 'Bank Transfer'):
        method = 'Cash'

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        UPDATE orders
        SET payment_status = 'PAID',
            payment_method = ?,
            order_status = CASE WHEN order_status = 'IN PROGRESS' THEN 'READY FOR RELEASE' ELSE order_status END
        WHERE order_id = ?
    """, (method, order_id))
    conn.commit()
    conn.close()

    flash(f'Order {order_id} marked as PAID via {method}.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/release/<int:order_id>')
def release_order(order_id):
    if 'username' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("UPDATE orders SET order_status = 'RELEASED' WHERE order_id = ?", (order_id,))
    conn.commit()
    conn.close()

    flash(f'Order {order_id} marked as RELEASED.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/delete/<int:order_id>')
def delete_order(order_id):
    if 'username' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'Admin':
        flash('Admin access required to delete orders.', 'danger')
        return redirect(url_for('dashboard'))

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
    conn.commit()
    conn.close()

    flash(f'Order {order_id} deleted.', 'warning')
    return redirect(url_for('dashboard'))

@app.route('/add_user', methods=['POST'])
def add_user():
    if 'username' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'Admin':
        flash('Admin access required.', 'danger')
        return redirect(url_for('dashboard'))

    new_username = request.form.get('new_username', '').strip()
    new_password = request.form.get('new_password', '').strip()
    new_role = request.form.get('new_role', 'Staff')
    if new_role not in ('Staff', 'Admin'):
        new_role = 'Staff'

    if not new_username or not new_password:
        flash('Username and password are required.', 'danger')
        return redirect(url_for('dashboard'))

    pwd_hash = hashlib.sha256(new_password.encode()).hexdigest()
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)", (new_username, pwd_hash, new_role))
        conn.commit()
        flash(f'Account {new_username} {new_role} created.', 'success')
    except sqlite3.IntegrityError:
        flash(f'Username {new_username} already exists.', 'danger')
    finally:
        conn.close()

    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=False)