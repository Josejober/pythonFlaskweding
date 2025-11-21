import os
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, IntegerField, TextAreaField, DateField, DecimalField
from wtforms.validators import DataRequired, Email, EqualTo, NumberRange, Length
from flask_wtf.file import FileField, FileAllowed
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///wedding.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 4 * 1024 * 1024
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'gif'}

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    bookings = db.relationship('Booking', backref='user', lazy=True)


class Venue(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(200))
    capacity = db.Column(db.Integer)
    price = db.Column(db.Numeric(10, 2))
    description = db.Column(db.Text)
    image = db.Column(db.String(200)) 
    bookings = db.relationship('Booking', backref='venue', lazy=True)


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    venue_id = db.Column(db.Integer, db.ForeignKey('venue.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    guests = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default='Pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(3, 80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(6, 128)])
    confirm = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')


class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')


class VenueForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    location = StringField('Location')
    capacity = IntegerField('Capacity', validators=[NumberRange(min=1)])
    price = DecimalField('Price')
    description = TextAreaField('Description')
    image = FileField('Venue Image', validators=[FileAllowed(['jpg', 'jpeg', 'png', 'gif'])])
    submit = SubmitField('Save')


class BookingForm(FlaskForm):
    date = DateField('Wedding Date', validators=[DataRequired()])
    guests = IntegerField('Guests', validators=[DataRequired(), NumberRange(min=1)])
    submit = SubmitField('Book Now')


@app.route('/')
def index():
    venues = Venue.query.all()
    return render_template('index.html', venues=venues)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered.', 'danger')
        else:
            user = User(
                username=form.username.data,
                email=form.email.data,
                password_hash=generate_password_hash(form.password.data)
            )
            db.session.add(user)
            db.session.commit()
            flash('Account created! You may now log in.', 'success')
            return redirect(url_for('login'))

    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user)
            return redirect(url_for('index'))
        flash('Invalid email or password.', 'danger')

    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/venues')
def venues():
    return render_template('venues.html', venues=Venue.query.all())


@app.route('/venue/<int:venue_id>')
def venue_detail(venue_id):
    return render_template('venue_detail.html', venue=Venue.query.get_or_404(venue_id))



@app.route('/book/<int:venue_id>', methods=['GET', 'POST'])
@login_required
def book(venue_id):
    venue = Venue.query.get_or_404(venue_id)
    form = BookingForm()
    if form.validate_on_submit():
        booking = Booking(
            user_id=current_user.id,
            venue_id=venue.id,
            date=form.date.data,
            guests=form.guests.data
        )
        db.session.add(booking)
        db.session.commit()
        flash('Booking request submitted!', 'success')
        return redirect(url_for('my_bookings'))
    return render_template('book.html', form=form, venue=venue)


@app.route('/my_bookings')
@login_required
def my_bookings():
    bookings = Booking.query.filter_by(user_id=current_user.id, status='Approved')\
        .order_by(Booking.id.desc()).all()
    return render_template('my_bookings.html', bookings=bookings)

def admin_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return fn(*args, **kwargs)
    return wrapper


@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')


@app.route('/admin/venues', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_venues():
    form = VenueForm()
    if form.validate_on_submit():
        filename = None
        if form.image.data and allowed_file(form.image.data.filename):
            filename = form.image.data.filename
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
            form.image.data.save(filepath)

        venue = Venue(
            name=form.name.data,
            location=form.location.data,
            capacity=form.capacity.data,
            price=form.price.data,
            description=form.description.data,
            image=filename
        )
        db.session.add(venue)
        db.session.commit()
        flash('Venue added!', 'success')
        return redirect(url_for('admin_venues'))

    venues = Venue.query.all()
    return render_template('admin_venues.html', form=form, venues=venues)


@app.route('/admin/bookings')
@login_required
@admin_required
def admin_bookings():
    bookings = Booking.query.order_by(Booking.id.desc()).all()
    return render_template('admin_bookings.html', bookings=bookings)


@app.route('/admin/booking/<int:booking_id>/set/<string:status>', methods=['POST'])
@login_required
@admin_required
def set_booking_status(booking_id, status):
    booking = Booking.query.get_or_404(booking_id)
    if status not in ['Approved', 'Rejected', 'Pending']:
        flash('Invalid status!', 'danger')
    else:
        booking.status = status
        db.session.commit()
        flash('Status updated!', 'success')
    return redirect(url_for('admin_bookings'))

if __name__ == "__main__":
    if not os.path.exists('wedding.db'):
        with app.app_context():
            db.create_all()
            if not User.query.filter_by(email='admin@admin.com').first():
                admin = User(
                    username='admin',
                    email='admin@admin.com',
                    password_hash=generate_password_hash('admin123'),
                    is_admin=True
                )
                db.session.add(admin)
                db.session.commit()
                print("Admin account created: admin@admin.com / admin123")

    app.run(debug=True)
