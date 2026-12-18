import random
from flask import redirect, url_for, request
from flask_login import current_user
from datetime import datetime, timedelta
from menu_generator.services.time_utils import local_time_to_utc_range_now
from menu_generator.services.permissions import get_owned_menu
from menu_generator.database.models import BaseModel


def clean_menu_draft(user_id, user_model, menu_model):
    user_tz = user_model.select_by_id(user_id)['timezone'] or 'UTC'
    current_date = local_time_to_utc_range_now(user_tz, return_now=True)[2].date()  # Get current local date in user's timezone
    unfinished_menu = menu_model.run_fetch("SELECT * FROM Menus WHERE user_id = %s AND DATE(created_at) = %s AND submitted_at IS NULL AND deleted_at IS NULL", (user_id, current_date))
    if unfinished_menu:
        menu_id = unfinished_menu[0]['id']
        menu_model.update(menu_id,{'deleted_at':datetime.utcnow()})


def match_meal_to_recipe(meal_model, meal_id:int, cols)->str | None:
        meal_name = meal_model.select_by_id(meal_id)['name']
        for col in cols:
            if meal_name.lower() in col.lower().replace('_', ' '):
                return col
        return None


def generate_meal(meal_id:int, 
                  meal_model:BaseModel, 
                  recipe_model:BaseModel, 
                  return_recipe_list=False)->list[dict]:
    '''This function generates a meal by taking a meal_id (which corresponds to a meal type like breakfast, lunch, etc.) and randomly selecting a recipe from the
    database that matches that meal type.
    Returns a single recipe dictionary in a list if return_recipe_list is False, or a list of matching recipes if return_recipe_list is True.'''
    col = match_meal_to_recipe(meal_model, meal_id, recipe_model.columns)
    list_recipes = recipe_model.run_fetch(f"SELECT * FROM Recipes WHERE {col} = %s AND deleted_at IS NULL", (1,))
    if return_recipe_list:
        return list_recipes
    recipe = random.choice(list_recipes)
    return [recipe]


def generate_menu(menu_id:int, 
                  selected_meals:list, 
                  meal_model:BaseModel,
                  recipe_model:BaseModel)->list[dict]:
    '''This function generates a menu by taking a menu_id and a list of selected meal types
    (e.g., breakfast, lunch, dinner) and creating a draft menu with randomly selected recipes for each meal type.
    Returns a list of dictionaries, where each dictionary represents a meal in the menu with its associated recipe and details.'''
    draft_menu_meals = []

    for name in selected_meals:
        
        meal = meal_model.run_fetch("SELECT id, default_time FROM Meals WHERE name = %s", (name,))
        meal = meal[0] if meal else {}
        meal_id = meal['id']
        meal_time_default = meal['default_time']
        draft_recipe_ids = [meal['recipe_id'] for meal in draft_menu_meals] 
        recipe = generate_meal(meal_id, meal_model, recipe_model)[0]
  
        # TODO FIX LOOP. AVOID LIMIT
        attempts = 0
        while recipe['id'] in draft_recipe_ids and attempts < 5:
            recipe = generate_meal(meal_id, meal_model, recipe_model)[0]
            attempts += 1

        draft_meal = {
                            'menu_id': menu_id,
                            'meal_id': meal_id,
                            'recipe_id': recipe['id'],
                            'meal_time': meal_time_default,

                            'is_leftover_plan': 0,
                            'regenerated_times': 0,
                            'if_picked_manually': 0
            }
        draft_meal['recipe_name'] = recipe['name']
        draft_meal['meal_type'] = name
        draft_menu_meals.append(draft_meal)

        # Final formatting loop for Jinja2
    for meal in draft_menu_meals:
        if isinstance(meal['meal_time'], timedelta):
            # Calculate hours and minutes from total seconds
            total_seconds = int(meal['meal_time'].total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
            # Format as "HH:MM" (e.g., 07:00)
        meal['meal_time'] = f"{hours:02}:{minutes:02}"
    return draft_menu_meals



def fetch_meals_for_existing_menu(menu_id:int, menu_meals_model:BaseModel):
    query_meals = """
                     SELECT mm.*, r.name as recipe_name, m.name as meal_type
                     FROM Menu_meals mm
                     JOIN Recipes r ON mm.recipe_id = r.id
                     JOIN Meals m ON mm.meal_id = m.id
                     WHERE mm.menu_id = %s
                     AND mm.deleted_at IS NULL
     
                 """
    menu_meals = menu_meals_model.run_fetch(query_meals, (menu_id,))
    return menu_meals


def fetch_today_menu(users_model:BaseModel,
                     menu_model:BaseModel,
                     menu_meals_model:BaseModel
                     )->tuple:
    '''This function checks if the user already has a menu for today in the database. If they do, it retrieves that menu and its associated meals.
    If not, it returns an empty list, indicating that a new menu should be generated. It also handles timezone conversion to ensure that "today"
    is based on the user's local time.
    Returns a tuple containing the list of meals for today's menu, the menu_id if it exists, and a success message if the menu has already been submitted.'''
    user = users_model.select_by_id(current_user.id)
    tz_name = user.get('timezone') if user else None
    user_timezone = request.form.get('user_timezone', tz_name or 'UTC')

    start_utc, end_utc, now_local = local_time_to_utc_range_now(user_timezone, return_now=True)
    print(f'local start: {start_utc}, local end: {end_utc}, now_local: {now_local}')

    query_today = """
        SELECT *, DATE(created_at) as created_date FROM Menus
        WHERE user_id = %s
        AND created_at BETWEEN %s AND %s
        AND deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT 1
    """
    latest_menu = menu_model.run_fetch(query_today, (current_user.id, start_utc, end_utc))

    draft_meals = []
    menu_id = None
    success_message = None # Default to None

    if latest_menu and (latest_menu[0]['created_date'] == now_local.date()):
        menu_id = latest_menu[0]['id']

        # If submitted_at is not equal to None, set success_message
        if latest_menu[0].get('submitted_at'):
            success_message = "You have already submitted today's menu."

        # Fetch associated meals regardless, so they show up on the page
        draft_meals = fetch_meals_for_existing_menu(menu_id, menu_meals_model)

    return draft_meals, menu_id, success_message


def fetch_menu_by_date(user_id, menu_date, menu_model):
    '''This function retrieves a menu for a specific user on a specific date.
    If a menu exists, it returns the menu; otherwise, it returns None.'''
    query = """
        SELECT *, DATE(created_at) as created_date FROM Menus
        WHERE user_id = %s
        AND DATE(menu_date) = %s
        AND deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT 1
    """
    menu = menu_model.run_fetch(query, (user_id, menu_date))
    return menu[0] if menu else None


def validate_menu_id(menu_id, user_id):
    if menu_id:
            menu_id = int(menu_id)
            get_owned_menu(menu_id, user_id)
    if not menu_id:
            return redirect(url_for('menus.menu'))

