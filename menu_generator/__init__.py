from flask import Flask
from menu_generator.config import Config
from menu_generator.extensions import login_manager, mail, User
from menu_generator.database.tables import users_model


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    
    if not app.config['SECRET_KEY']:
        raise RuntimeError("app_key is missing from .env")

    login_manager.init_app(app)
    login_manager.login_view = 'auth.signin'
    mail.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        u = users_model.run_query("SELECT * FROM Users WHERE id = %s", (user_id,))
        if u:
            return User(u[0])
        return None

    from .blueprints.auth import bp as auth_bp
    from .blueprints.shopping_lists import bp as shopping_bp
    from .blueprints.user import bp as user
    from .blueprints.home import bp as home
    from .blueprints.ingredients import bp as ing
    from .blueprints.journals import bp as journals
    from .blueprints.menus import bp as menus
    from .blueprints.recipes import bp as recipes

    app.register_blueprint(auth_bp)
    app.register_blueprint(shopping_bp)
    app.register_blueprint(user)
    app.register_blueprint(home)
    app.register_blueprint(ing)
    app.register_blueprint(journals)
    app.register_blueprint(menus)
    app.register_blueprint(recipes)
    
    return app