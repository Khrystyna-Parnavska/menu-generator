from flask import current_app
from flask_mail import Message
from menu_generator.extensions import mail


def send_email(to: str, subject: str, body: str, html: str | None = None) -> bool:
    """Send an email to one recipient.

    Args:
        to: recipient email address.
        subject: email subject line.
        body: plain-text version (also the fallback for clients without HTML).
        html: optional HTML version of the message.

    Returns:
        True if the email was sent, False if sending failed.
    """
    try:
        msg = Message(subject, sender=current_app.config['MAIL_USERNAME'], recipients=[to])
        msg.body = body
        mail.send(msg)
        return True
    except Exception as e:
        return False


def send_verification_code(email:str, verification_code:str):
        subject = 'Your Verification Code'
        body = f"Welcome to Menu Generator! Your verification code is: {verification_code}"
        send_email(email, subject, body)


def send_reset_password_link(email, reset_link:str):
    subject = 'Password Reset Request'
    body = f"To reset your password, click the following link: {reset_link}"
    send_email(email, subject, body)


def send_welcome_email(user_email, user_name):
    try:
        subject="Welcome to Menu Generator! 🍳"
        body=f"Welcome, {user_name}! We're excited to have you. Your account is now active."
        html = f"""
            <div style="font-family: sans-serif; max-width: 600px; margin: 0 auto; border: 1px solid #ddd; border-radius: 10px; padding: 20px;">
                <h2 style="color: #ff66b2; text-align: center;">Welcome to Menu Generator!</h2>
                <p>Hi {user_name},</p>
                <p>Thanks for joining us! You can now start creating recipes, organizing your shopping lists, and planning your meals like a pro.</p>
                <div style="text-align: center; margin: 30px 0;">
                    <a href="#" style="background-color: #ff66b2; color: white; padding: 12px 25px; text-decoration: none; border-radius: 25px; font-weight: bold;">Get Started</a>
                </div>
                <p style="font-size: 0.8em; color: #777;">If you didn't sign up for this account, you can safely ignore this email.</p>
            </div>
        """
        send_email(user_email, 
                   subject, 
                   body, 
                   html)
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        return False