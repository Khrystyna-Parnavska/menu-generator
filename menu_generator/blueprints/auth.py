import random

from flask_login import login_user, login_required, logout_user, current_user

from flask import Blueprint, flash, render_template, redirect, url_for, request, session
from datetime import  timedelta
from werkzeug.security import generate_password_hash, check_password_hash

from menu_generator.database.tables import users_model
from menu_generator.services.safe_auth import generate_reset_token, verify_reset_token, is_password_strong
from menu_generator.services.emails import send_email, send_reset_password_link, send_verification_code, send_welcome_email
from menu_generator.extensions import User


bp = Blueprint('auth', __name__)   # no url_prefix, so URLs stay the same


@bp.route('/signin', methods=['GET', 'POST'])
def signin():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password') or 'a'
        user_timezone = request.form.get('user_timezone', 'UTC')

        where = "WHERE email = %s"
        params =  (email,)
        user_data = users_model.select_columns_with_where(where_clause=where, where_values=params)
        user_data = user_data[0] if isinstance(user_data, list) and user_data else None

        if user_data and check_password_hash(user_data.get('password_hash', ''), password):
            user = User(user_data)
            users_model.update(user.id, {'timezone': user_timezone})

            # CHECK VERIFICATION STATUS
            if not user_data['is_verified']:
                session['unverified_email'] = email
                flash('Please verify your email before logging in.', 'info')
                return redirect(url_for('auth.verify_email'))

            login_user(user, remember=True, duration=timedelta(days=30))
            return redirect(url_for('menus.menu'))

        flash('Invalid email or password.', 'error')
    return render_template('signin.html')


@bp.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password')

        # 1. Basic Validation
        if not all([username, email, password]):
            flash('All fields are required.', 'error')
            return redirect(url_for('auth.signup'))

        # 2. Password Strength Check
        if not is_password_strong(password):
            flash('Password must be 8+ chars with uppercase, lowercase, number, and special char.', 'error')
            return redirect(url_for('auth.signup'))

        if password != confirm_password:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('auth.signup'))

        try:
            # 3. Check if user already exists
            existing_user = users_model.run_fetch("SELECT id FROM Users WHERE email = %s OR user_name = %s", (email, username))
            if existing_user:
                flash('Email or Username already registered.', 'error')
                return redirect(url_for('auth.signup'))

            # 4. Get Role ID safely
            roles = users_model.run_fetch("SELECT id FROM User_roles WHERE name = 'user'")
            role_id = roles[0]['id'] if roles else 1 # Fallback to ID 1 if roles table is empty

            # 5. Prepare Security Data
            hashed_pw = generate_password_hash(password, method='pbkdf2:sha256')
            verification_code = str(random.randint(100000, 999999))

            # 6. SINGLE DATABASE INSERT
            data = {
                'user_name': username,
                'email':email,
                'role_id':role_id,
                'password_hash': hashed_pw,
                'email_verification_code': verification_code,
                'is_verified': False
            }
            users_model.insert(data)

            # 7. Attempt to Send Email
            try:
                send_verification_code(email, verification_code)
                session['unverified_email'] = email
                print(f"Verification code {verification_code} sent to {email}")
                flash("A verification code has been sent to your email.", "info")
                return redirect(url_for('verify_email'))

            except Exception as e:
                # If email fails, you might want to delete the user or allow them to "resend" later
                print(f"Mail Error: {e}")
                flash("Account created, but we couldn't send the code. Please try signing in to resend.", "warning")
                return redirect(url_for('auth.signin'))

        except Exception as e:
            print(f"Signup Database Error: {e}")
            flash('An internal error occurred. Please try again.', 'error')
            return redirect(url_for('auth.signup'))

    return render_template('signup.html') if not current_user.is_authenticated else render_template('profile.html', user=current_user)


@bp.route('/verify_email', methods=['GET', 'POST'])
def verify_email():
    email = session.get('unverified_email')
    if not email:
        return redirect(url_for('auth.signup'))

    if request.method == 'POST':
        user_code = request.form.get('code')

        # Fetch the real code from DB
        cols = ['user_name', 'email_verification_code']
        params = {'email': email}
        user = users_model.select_columns_with_where(cols, params)

        if user and user[0]['email_verification_code'] == user_code:
            send_welcome_email(email, user[0]['user_name'])
            # SUCCESS: Mark as verified
            users_model.run_write("UPDATE Users SET is_verified = %s WHERE email = %s", (True, email))
            session.pop('unverified_email', None)
            flash('Email verified! You can now log in.', 'success')
            return redirect(url_for('auth.signin'))
        else:
            flash('Invalid code. Please check your email.', 'error')

    return render_template('verify_email.html', email=email)

@bp.route('/resend_code')
def resend_code():
    email = session.get('unverified_email')
    if not email:
        flash('Session expired. Please sign in to resend code.', 'error')
        return redirect(url_for('auth.signin'))

    new_code = str(random.randint(100000, 999999))
    users_model.run_write("UPDATE Users SET email_verification_code = %s WHERE email = %s", (new_code, email))

    # Send the email again
    send_email(email, 
               'Your New Verification Code', 
               f"Your new code is: {new_code}")

    flash('A new code has been sent.', 'info')
    return redirect(url_for('auth.verify_email'))

@bp.route('/reset_password_request', methods=['GET', 'POST'])
def reset_password_request():
    if request.method == 'POST':
        email = request.form.get('user_email')
        user = users_model.run_fetch("SELECT id FROM Users WHERE email = %s", (email,))
        if user:
            flash('If that email is registered, you will receive reset instructions.', 'info')

            # If user exists, generate token and send email
            token = generate_reset_token(email)
            reset_link = url_for('auth.reset_password', token=token, _external=True)
            send_reset_password_link(email, reset_link)
        else:
            flash('This email is not registered', 'error')
    return render_template('forgot_password.html')

@bp.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if request.method == 'POST':
        new_password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password')

        if new_password == confirm_password:
            # Update user password in DB here
            new_password_hash = generate_password_hash(new_password, method='pbkdf2:sha256')
            email = verify_reset_token(token)
            if email:
                users_model.run_write("UPDATE Users SET password_hash = %s WHERE email = %s", (new_password_hash, email))
                flash('Your password has been reset!', 'success')
                return redirect(url_for('auth.signin'))
            else:
                flash('Error resetting password. Please request a new link for password reset.', 'error')
        else:
            flash('Passwords do not match.', 'error')
    return render_template('reset_password.html', token=token)


@bp.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    return render_template('forgot_password.html')


@bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash("You have been successfully logged out. See you next time!", "info")
    return redirect(url_for('auth.signin'))
