from flask_login import login_required, current_user
from flask import Blueprint, flash, render_template, redirect, url_for, request
from datetime import datetime, timezone

from menu_generator.database.tables import recipe_model, \
                            menu_model, \
                            meal_model, \
                            menu_meals_model, \
                            journal_model


from menu_generator.services.time_utils import local_time_to_utc_range_now, utc_to_local_time
from menu_generator.services.emails import send_email
from menu_generator.services.permissions import accessible_journal


bp = Blueprint('journals', __name__)

@bp.route('/journal')
@login_required
def journal():
    # TODO desplay time and date as local for user
    meals_from_db = meal_model.select_all()
    user_id = current_user.id
    query_history = """
        SELECT 
            j.*, 
            COALESCE(m_direct.name, m_menu.name) as meal_type_display,
            COALESCE(r_direct.name, r_menu.name) as recipe_display_name,
            COALESCE(j.time_fact, mm.meal_time) as time_display
        FROM Journal j
        -- Joins for scheduled meals
        LEFT JOIN Menu_meals mm ON j.menu_meal_id = mm.id
        LEFT JOIN Recipes r_menu ON mm.recipe_id = r_menu.id
        LEFT JOIN Meals m_menu ON mm.meal_id = m_menu.id
        -- Joins for manual entries
        LEFT JOIN Meals m_direct ON j.meal_id = m_direct.id
        LEFT JOIN Recipes r_direct ON j.recipe_id = r_direct.id
        WHERE j.user_id = %s AND j.submitted_at IS NOT NULL AND mm.deleted_at IS NULL
        ORDER BY j.created_at DESC
        LIMIT 20
    """
    history = journal_model.run_fetch(query_history, (user_id,))
    
    # Ensure 'Other' is available for the dropdown
    if meals_from_db is not None:
        meals_from_db.append({'id': 0, 'name': 'Other'})
        
    all_recipes = recipe_model.select_columns_with_where(['id', 'name'])
    journal_entries = journal_model.run_fetch("""SELECT j.*,
                                                m.name as meal_type,
                                                r.name as recipe_name,
                                                mm.meal_time as time_display
                                                FROM Journal j
                                                LEFT JOIN Menu_meals mm ON j.menu_meal_id = mm.id
                                                LEFT JOIN Meals m ON (mm.meal_id = m.id OR j.meal_id = m.id)
                                                LEFT JOIN Recipes r ON (mm.recipe_id = r.id OR j.recipe_id = r.id)
                                                WHERE user_id = %s AND submitted_at IS NULL AND meal_as_planned = 1 AND mm.deleted_at IS NULL ORDER BY created_at""", (current_user.id,))

    if journal_entries:
        for entry in journal_entries:
            accessible_journal(entry['id'], user_id)
            entry['date'] = entry['created_at'].strftime("%B %d, %Y")
    return render_template('journal.html', journal_entries=journal_entries, meals=meals_from_db, all_recipes=all_recipes, history=history)


@bp.route('/update_journal/<int:journal_id>', methods=['POST'])
@login_required
def update_journal(journal_id):
    try:
        user_id = current_user.id
        accessible_journal(journal_id, user_id)
        # 1. Capture and cast form data
        # We cast to int to ensure database compatibility for the BOOLEAN/TINYINT field
        meal_as_planned = int(request.form.get('meal_as_planned', 1))
        
        # 2. Logic: If they ate as planned, we should wipe any previous 'meal_fact' 
        # to keep the data clean. If not, we take the new fact.
        meal_fact = request.form.get('meal_fact') if meal_as_planned == 0 else None
        
        mood = request.form.get('mood')
        thoughts = request.form.get('thoughts')

        # 3. Update the entry
        # We include current_user.id for security to ensure users can only update their own logs
        query = """
            UPDATE Journal 
            SET meal_as_planned = %s, 
                meal_fact = %s, 
                mood = %s, 
                thoughts = %s, 
                submitted_at = CURRENT_TIMESTAMP 
            WHERE id = %s AND user_id = %s
        """
        journal_model.run_write(query, (meal_as_planned, meal_fact, mood, thoughts, journal_id, user_id))

        flash('Reflection saved!', 'success')
    except Exception as e:
        print(f"Error updating journal {journal_id}: {e}")
        flash('An error occurred. Please try again.', 'error')
        
    return redirect(url_for('journal'))


@bp.route('/create-journal-entry', methods=['GET', 'POST'])
@login_required
def create_journal_entry():
    meals_from_db = meal_model.select_all()
    meals_from_db.append({'id': 0, 'name': 'Other'}) if meals_from_db else None
    # TODO check time consistency across tables(must be saved as utc)
    now_utc = datetime.now(timezone.utc)   # aware datetime, e.g. 2026-12-18 17:25:00+00:00

    menus_today = menu_model.run_fetch("SELECT id FROM Menus WHERE user_id = %s AND menu_date = %s", (current_user.id, now_utc.date()))
    
    if not menus_today:
        menus_today = [{'id': 0, 'name': 'None'}]

    if request.method == 'POST':
        meal_id = request.form.get('meal_type')
        meal_fact = request.form.get('meal_fact')
        recipe_id = request.form.get('recipe_id')
        time_fact = request.form.get('time_fact')
        mood = request.form.get('mood')
        thoughts = request.form.get('thoughts')
        try:
            if not meal_fact:
                menu_meal_id = menu_meals_model.run_fetch("SELECT id FROM Menu_meals WHERE menu_id = %s AND meal_id = %s", (menus_today[0]['id'], meal_id))[0]['id'] if menus_today and menus_today[0]['id'] != 0 else None
                if menu_meal_id:
                    journal_model.run_insert(
                        "INSERT INTO Journal (user_id, menu_meal_id, mood, thoughts, submitted_at) VALUES (%s, %s, %s, %s, %s)",
                        (current_user.id, menu_meal_id, mood, thoughts, datetime.now(timezone.utc))
                    )
                    flash('Journal entry created successfully!', 'success')
                else:
                     flash('Error while saving planed journal entry: no menu was found for today', 'error')
                
            elif meal_fact:
                menu_meal_id = menu_meals_model.run_fetch("SELECT id FROM Menu_meals WHERE menu_id = %s AND meal_id = %s", (menus_today[0]['id'], meal_id))[0]['id'] if menus_today and menus_today[0]['id'] != 0 else None 
                journal_model.run_insert(
                        "INSERT INTO Journal (user_id, menu_meal_id, meal_as_planned, meal_fact, recipe_id, time_fact, mood, thoughts, submitted_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (current_user.id, menu_meal_id, 0, meal_fact, recipe_id or None, time_fact, mood, thoughts, datetime.now(timezone.utc))
                    )
                flash('Journal entry created successfully!', 'success')
            else:
                flash('Please select how the meal went.', 'error')
        except Exception as e:
                    print(f"Error creating journal entry: {e}")
                    flash('An error occurred while creating the journal entry. Please try again.', 'error')
        
        return redirect(url_for('journals.journal'))
    

    return redirect(url_for('journals.journal'))