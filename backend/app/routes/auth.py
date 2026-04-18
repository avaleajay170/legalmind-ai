"""F1 & F2: Authentication routes - Advocate verification and lawyer login"""
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from app.models import db, User
from app.utils.advocate_verifier import AdvocateVerifier

auth_bp = Blueprint('auth', __name__)
verifier = AdvocateVerifier()

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """F1: Advocate Verification - Three-tier registration"""
    if request.method == 'GET':
        return render_template('auth/register.html')
    
    if request.method == 'POST':
        data = request.get_json() or request.form
        enrollment_number = data.get('enrollment_number', '').upper()
        name = data.get('name', '')
        email = data.get('email', '')
        password = data.get('password', '')
        state = data.get('state', '')
        
        # Validate inputs
        if not all([enrollment_number, name, email, password, state]):
            return jsonify({'error': 'All fields required'}), 400
        
        # Check if user already exists
        if User.query.filter_by(email=email).first():
            return jsonify({'error': 'Email already registered'}), 400
        
        if User.query.filter_by(enrollment_number=enrollment_number).first():
            return jsonify({'error': 'Enrollment number already registered'}), 400
        
        # F1: Three-tier advocate verification
        is_valid, error_msg, verified_badge = verifier.verify(enrollment_number, name, state)
        
        if not is_valid:
            return jsonify({'error': f'Verification failed: {error_msg}'}), 400
        
        # Create user with verified badge
        user = User(
            enrollment_number=enrollment_number,
            name=name,
            email=email,
            password_hash=generate_password_hash(password),
            state=state,
            is_verified=verified_badge
        )
        
        db.session.add(user)
        db.session.commit()
        
        return jsonify({
            'message': 'Registration successful! You are verified.',
            'verified': True
        }), 201

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """F2: Lawyer-only login"""
    if current_user.is_authenticated:
        return redirect(url_for('cases.dashboard'))
    
    if request.method == 'GET':
        return render_template('auth/login.html')
    
    if request.method == 'POST':
        data = request.get_json() or request.form
        email = data.get('email', '')
        password = data.get('password', '')
        
        user = User.query.filter_by(email=email).first()
        
        if not user or not check_password_hash(user.password_hash, password):
            return jsonify({'error': 'Invalid email or password'}), 401
        
        login_user(user)
        session.permanent = True
        
        return jsonify({'message': 'Login successful', 'redirect': url_for('cases.dashboard')}), 200

@auth_bp.route('/logout', methods=['GET', 'POST'])
@login_required
def logout():
    """Logout"""
    logout_user()
    session.clear()
    return redirect(url_for('auth.login'))

@auth_bp.route('/profile', methods=['GET'])
@login_required
def profile():
    """Get current user profile"""
    return jsonify({
        'id': current_user.id,
        'name': current_user.name,
        'email': current_user.email,
        'enrollment_number': current_user.enrollment_number,
        'state': current_user.state,
        'is_verified': current_user.is_verified,
        'is_admin': current_user.is_admin
    }), 200
