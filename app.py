from flask import Flask, render_template, request, redirect, url_for  # [web:22]
from flask_sqlalchemy import SQLAlchemy  # [web:36]
from sqlalchemy import func  # [web:81][web:75]
from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)  # [web:11][web:53]
from werkzeug.security import generate_password_hash, check_password_hash  # [web:58][web:68]
from datetime import datetime, date  # [web:2]

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key_here'  # [web:28]
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///expenses.db'  # [web:39] 
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ---------- Models ---------- 

class User(UserMixin, db.Model):  # [web:11]  
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)

class Category(db.Model):  # [file:1]
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)

class Expense(db.Model):  # [file:1]
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(200))
    date = db.Column(db.DateTime, default=datetime.utcnow)
    type = db.Column(db.String(10), default='expense')  # 'income' or 'expense'

    user = db.relationship('User', backref='expenses')
    category = db.relationship('Category', backref='expenses')

class Budget(db.Model):  # [file:1]  
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    limit = db.Column(db.Float, nullable=False)
    period = db.Column(db.String(20), default='monthly')

    user = db.relationship('User', backref='budgets')
    category = db.relationship('Category', backref='budgets')

# ---------- Login manager ----------

login_manager = LoginManager(app)  # [web:11]
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):  # [web:11]
    return User.query.get(int(user_id))

# ---------- Routes: basic ----------

@app.route('/')
def home():
    return render_template('home.html', user=current_user)

# ---------- Auth routes ----------  

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        if not username or not password:
            return render_template('register.html', error='All fields are required')

        existing = User.query.filter_by(username=username).first()
        if existing:
            return render_template('register.html', error='Username already exists')

        hashed = generate_password_hash(password)
        user = User(username=username, password=hashed)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid username or password')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

# ---------- Dashboard ----------

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)

# ---------- Expense routes ----------

@app.route('/add_expense', methods=['GET', 'POST'])
@login_required
def add_expense():
    if request.method == 'POST':
        try:
            amount = float(request.form.get('amount'))
        except (TypeError, ValueError):
            return render_template('add_expense.html', error='Amount must be a number')

        description = request.form.get('description')
        category_name = request.form.get('category')
        exp_type = request.form.get('type')  # income/expense

        if not category_name or not exp_type:
            return render_template('add_expense.html', error='All fields are required')

        category = Category.query.filter_by(name=category_name).first()
        if not category:
            category = Category(name=category_name)
            db.session.add(category)
            db.session.commit()

        expense = Expense(
            user_id=current_user.id,
            category_id=category.id,
            amount=amount,
            description=description,
            type=exp_type
        )
        db.session.add(expense)
        db.session.commit()
        return redirect(url_for('list_expenses'))

    return render_template('add_expense.html')

@app.route('/expenses')
@login_required
def list_expenses():
    expenses = (
        Expense.query
        .filter_by(user_id=current_user.id)
        .order_by(Expense.date.desc())
        .all()
    )  # [web:75]
    return render_template('expenses.html', expenses=expenses)

@app.route('/budgets', methods=['GET', 'POST'])
@login_required
def budgets():
    if request.method == 'POST':
        category_name = request.form.get('category')
        limit = request.form.get('limit')
        period = request.form.get('period')

        if not category_name or not limit or not period:
            return render_template('budgets.html', error='All fields are required')

        try:
            limit = float(limit)
        except (TypeError, ValueError):
            return render_template('budgets.html', error='Limit must be a number')

        # find or create category
        category = Category.query.filter_by(name=category_name).first()
        if not category:
            category = Category(name=category_name)
            db.session.add(category)
            db.session.commit()

        # update or create budget for this user + category + period
        budget = Budget.query.filter_by(
            user_id=current_user.id,
            category_id=category.id,
            period=period
        ).first()

        if budget:
            budget.limit = limit
        else:
            budget = Budget(
                user_id=current_user.id,
                category_id=category.id,
                period=period,
                limit=limit
            )
            db.session.add(budget)

        db.session.commit()
        return redirect(url_for('budgets'))

    user_budgets = (
        Budget.query
        .filter_by(user_id=current_user.id)
        .join(Category)
        .with_entities(Budget.id, Category.name, Budget.period, Budget.limit)
        .all()
    )
    return render_template('budgets.html', budgets=user_budgets)


@app.route('/reports')
@login_required
def reports():
    from datetime import date

    today = date.today()
    iso = today.isocalendar()
    week_start = date.fromisocalendar(iso.year, iso.week, 1)
    month_start = today.replace(day=1)

    q = Expense.query.filter_by(user_id=current_user.id)

    daily_total = (
        q.filter(func.date(Expense.date) == today)
         .with_entities(func.coalesce(func.sum(Expense.amount), 0.0))
         .scalar()
    )

    weekly_total = (
        q.filter(Expense.date >= week_start)
         .with_entities(func.coalesce(func.sum(Expense.amount), 0.0))
         .scalar()
    )

    monthly_total = (
        q.filter(Expense.date >= month_start)
         .with_entities(func.coalesce(func.sum(Expense.amount), 0.0))
         .scalar()
    )

    category_rows = (
        q.filter(Expense.date >= month_start)
         .join(Category)
         .with_entities(Category.name, func.sum(Expense.amount))
         .group_by(Category.name)
         .all()
    )

    # overspending alerts for monthly budgets
    alerts = []
    for name, total in category_rows:
        cat = Category.query.filter_by(name=name).first()
        if not cat:
            continue
        budget = Budget.query.filter_by(
            user_id=current_user.id,
            category_id=cat.id,
            period='monthly'
        ).first()
        if budget and total > budget.limit:
            alerts.append(f'You exceeded your monthly budget for {name}')

    # IMPORTANT: always return a response
    return render_template(
        'reports.html',
        daily_total=daily_total or 0,
        weekly_total=weekly_total or 0,
        monthly_total=monthly_total or 0,
        category_rows=category_rows,
        alerts=alerts
    )



# ---------- Main ----------

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
