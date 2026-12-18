from flask import Blueprint, render_template, flash, request, current_app
from flask_login import login_required, current_user
from menu_generator.database.tables import feedback_model, country_model, languages_model, users_model
from menu_generator.services.emails import send_email


bp = Blueprint('user', __name__)

@bp.route('/user-feedback', methods=['GET', 'POST'])
@login_required
def user_feedback():
    page_ref = None
    if request.method == 'POST':
        page_ref = request.form.get('page_ref')
        category = request.form.get('category')
        rating = request.form.get('rating')
        message = request.form.get('message')

        try:
            feedback_model.run_insert(
                "INSERT INTO Feedback (user_id, page_ref, category, rating, message) VALUES (%s, %s, %s, %s, %s)",
                (current_user.id, page_ref, category, rating, message)
            )
            flash('Feedback submitted successfully!', 'success')
        except Exception as e:
            print(f"Error submitting feedback: {e}")
            flash('An error occurred while submitting feedback. Please try again.', 'error')

        #send email notification to admin
        try:
            recipient= current_app.config['ADMIN_EMAIL']
            body = f"User ID: {current_user.id}\nPage Reference: {page_ref}\nCategory: {category}\nRating: {rating}\nMessage: {message}"
            send_email(recipient, "USER FEEDBACK", body)
        except Exception as e:
            print(f"Error sending feedback email: {e}")
            flash('An error occurred while sending feedback notification. Please try again.', 'error')

    return render_template('user_feedback.html')

@bp.route('/preferences')
@login_required
def preferences():
    return render_template('preferences.html')


@bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():

    if request.method == 'POST':
        new_username = request.form.get('new_name')
        print(f"DEBUG: Received new username: {new_username} for user_id {current_user.id}")
        if new_username and new_username != current_user.username:
            try:
                users_model.update(current_user.id, {'user_name': new_username})
            except Exception as e:
                print(f"Error updating username for user_id {current_user.id}: {e}")
                flash('An error occurred while updating your username. Please try again.', 'error')
        country_id = request.form.get('country_id')
        language_id = request.form.get('language_id')
        birthday = request.form.get('birthday')
        gender = request.form.get('gender')
        try:
            users_model.update(current_user.id, {
                'country_id': country_id,
                'language_id': language_id,
                'birth_date': birthday,
                'gender': gender
            })
            flash('Profile updated successfully!', 'success')
        except Exception as e:
            print(f"Error updating profile for user_id {current_user.id}: {e}")
            flash('An error occurred while updating your profile. Please try again.', 'error')
    columns_to_fetch = ['id', 'name']
    countries = country_model.select_columns_with_where(columns_to_fetch)
    languages = languages_model.select_columns_with_where(columns_to_fetch)
    user_data = users_model.select_by_id(current_user.id)
    return render_template('profile.html', 
                           countries=countries,
                           languages=languages, 
                           user_data=user_data)

@bp.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@bp.errorhandler(500)
def internal_server_error(e):
    return render_template('500.html'), 500

@bp.errorhandler(410)
def gone(e):
    return render_template('410.html'), 410