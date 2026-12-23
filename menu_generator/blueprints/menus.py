from flask import Blueprint, flash, render_template, redirect, url_for, request, session, jsonify
from flask_login import current_user, login_required
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import quote

from menu_generator.database.tables import meal_model, menu_model, menu_meals_model, recipe_model, shopping_list_model, shopping_list_items_model, users_model
from menu_generator.services.menu_utils import fetch_menu_by_date, generate_menu, generate_meal, validate_menu_id, fetch_meals_for_existing_menu
from menu_generator.services.permissions import get_owned_menu
from menu_generator.services.time_utils import hh_mm_ss_to_hh_mm, get_users_time_request



bp = Blueprint('menus', __name__)
meals_from_db = meal_model.select_all()


@bp.route('/menu')
@login_required
def menu():
    # 1. Get all meal types for the "Include Meals" checkboxes
    all_meals = meal_model.select_all()

    # 2. Fetch all menus for this user that have not been submitted yet
    # We order by date so the oldest draft appears first
    query_drafts = """
        SELECT id, menu_date
        FROM Menus
        WHERE user_id = %s AND submitted_at IS NULL
        AND deleted_at IS NULL
        ORDER BY menu_date ASC
    """
    db_drafts = menu_model.run_fetch(query_drafts, (current_user.id,))

    menu_drafts_formatted = []
    if isinstance(db_drafts, list):
        for draft in db_drafts:
            m_id = draft['id']
            m_date = draft['menu_date']

            # 3. Fetch the meals for this draft ID
            meals = fetch_meals_for_existing_menu(m_id, menu_meals_model)
            if isinstance(meals, list):
                # 4. Format time (HH:MM)
                for meal in meals:
                    meal['meal_time']=hh_mm_ss_to_hh_mm(meal['meal_time'])


            # 5. Structure it into the {menu_id: {date: [meals]}}
            menu_drafts_formatted.append({m_id: {m_date: meals}})

    return render_template('menu.html',
                           all_meals=all_meals,
                           menus=menu_drafts_formatted)

@bp.route('/init-plan', methods=['POST'])
@login_required
def init_plan():
    # 1. Get the list of names from the checkboxes
    selected_names = request.form.getlist('meals')
    user_time_zone = request.form.get('user_timezone', 'UTC')
    start_date = request.form.get('start_date')
    duration_days = request.form.get('duration_days') or '0'

    if not selected_names:
        error_message="Please select at least one meal!"
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)

    current_date = datetime.now(ZoneInfo(user_time_zone)).date()
    last_valid_date = current_date + timedelta(days=7)
    n_menus_in_range = menu_model.run_fetch("""SELECT COUNT(*) as count FROM Menus
                                                WHERE user_id = %s AND menu_date > %s AND deleted_at IS NULL
                                            """, (current_user.id, current_date))
    n_menus_in_range = n_menus_in_range[0]['count'] if isinstance(n_menus_in_range, list) and n_menus_in_range else 0
    if not start_date:
        error_message="Please select a start date!"
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)
    elif datetime.strptime(start_date, '%Y-%m-%d').date() < current_date:
        error_message="Start date cannot be in the past!"
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)
    elif current_date == datetime.strptime(start_date, '%Y-%m-%d').date() and int(duration_days) != 1:
        error_message="Start date cannot be today, please use the 'Regenerate' button for today's meals or generate a menu only for today!"
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)
    elif datetime.strptime(start_date, '%Y-%m-%d').date() > last_valid_date:
        error_message="Start date cannot be more than 7 days in the future!"
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)
    elif n_menus_in_range >= 7:
        error_message="You already have 7 menus scheduled in the future. Please edit or delete existing menus before adding new ones."
        return render_template('menu.html', error=error_message, all_meals=meals_from_db)

    menu_drafts = []

    for day in range(int(duration_days or 1)):
        current_date = datetime.strptime(start_date, '%Y-%m-%d').date() + timedelta(days=day)
        draft_existing = menu_model.run_fetch("""SELECT id FROM Menus WHERE user_id = %s AND menu_date = %s AND deleted_at IS NULL
                                                """, (current_user.id, current_date))
        if draft_existing:
            error_message = f"A menu for {current_date} already exists. Please choose a different date range or edit the existing menu."
            flash(error_message, 'error')
            continue

        menu_current_date = fetch_menu_by_date(current_user.id, current_date, menu_model)
        if menu_current_date:
            menu_id = menu_current_date['id']
            menu_if_submitted = menu_current_date['submitted_at'] is not None
            menu_meals = fetch_meals_for_existing_menu(menu_id, menu_meals_model)
            flash(f"Menu for {current_date} already exists and has been loaded.", "info")

            if menu_id and menu_if_submitted:
                error_message = f"A menu for {current_date} already exists and has been submitted. You cannot create a new one."
                flash(error_message, 'error')
                continue
                # return render_template('menu.html', error=error_message, all_meals=meals_from_db)

        else:
            # 2. Create a new menu and get its ID
            menu_id = menu_model.insert({'user_id': current_user.id, 'menu_date': current_date})

            menu_meals = generate_menu(menu_id, selected_names, meal_model, recipe_model)
            for meal in menu_meals:
                try:
                    meal['regenerated_times'] = 0
                    meal['if_picked_manually'] = 0
                    menu_meals_model.insert({
                        'menu_id': meal['menu_id'],
                        'meal_id': meal['meal_id'],
                        'recipe_id': meal['recipe_id'],
                        'meal_time': meal['meal_time'],
                        'regenerated_times': meal['regenerated_times'],
                        'if_picked_manually': meal['if_picked_manually']
                    })
                except Exception as e:
                    print(f"Error inserting meal into database: {e}")
                    error_message = f"An error occurred while saving your {meal['meal_type']} for {current_date}. Please try again."
                    return render_template('menu.html', error=error_message, all_meals=meals_from_db)
        menu_drafts.append({menu_id: {current_date: menu_meals}})
        success_message = "Your meal plan has been initialized! You can view and edit each day's meals by clicking the 'Regenerate' button for that day."

    return render_template('menu.html',
                           menus=menu_drafts,
                           all_meals=meals_from_db,
                           success_message=success_message)

@bp.route('/regenerate_meal/<int:meal_id>', methods=['POST'])
@login_required
def regenerate_meal(meal_id):
    menu_id = request.form.get('menu_id')
    validate_menu_id(menu_id, current_user.id)

    # 1. Fetch current meal to get its existing time
    query = "SELECT meal_time, meal_id FROM Menu_meals WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL"
    current_meal_data = menu_meals_model.run_fetch(query, (menu_id, meal_id))

    if not current_meal_data:
        flash("Meal not found in drafts.", "error")
        return redirect(url_for('menus.menu'))

    existing_time = current_meal_data[0]['meal_time']

    # 2. Generate the new recipe
    new_recipe = generate_meal(meal_id, meal_model, recipe_model)

    if new_recipe and len(new_recipe) > 0:
        try:
            update_query = """
                UPDATE Menu_meals
                SET recipe_id = %s,
                    meal_time = %s,
                    regenerated_times = regenerated_times + 1,
                    if_picked_manually = 0
                WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL
            """
            menu_meals_model.run_write(update_query, (
                new_recipe[0]['id'],
                existing_time,
                menu_id,
                meal_id
            ))
            flash(f"Regenerated to {new_recipe[0]['name']}", "success")
        except Exception as e:
            print(f"Database Error: {e}")
            flash("Failed to update database.", "error")
    else:
        flash("No alternative recipes found.", "warning")

    return redirect(url_for('menus.menu'))

@bp.route('/regenerate_full_menu/<int:menu_id>', methods=['POST'])
@login_required
def regenerate_full_menu(menu_id):
    get_owned_menu(menu_id, current_user.id)
    # 1. Fetch all meal slots currently in this draft
    query = "SELECT meal_id FROM Menu_meals WHERE menu_id = %s AND deleted_at IS NULL"
    current_meals = menu_meals_model.run_fetch(query, (menu_id,))

    if not current_meals:
        flash("Menu not found.", "error")
        return redirect(url_for('menus.menu'))

    # 2. Loop through every meal and update it with a new random recipe
    for meal in current_meals:
        db_meal_id = meal['meal_id']
        new_recipe = generate_meal(db_meal_id, meal_model, recipe_model)

        if new_recipe:
            update_query = """
                UPDATE Menu_meals
                SET recipe_id = %s,
                    regenerated_times = regenerated_times + 1,
                    if_picked_manually = 0
                WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL
            """
            menu_meals_model.run_write(update_query, (new_recipe[0]['id'], menu_id, db_meal_id))

    flash(f"Entire menu for draft #{menu_id} has been regenerated!", "success")
    return redirect(url_for('menus.menu'))

@bp.route('/submit-final-menu', methods=['POST'])
@login_required
def submit_final_menu():
    # 1. Pull data from the form
    menu_id = request.form.get('menu_id')
    meal_count = int(request.form.get('meal_count', 0))
    validate_menu_id(menu_id, current_user.id)
    # 2. Check if already submitted
    menu_data = menu_model.run_fetch("SELECT submitted_at FROM Menus WHERE id = %s AND deleted_at IS NULL", (menu_id,))
    if not menu_data:
        return redirect(url_for('menus.menu'))

    submitted_at = menu_data[0]['submitted_at']

    if not submitted_at:
        # 3. Update each meal's final details (like time)
        for i in range(meal_count):
            m_id = request.form.get(f'meal_{i}_id')
            m_time = request.form.get(f'meal_time_{i}')

            # Use UPDATE because the row was already created in init_plan
            update_query = """
                UPDATE Menu_meals
                SET meal_time = %s
                WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL
            """
            menu_meals_model.run_write(update_query, (m_time, menu_id, m_id))

        # 4. Finalize the menu timestamp
        menu_model.run_write(
            "UPDATE Menus SET submitted_at = %s WHERE id = %s",
            (datetime.now(timezone.utc), menu_id)
        )

        session.pop('menu_draft', None)
        flash("Menu finalized and saved!", "success")

    # Fetch fresh data for the redirect/render
    all_meals = meal_model.select_all()
    return redirect(url_for('menus.menu', all_meals=all_meals))

@bp.route('/delete-menu/<int:menu_id>', methods=['GET', 'POST'])
@login_required
def delete_menu(menu_id):
    get_owned_menu(menu_id, current_user.id)
    data = {'deleted_at': datetime.utcnow()}
    user_id = current_user.id
    where_p = {'menu_id': menu_id}
    menu_meals_model.update_with_where(data, where_params=where_p)

    where_clause_sli = """shop_list_id IN (SELECT id FROM Shopping_list WHERE menu_id 
                                                                            IN (SELECT id FROM Menus WHERE user_id = %s
                                                                                                        AND submitted_at IS NULL))"""
    shopping_list_items_model.update_with_where(data, where_clause=where_clause_sli, where_values=(user_id,))

    where_clause_sl = """menu_id IN (SELECT id FROM Menus WHERE user_id = %s
                                                                AND submitted_at IS NULL)"""
    shopping_list_model.update_with_where(data, where_clause=where_clause_sl, where_values=(user_id,))

    menu_model.update(menu_id, data)
    return redirect(url_for('menus.menu'))

@bp.route('/delete-all_drafts', methods=['GET', 'POST'])
@login_required
def delete_all_drafts():
    user_id = current_user.id
    data = {'deleted_at':datetime.utcnow()}

    mm_clause = """menu_id IN (SELECT id FROM Menus WHERE user_id = %s AND submitted_at IS NULL)"""
    menu_meals_model.update_with_where(data, where_clause=mm_clause, where_values=(user_id,))

    sli_clause = """shop_list_id IN (SELECT id FROM Shopping_list WHERE menu_id 
                                                                    IN (SELECT id FROM Menus WHERE user_id = %s
                                                                                                AND submitted_at IS NULL))"""
    shopping_list_items_model.update_with_where(data, where_clause=sli_clause, where_values=(user_id,))

    sl_clause = """menu_id IN (SELECT id FROM Menus WHERE user_id = %s
                                                        AND submitted_at IS NULL)"""
    shopping_list_model.update_with_where(data, where_clause=sl_clause, where_values=(user_id,))

    m_clause = "user_id = %s AND submitted_at IS NULL"
    menu_model.update_with_where(data, where_clause=m_clause, where_values=(user_id,))

    flash("All draft menus have been deleted.", "success")
    return redirect(url_for('menus.menu'))

@bp.route('/update-menu-item', methods=['POST'])
@login_required
def update_menu_item():
    user_id = current_user.id
    recipe_id = request.form.get('recipe_id')
    menu_id = request.form.get('menu_id')
    meal_id = request.form.get('meal_id')
    validate_menu_id(menu_id, user_id)
    query = "UPDATE Menu_meals SET recipe_id = %s, if_picked_manually = 1 WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL"
    menu_meals_model.run_write(query, (recipe_id, menu_id, meal_id))

    flash("Menu updated!", "success")
    return redirect(url_for('menus.menu'))

@bp.route('/history', methods=['GET', 'POST'])
@login_required
def history():
    start_date = request.form.get('start_date', '')
    end_date = request.form.get('end_date', '')
    user_id = current_user.id
    date_clause = ''
    meals_clause = ''
    params = (current_user.id,)
    users_current_date = get_users_time_request(user_id, request).date()

    if start_date and end_date:
        meals_clause = "AND m.menu_date BETWEEN %s AND %s"
        date_clause = "AND menu_date BETWEEN %s AND %s"
        params = (current_user.id, start_date, end_date)

    history_query = f"""SELECT id, date(created_at) as `created at`, menu_date FROM Menus WHERE user_id = %s {date_clause} AND deleted_at IS NULL AND submitted_at IS NOT NULL ORDER BY id DESC;"""
    meals_query = f"""
        SELECT mm.menu_id,
               mm.meal_id,
               mm.meal_time,
               ms.`name` as meal_type,
               r.`name` as recipe_name,
               mm.recipe_id

        FROM Menu_meals mm
        JOIN Menus m ON mm.menu_id = m.id
        JOIN Recipes r ON mm.recipe_id = r.id
        JOIN Meals ms ON mm.meal_id = ms.id
        WHERE m.user_id = %s {meals_clause} AND mm.deleted_at IS NULL AND m.deleted_at IS NULL AND m.submitted_at IS NOT NULL
        ORDER BY m.created_at DESC, mm.meal_time ASC;
        """
    history = recipe_model.run_fetch(history_query, params)
    meals = recipe_model.run_fetch(meals_query, params)
    if history:
        for entry in history:
            entry['date'] = entry['menu_date'].strftime("%B %d, %Y")
            entry['meals'] = [meal for meal in meals if meal['menu_id'] == entry['id']]
        for meal in meals:
            meal['meal_time'] = hh_mm_ss_to_hh_mm(meal['meal_time'])
    else:
        history = []

    return render_template('history.html', history=history, date_now=users_current_date, start_date=start_date, end_date=end_date)


@bp.route('/get_calendar_link/<int:meal_id>/<int:menu_id>')
def get_calendar_link(meal_id, menu_id):
    try:
        query = '''SELECT r.name as recipe_name, mm.menu_id, mm.meal_time, m.menu_date
                 FROM Menu_meals mm
                 JOIN Recipes r ON mm.recipe_id = r.id
                 JOIN Menus m ON mm.menu_id = m.id
                 WHERE mm.meal_id = %s 
                 AND mm.menu_id = %s 
                 AND mm.deleted_at IS NULL  
                 AND m.deleted_at IS NULL'''
        result = recipe_model.run_fetch(query, (meal_id, menu_id))
        if not result:
            return redirect(url_for('menu'))
        user = users_model.select_by_id(current_user.id)
        user_tz  = user['timezone'] if isinstance(user, dict) else 'UTC'
        user_tz = ZoneInfo(user_tz)

        result = result[0] or None
        if not result:
            return redirect(url_for('menu'))
        meal = result
        menu_date = meal['menu_date']
        raw_time = meal['meal_time']

        naive_start = datetime.combine(menu_date, (datetime.min + raw_time).time())

        # 3. LOCALIZE it (Tell Python: "This 18:00 is Kyiv time")
        local_start = datetime.now(user_tz).replace(year=naive_start.year, month=naive_start.month, day=naive_start.day, hour=naive_start.hour, minute=naive_start.minute, second=0, microsecond=0)

        # 4. CONVERT to UTC (This changes 18:00 Kyiv to 16:00 UTC)
        utc_start = local_start.astimezone(timezone.utc)

        # 5. Add your duration to the UTC time
        utc_end = utc_start + timedelta(minutes=30)

        # 6. Format for Google (The 'Z' now correctly refers to 16:00 UTC)
        start_fmt = utc_start.strftime('%Y%m%dT%H%M%SZ')
        end_fmt = utc_end.strftime('%Y%m%dT%H%M%SZ')

        # 4. Build the URL
        title = quote(f"🍽️ Meal: {meal['recipe_name']}")
        calendar_url = (
            f"https://www.google.com/calendar/render?action=TEMPLATE"
            f"&text={title}"
            f"&dates={start_fmt}/{end_fmt}"
            f"&details=Time+to+eat!"
        )

        return redirect(calendar_url)

    except Exception as e:
        print(f"Calendar Error: {e}")
        return redirect(url_for('menu'))

@bp.route('/update_meal_time', methods=['POST'])
def update_meal_time():
    data = request.get_json(silent=True) or {}
    menu_id = data.get('menu_id') or '0'
    meal_id = data.get('meal_id')
    new_meal_time = str(data.get('meal_time')
)
    get_owned_menu(int(menu_id), current_user.id)

    if not isinstance(menu_id, int) or not isinstance(meal_id, int):
        return jsonify(error='Invalid ids'), 400
    try:
        datetime.strptime(new_meal_time, '%H:%M')
    except (TypeError, ValueError):
        return jsonify(error='Invalid time'), 400
    params = {'menu_id':menu_id, 'meal_id':meal_id}
    current_meal_time = menu_meals_model.select_columns_with_where(['meal_time'], where_params=params)
    if isinstance(current_meal_time, list) and current_meal_time:
        current_meal_time = hh_mm_ss_to_hh_mm(current_meal_time[0]['meal_time'])
    else: 
        return jsonify(error='Meal not found'), 404
    if current_meal_time != new_meal_time:
        menu_meals_model.update_with_where({'meal_time':new_meal_time}, where_params=params)  
    return jsonify(ok=True)