import re

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from flask import current_app, flash


def generate_reset_token(email):
    # Use your current_app's secret key to sign the token
    serializer = URLSafeTimedSerializer(current_app.config['SECRET_KEY'])
    # This creates a string that contains the email
    return serializer.dumps(email, salt='password-reset-salt')


def verify_reset_token(token, expiration=3600):
    # 1. Initialize the serializer with your current_app's SECRET_KEY
    serializer = URLSafeTimedSerializer(current_app.config['SECRET_KEY'])

    try:
        # 2. Attempt to "unlock" the token
        # max_age is the time in seconds (3600 = 1 hour)
        email = serializer.loads(
            token,
            salt='password-reset-salt',
            max_age=expiration
        )
    except SignatureExpired:
        # Token is valid but too old
        flash('Error resetting password. Please request a new link for password reset.', 'error')
        return None
    except BadSignature:
        # Token has been tampered with or is just gibberish
        flash('Error resetting password. Please request a new link for password reset.', 'error')
        return None

    # 3. If everything is perfect, it returns the email string
    return email


def is_password_strong(password):
    """Enforce: 8+ chars, 1 upper, 1 lower, 1 digit, 1 special."""
    if len(password) < 8: return False
    if not re.search(r"[a-z]", password): return False
    if not re.search(r"[A-Z]", password): return False
    if not re.search(r"\d", password): return False
    if not re.search(r"[@$!%*?&]", password): return False
    return True