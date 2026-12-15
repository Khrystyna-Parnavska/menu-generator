from flask_login import LoginManager, UserMixin
from flask_mail import Mail


UPLOAD_FOLDER = 'static/uploads'

class User(UserMixin):
    def __init__(self, user_details):
        self.id = user_details['id']
        self.username = user_details['user_name']
        self.email = user_details['email']
        self.role_id = user_details['role_id']


login_manager = LoginManager()
mail = Mail()
