from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import db, User, Trek, Booking, StaffProfile

app = Flask(__name__)
app.config['SECRET_KEY'] = 'super-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///trekking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Programmatically create DB and default Admin
def init_db():
    with app.app_context():
        db.create_all()
        admin = User.query.filter_by(role='Admin').first()
        if not admin:
            default_admin = User(
                username='admin',
                email='admin@trek.com',
                password='adminpassword',  # Plaintext/hashed per implementation
                role='Admin',
                status='Approved'
            )
            db.session.add(default_admin)
            db.session.commit()
            

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username, password=password).first()

        if not user :
            flash('Invalid credentials.', 'danger')
            return redirect(url_for('login'))

        if user.role == 'Trek Staff' and user.status != 'Approved':
            flash('Staff approval required by Admin before logging in.', 'warning')
            return redirect(url_for('login'))
            

        session['user_id'] = user.id
        session['role'] = user.role
        session['username'] = user.username

        # Role-based dashboard redirect
        if user.role == 'Admin':
            return redirect(url_for('admin_dashboard'))
        elif user.role == 'Trek Staff':
            return redirect(url_for('staff_dashboard'))
        else:
            return redirect(url_for('user_dashboard'))

    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')  # Trekker or Trek Staff

        if role not in ['Trekker', 'Trek Staff']:
            flash('Invalid registration role.', 'danger')
            return redirect(url_for('register'))

        status = 'Approved' if role == 'Trekker' else 'Pending'
        new_user = User(username=username, email=email, password=password, role=role, status=status)
        db.session.add(new_user)
        db.session.commit()

        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'Admin':
        return redirect(url_for('login'))

    # Statistics
    total_treks = Trek.query.count()
    total_users = User.query.filter_by(role='Trekker').count()
    total_approved_staff = User.query.filter_by(role='Trek Staff', status='Approved').count()
    total_bookings = Booking.query.count()

    # Active & Completed Treks
    active_treks = Trek.query.filter(Trek.status.in_(['Open', 'Closed'])).all()
    completed_treks = Trek.query.filter_by(status='Completed').all()

    # Pending Staff Approvals
    pending_staff = User.query.filter_by(role='Trek Staff', status='Pending').all()

    # Fetch Approved Staff along with their assigned task/trek count
    approved_staff_members = User.query.filter_by(role='Trek Staff', status='Approved').all()
    staff_task_list = []
    staff_id = 1
    for staff in approved_staff_members:
        assigned_count = Trek.query.filter_by(assigned_staff_id=staff.id).count()
        staff_task_list.append({
            'id': f"S00{staff_id}",
            'username': staff.username,
            'email': staff.email,
            'assigned_tasks': assigned_count
        })
        staff_id += 1

    return render_template('admin_dashboard.html', 
                           total_treks=total_treks, 
                           total_users=total_users, 
                           total_staff=total_approved_staff, 
                           total_bookings=total_bookings,
                           active_treks=active_treks,
                           completed_treks=completed_treks,
                           pending_staff=pending_staff,
                           staff_task_list=staff_task_list)

@app.route('/admin/approve_staff/<int:staff_id>')
def approve_staff(staff_id):
    if session.get('role') == 'Admin':
        user = User.query.get_or_404(staff_id)
        if user and user.role == 'Trek Staff':
            user.status = 'Approved'
            db.session.commit()
            flash(f'Staff "{user.username}" approved successfully!', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/reject_staff/<int:staff_id>')
def reject_staff(staff_id):
    if session.get('role') == 'Admin':
        user = User.query.get_or_404(staff_id)
        if user and user.role == 'Trek Staff':
            user.status = 'Rejected'
            db.session.commit()
            flash(f'Staff application for "{user.username}" was rejected.', 'warning')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/complete_trek/<int:trek_id>', methods=['POST'])
def complete_trek(trek_id):
    if session.get('role') == 'Admin':
        trek = Trek.query.get_or_404(trek_id)
        trek.status = 'Completed'
        
        # Optionally update associated bookings to Completed
        Booking.query.filter_by(trek_id=trek.id, status='Booked').update({'status': 'Completed'})
        
        db.session.commit()
        flash(f'Trek "{trek.name}" has been marked as Completed!', 'info')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete_trek/<int:trek_id>', methods=['POST'])
def delete_trek(trek_id):
    if session.get('role') != 'Admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    trek = Trek.query.get_or_404(trek_id)

    # First delete associated bookings to maintain database integrity
    Booking.query.filter_by(trek_id=trek.id).delete()

    db.session.delete(trek)
    db.session.commit()

    flash(f'Trek "{trek.name}" deleted successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/staff/dashboard')
def staff_dashboard():
    if session.get('role') != 'Trek Staff': 
        return redirect(url_for('login'))

    staff_id = session.get('user_id')
    
    assigned_treks = Trek.query.filter_by(assigned_staff_id=staff_id).all()

    assigned_trek_ids = [trek.id for trek in assigned_treks]
    bookings = Booking.query.filter(Booking.trek_id.in_(assigned_trek_ids)).all() if assigned_trek_ids else []

    return render_template('staff_dashboard.html', treks=assigned_treks, bookings=bookings)

@app.route('/staff/update_trek/<int:trek_id>', methods=['POST'])
def update_trek_status(trek_id):
    if session.get('role') == 'Trek Staff':
        trek = Trek.query.get_or_404(trek_id)
        if trek.assigned_staff_id == session.get('user_id'):
            trek.available_slots = int(request.form.get('slots'))
            trek.status = request.form.get('status')
            db.session.commit()
    return redirect(url_for('staff_dashboard'))

@app.route('/user/dashboard')
def user_dashboard():
    if session.get('role') != 'Trekker':
        return redirect(url_for('login'))

    available_treks = Trek.query.filter_by(status='Open').all()
    user_bookings = Booking.query.filter_by(user_id=session.get('user_id')).all()

    return render_template('user_dashboard.html', treks=available_treks, bookings=user_bookings)

@app.route('/user/book/<int:trek_id>', methods=['POST'])
def book_trek(trek_id):
    if session.get('role') != 'Trekker':
        return redirect(url_for('login'))

    user_id = session.get('user_id')
    trek = Trek.query.get_or_404(trek_id)

    # Validations: Prevent duplicate booking, full slots, or closed trek
    existing_booking = Booking.query.filter_by(user_id=user_id, trek_id=trek_id, status='Booked').first()
    if existing_booking:
        flash('You have already booked this trek.', 'warning')
        return redirect(url_for('user_dashboard'))

    if trek.available_slots <= 0 or trek.status != 'Open':
        flash('Trek unavailable or fully booked.', 'danger')
        return redirect(url_for('user_dashboard'))

    # Process Booking
    new_booking = Booking(user_id=user_id, trek_id=trek_id, status='Booked')
    trek.available_slots -= 1
    db.session.add(new_booking)
    db.session.commit()

    flash('Trek booked successfully!', 'success')
    return redirect(url_for('user_dashboard'))

@app.route('/user/history')
def view_user_history():
    if session.get('role') != 'Trekker':
        flash('Please log in as a Trekker to view your history.', 'warning')
        return redirect(url_for('login'))

    user_id = session.get('user_id')

    # Query bookings with explicit join to load trek details properly
    user_bookings = Booking.query.filter_by(user_id=user_id).order_by(Booking.booking_date.desc()).all()

    return render_template('history.html', bookings=user_bookings)

@app.route('/admin/add_trek', methods=['GET', 'POST'])
def add_trek():
    # Role-based restriction: Only Admin can add treks
    if session.get('role') != 'Admin':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form.get('name')
        location = request.form.get('location')
        difficulty = request.form.get('difficulty')
        duration = int(request.form.get('duration'))
        available_slots = int(request.form.get('available_slots'))
        assigned_staff_id = request.form.get('assigned_staff_id')

        # Convert empty staff string to None if no staff is assigned yet
        assigned_staff_id = int(assigned_staff_id) if assigned_staff_id else None

        new_trek = Trek(
            name=name,
            location=location,
            difficulty=difficulty,
            duration=duration,
            available_slots=available_slots,
            assigned_staff_id=assigned_staff_id,
            status='Open'
        )

        db.session.add(new_trek)
        db.session.commit()

        flash('New trek added successfully!', 'success')
        return redirect(url_for('admin_dashboard'))

    # GET request: fetch approved staff to populate assignment dropdown
    approved_staff = User.query.filter_by(role='Trek Staff', status='Approved').all()
    return render_template('add_trek.html', staff_list=approved_staff)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
