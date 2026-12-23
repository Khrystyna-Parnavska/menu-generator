import os
from typing import cast
from flask import Blueprint, flash, render_template, url_for, make_response, redirect, request, current_app, session
from flask_login import current_user, login_required
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
from menu_generator.database.models import BaseModel
from menu_generator.database.tables import country_model,\
                            units_model, \
                            source_model, \
                            ingredients_model, \
                            ingredient_categories_model, \
                            recipe_model, \
                            recipe_categories_model, \
                            recipe_ingredients_model, \
                            favorites_recipes_model, \
                            menu_meals_model, \
                            meal_model, \
                            users_model, \
                            languages_model
from menu_generator.services.utils import fetch_favorites, group_ingredient_categories, fetch_user_language
from menu_generator.services.permissions import get_accessible_recipe
from menu_generator.services.menu_utils import match_meal_to_recipe
from menu_generator.services.time_utils import hh_mm_ss_to_hh_mm
from menu_generator.extensions import UPLOAD_FOLDER

bp = Blueprint('recipes', __name__)
meals_from_db = meal_model.select_all()



def fetch_data_for_recipe_page_render()->dict:
    user_lang = fetch_user_language(current_user.id, users_model, languages_model)
    all_ingredients = ingredients_model.run_fetch(f"""SELECT COALESCE({user_lang}, name) AS name
                                                            FROM Ingredients 
                                                            WHERE deleted_at IS NULL 
                                                            ORDER BY name ASC""")
    grouped_categories = group_ingredient_categories(ingredient_categories_model)
    recipe_categories = recipe_categories_model.select_all()
    countries = country_model.select_all()
    units = units_model.select_columns_with_where(['id', 'name'])
    user_source_id = source_model.run_fetch("SELECT id FROM Data_sources WHERE name = %s", ('User_submitted',))
    user_source_id = user_source_id[0]['id'] if user_source_id else None
    
    none_country_id = country_model.run_fetch("SELECT id FROM Countries WHERE name = 'None'")
    none_country_id = none_country_id[0]['id'] if none_country_id else None
    results = {'all_ingredients': all_ingredients,
               'grouped_categories': grouped_categories,
               'recipe_categories': recipe_categories,
               'countries': countries,
               'units': units,
               'user_source_id': user_source_id,
               'none_country_id': none_country_id,
               'meals': meals_from_db
               }
    return results


def fetch_recipe_form_and_update_db(operation_type:str,
                                    country_model:BaseModel,
                                    recipe_model:BaseModel,
                                    recipe_ingredients_model:BaseModel,
                                    favorites_recipes_model:BaseModel,
                                    meal_model:BaseModel,
                                    ing_model:BaseModel,
                                    recipe_id=None, 
                                    source_id=None, 
                                    return_new_recipe_id=False)->int | None:
    '''
    this function handles both inserting a new recipe and updating an existing one,
    depending on the operation_type parameter. It extracts all relevant data from
    the form, processes it, and then updates the database accordingly.
    operation_type: 'INSERT' or 'UPDATE' - whether we're adding a new recipe or
    updating an existing one
    '''
    get_accessible_recipe(recipe_id, current_user.id, owner_only=True)

    # Get main recipe data
    name = str(request.form.get('name')).strip().title()
    meal_ids = request.form.getlist('meal_ids')

    prep_h = request.form.get('prep_hours', 0)
    prep_m = request.form.get('prep_minutes', 0)
    cook_h = request.form.get('cooking_hours', 0)
    cook_m = request.form.get('cooking_minutes', 0)
    prep_time = timedelta(hours=int(prep_h or 0), minutes=int(prep_m or 0))
    cooking_time = timedelta(hours=int(cook_h or 0), minutes=int(cook_m or 0))

    instructions = request.form.get('instructions')
    cat_id = request.form.get('category_id')
    try:
        n_portions = int(request.form.get('n_portions') or '1')
    except (TypeError, ValueError):
        flash("Number of portions must be a valid integer. Defaulting to 1.", "error")
        n_portions = 1
    country_id = request.form.get('country_id') or '0'
    file = request.files.get('thumb_file')
    thumb_url = request.form.get('thumb_url')

    final_thumb_path = thumb_url

    # If a file exists and has a filename, save thumb
    if file and file.filename != '':
        filename = secure_filename(file.filename)
        os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)

        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

    
        final_thumb_path = f"/{UPLOAD_FOLDER}/{filename}"

    if not n_portions:
        n_portions = 1
    country = country_model.select_by_id(country_id)
    country_name =  country.get('name')if country else None

    if operation_type == 'UPDATE':
        new_recipe_id = recipe_id

        recipe_query = """
            UPDATE Recipes
            SET name=%s, country_id=%s, category_id=%s, n_portions=%s,
                prep_time=%s, cooking_time=%s, instructions=%s, area=%s, thumb=%s, source_id=%s
            WHERE id=%s AND deleted_at IS NULL
        """

        recipe_model.run_write(recipe_query, (name, country_id, cat_id, n_portions,
                               prep_time, cooking_time, instructions, country_name,
                               final_thumb_path, source_id, new_recipe_id))

        # Reset all meal flags to 0 before applying new ones
        meal_cols = [c for c in recipe_model.columns if c.startswith('if_')]
        for col in meal_cols:
            recipe_model.run_write(f"UPDATE Recipes SET {col} = 0 WHERE id = %s", (new_recipe_id,))

    elif operation_type == 'INSERT':
        recipe_query = f"""
                INSERT INTO Recipes (name, country_id, category_id, n_portions, prep_time, cooking_time, instructions, area, thumb, rating, created_by_user_id, source_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 10, %s, %s)
            """
        new_recipe_id = recipe_model.run_insert(recipe_query, (name, country_id, cat_id, n_portions, prep_time, cooking_time, instructions, country_name, final_thumb_path, current_user.id, source_id))

        favorites_recipes_model.insert({
            'user_id': current_user.id,
            'recipe_id': new_recipe_id
            })

    else:
        raise ValueError("Invalid operation type. Must be 'INSERT' or 'UPDATE'.")

    # Insert flags for meal types in the Recipes table
    for meal_id in meal_ids:
        col = match_meal_to_recipe(meal_model, int(meal_id), recipe_model.columns)
        if col:
            recipe_model.run_write(f"UPDATE Recipes SET {col} = 1 WHERE id = %s", (new_recipe_id,))

    # Get ingredient lists from form
    ing_names = request.form.getlist('ing_name[]')
    ing_measures = request.form.getlist('ing_measure[]')
    ing_units = request.form.getlist('ing_unit[]')
    ing_prep_notes = request.form.getlist('ing_prep_notes[]')

    # Clear existing ingredients for this recipe
    ri_param = {'recipe_id':new_recipe_id}
    recipe_ingredients_model.update_with_where({'deleted_at':datetime.utcnow()}, where_params=ri_param)
    user_lang = fetch_user_language(current_user.id, users_model, languages_model)
    for i in range(len(ing_names)):
        name = ing_names[i].strip().title()
        if not name: continue

        # 1. Check if ingredient already exists
        
        existing = ing_model.run_fetch(f"SELECT id FROM Ingredients WHERE {user_lang} = %s AND deleted_at IS NULL", (name,))

        if existing:
            ing_id = existing[0]['id']
        else:
            # 2. If it doesn't exist, create it
            data = {'name': name,
                      'created_by_user_id': current_user.id}
            if user_lang != 'name':
                col = f'name, {user_lang}'
                data[user_lang] = name
            ing_id = ing_model.insert(data)

        # 3. Link the ingredient to the recipe
        recipe_ingredients_model.run_insert(f"""
                INSERT INTO Recipes_ingredients (recipe_id, ingredient_id, measure, unit_id, prep_notes, order_index, source_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (new_recipe_id, ing_id, ing_measures[i], ing_units[i], ing_prep_notes[i], i, source_id))
    if return_new_recipe_id:
        return new_recipe_id


@bp.route('/manual-search', methods=['GET', 'POST'])
@bp.route('/manual-search/<int(signed=True):meal_id>', defaults={'menu_id': None}, methods=['GET', 'POST'])
@bp.route('/manual-search/<int(signed=True):meal_id>/<int:menu_id>', methods=['GET', 'POST'])
def manual_search(meal_id=None, menu_id=None):
    if meal_id and menu_id:
        session['manual_search'] = {'meal_id': meal_id, 'menu_id': menu_id}

    favs = request.args.get('show_favorites')
    favorite_ids = fetch_favorites(current_user.id, favorites_recipes_model, return_ids_only=True)

    search_query = request.args.get('search', '')
    category_id = request.args.get('category')
    params = []
    query = "SELECT * FROM Recipes WHERE deleted_at IS NULL"

    if meals_from_db:
        valid_meal_ids = {m['id'] for m in meals_from_db}
    else:
        valid_meal_ids = []

    if meal_id and (meal_id in valid_meal_ids):
        col = match_meal_to_recipe(meal_model, meal_id, recipe_model.columns)
        query += f" AND {col} = 1"
    #else:
    #    query += " 1=1"

    if search_query:
        query += " AND name LIKE %s"
        params.append(f"%{search_query}%")

    if category_id:
        query += " AND category_id = %s"
        params.append(category_id)

    if favs == '1' :
        if not current_user.is_authenticated:
                    flash("Log in to see your favorite recipes.", "info")
                    return redirect(url_for('recipes.manual_search'))
        if favorite_ids:
            placeholders = ', '.join(['%s'] * len(favorite_ids))
            query += f" AND id IN ({placeholders})"
            params.extend(favorite_ids)
        else:
            flash('No recipes in favorites', 'info')

    recipes = recipe_model.run_fetch(query, tuple(params))

    categories = recipe_categories_model.select_all()
    return render_template('manual_search.html',
                           recipes=recipes,
                           categories=categories,
                           meal_id=meal_id,
                           menu_id=menu_id,
                           search_query=search_query,
                           favorite_ids=favorite_ids,
                           user_id=current_user.id if current_user.is_authenticated else None)

@bp.route('/select-recipe/<int:meal_index>/<int:recipe_id>/<int:menu_id>', methods=['POST'])
@login_required
def select_recipe(meal_index, recipe_id, menu_id):
    get_accessible_recipe(recipe_id, current_user.id)
    draft_menu = menu_meals_model.run_fetch("SELECT * FROM Menu_meals WHERE menu_id = %s AND meal_id = %s ORDER BY meal_id ASC", (menu_id, meal_index + 1))
    if draft_menu:
        draft_menu = draft_menu[0]  # Get the single meal entry for this meal_index
        # Fetch the full recipe details
        recipe = recipe_model.run_fetch("SELECT * FROM Recipes WHERE id = %s", (recipe_id,))
        recipe = recipe[0] if recipe else {}

        # Update the specific meal in the draft
        draft_menu['recipe_id'] = recipe['id']
        draft_menu['recipe_name'] = recipe['name']
        draft_menu['if_picked_manually'] = 1

        # Update the database with the new recipe selection
        update_query = """
            UPDATE Menu_meals
            SET recipe_id = %s, if_picked_manually = 1
            WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL
        """
        menu_meals_model.run_write(update_query, (recipe_id, menu_id, draft_menu['meal_id']))

    return redirect(url_for('menus.menu'))


@bp.route('/recipe/<int:recipe_id>', methods=['GET', 'POST'])
@bp.route('/recipe/<int:recipe_id>/<int:menu_id>', methods=['GET', 'POST'])
@login_required
def recipe_details(recipe_id, menu_id=None):
    get_accessible_recipe(recipe_id, current_user.id)
    user_lang = fetch_user_language(current_user.id, users_model, languages_model)
    favorite_ids = fetch_favorites(current_user.id, favorites_recipes_model, return_ids_only=True)
    recipe = recipe_model.run_fetch("SELECT * FROM Recipes WHERE id = %s", (recipe_id,))
    recipe = recipe[0] if recipe else {}

    query = f"""
        SELECT COALESCE(i.{user_lang}, i.name) as ingredient_name, ri.measure, u.name as unit_name, ri.prep_notes
        FROM Recipes_ingredients ri
        JOIN Ingredients i ON ri.ingredient_id = i.id
        JOIN Units u ON ri.unit_id = u.id
        WHERE ri.recipe_id = %s AND ri.deleted_at IS NULL
        ORDER BY ri.order_index ASC
    """
    ingredients = recipe_model.run_fetch(query, (recipe_id,))
    meal_index = request.args.get('meal_index', -1, type=int)

    return render_template('recipe_details.html',
                           user_id=current_user.id,
                           recipe=recipe,
                           recipe_ingredients=ingredients,
                           meal_index=meal_index,
                           favorite_ids=favorite_ids,
                           menu_id=menu_id)

@bp.route('/add-recipe', methods=['GET', 'POST'])
@login_required
def add_recipe():
    # 1. Get the context from session so we know which menu slot we are filling
    manual_search_data = session.get('manual_search')

    if request.method == 'POST':
        try:
            # This creates the recipe and returns the new ID
            recipe_id = fetch_recipe_form_and_update_db('INSERT',
                                                        country_model,
                                                        recipe_model,
                                                        recipe_ingredients_model,
                                                        favorites_recipes_model,
                                                        meal_model,
                                                        ingredients_model,
                                                        return_new_recipe_id=True)
            flash('Recipe created and added to your menu!', 'success')

            if manual_search_data:
                meal_index = manual_search_data.get('meal_index')
                menu_id = manual_search_data.get('menu_id')

                # Get the actual meal_type_id (e.g., ID for 'Breakfast')
                meal_type_id = meals_from_db[meal_index]['id']

                # 2. UPDATE THE MENU DIRECTLY
                # We update the specific menu and meal slot with the new recipe_id
                query = """
                    UPDATE Menu_meals
                    SET recipe_id = %s, if_picked_manually = 1
                    WHERE menu_id = %s AND meal_id = %s AND deleted_at IS NULL
                """
                menu_meals_model.run_write(query, (recipe_id, menu_id, meal_type_id))

                # 3. GO BACK TO MENU
                return redirect(url_for('menus.menu'))

            # Fallback if no session data found
            return redirect(url_for('recipes.manual_search'))

        except Exception as e:
            print(f"Error: {e}")
            flash('Failed to add recipe.', 'error')
            return redirect(url_for('recipes.add_recipe'))
    
    data = fetch_data_for_recipe_page_render()
    return render_template('add_recipe.html',
                           data=data)

@bp.route('/edit-recipe/<int:recipe_id>', methods=['GET'])
@login_required
def edit_recipe(recipe_id):
    get_accessible_recipe(recipe_id, current_user.id, owner_only=True)
    user_lang = fetch_user_language(current_user.id, users_model, languages_model)
    recipe = recipe_model.select_by_id(recipe_id)
    if recipe:
        recipe_d = cast(dict, recipe)
    else:
        flash('An error occurred while updating the recipe. Please try again.', 'error')
        redirect(request.referrer or url_for('recipes.manual_search'))
    recipe_items = recipe.items() if recipe else {}
    active_columns = [col.lower() for col, value in recipe_items if value == 1]

    for meal_ in meals_from_db:
        # 1. Get the name and strip the 's' if it exists for a looser match
        name = meal_.get('name', '').lower().strip()
        is_match = False
        for col in active_columns:
            norm_col = col.replace('if_', '').replace('_', ' ');
            # 2. Check if the meal name is in the column OR the column name is in the meal name
            if name in norm_col or norm_col in name:
                is_match = True
                break
        meal_['checked'] = is_match

    recipe_ingredients = recipe_ingredients_model.run_fetch(f"""
        SELECT ri.*, 
                COALESCE(i.{user_lang}, i.name) as name
        FROM Recipes_ingredients ri
        JOIN Ingredients i ON ri.ingredient_id = i.id
        WHERE ri.recipe_id = %s AND i.deleted_at IS NULL
        ORDER BY ri.order_index ASC
    """, (recipe_id,))


    recipe_d['prep_time'] = hh_mm_ss_to_hh_mm(recipe_d.get('prep_time'))
    recipe_d['cooking_time'] = hh_mm_ss_to_hh_mm(recipe_d.get('cooking_time'))

    prep_split = recipe_d.get('prep_time', '00:30').split(':')
    recipe_d['prep_hrs'] = prep_split[0]
    recipe_d['prep_mins'] = prep_split[1]

    cook_split = recipe_d.get('cooking_time', '00:30').split(':')
    recipe_d['cook_hrs'] = cook_split[0]
    recipe_d['cook_mins'] = cook_split[1]

    data = fetch_data_for_recipe_page_render()
    data['recipe_ingredients'] = recipe_ingredients

    response = make_response(render_template('edit_recipe.html',
                           recipe=recipe,
                           data=data))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response


@bp.route('/save-changes/<int:recipe_id>', methods=['POST'])
@login_required
def save_changes(recipe_id):
    # Get form data and update the recipe in the database
    try:
        fetch_recipe_form_and_update_db('UPDATE',
                                        country_model,
                                        recipe_model,
                                        recipe_ingredients_model,
                                        favorites_recipes_model,
                                        meal_model,
                                        ingredients_model,
                                        recipe_id=recipe_id)
        
        flash('Recipe updated successfully!', 'success')
        return redirect(url_for('recipes.recipe_details', recipe_id=recipe_id))
    except Exception as e:
        print(f"Error updating recipe: {e}")
        flash('An error occurred while updating the recipe. Please try again.', 'error')
        return redirect(url_for('recipes.edit_recipe', recipe_id=recipe_id))


@bp.route('/delete-recipe/<int:recipe_id>', methods=['POST'])
@login_required
def delete_recipe(recipe_id):
    try:
        user_id = current_user.id
        get_accessible_recipe(recipe_id, user_id, owner_only=True)
        from_favorites = request.form.get('from_favorites') == '1'
        # First, remove from favorites if it exists there to avoid orphaned records
        if_favorite = favorites_recipes_model.run_fetch("SELECT id FROM User_favorite_recipes WHERE recipe_id = %s AND user_id = %s", (recipe_id, current_user.id))
        data = {'deleted_at':datetime.utcnow()}
        if if_favorite:
            fr_params = {'recipe_id': recipe_id,
                         'user_id':user_id}
            favorites_recipes_model.update_with_where(data, where_params=fr_params)
        ri_param = {'recipe_id' : recipe_id}
        recipe_ingredients_model.update_with_where(data, where_params=ri_param)
        ri_param['created_by_user_id'] = user_id
        del ri_param['recipe_id']
        ri_param['id'] = recipe_id
        recipe_model.update_with_where(data, where_params=ri_param)
        flash('Recipe deleted successfully!', 'success')
        if from_favorites:
            return redirect(url_for('recipes.favorites'))

        return redirect(url_for('recipes.manual_search'))
    except Exception as e:
        print(f"Error deleting recipe: {e}")
        flash('An error occurred while deleting the recipe. Please try again.', 'error')
        if from_favorites:
            return redirect(url_for('recipes.favorites'))
        return redirect(url_for('recipes.manual_search'))


@bp.route('/favorites')
@login_required
def favorites():

    favorites = fetch_favorites(current_user.id, favorites_recipes_model)
    favorite_ids = [row['id'] for row in favorites if favorites]
    for row in favorites:
        if row['created_by_user_id'] == current_user.id:
            row['is_owner'] = True
    return render_template('favorites.html', favorites=favorites, favorite_ids=favorite_ids, menu_id=0)


@bp.route('/add-favorite/<int:recipe_id>', methods=['POST'])
@login_required
def add_favorite(recipe_id):
    get_accessible_recipe(recipe_id, current_user.id)
    clause = "deleted_at IS NULL"
    exists = favorites_recipes_model.select_columns_with_where(cols=['id',], 
                                                               where_params={'recipe_id': recipe_id, 'user_id':current_user.id},
                                                               where_clause=clause)
    if exists:
        return redirect(request.referrer or url_for('recipes.manual_search', meal_index=-1))

    # Insert into User_favorite_recipes table
    query = """
        INSERT INTO User_favorite_recipes (user_id, recipe_id)
        VALUES (%s, %s)
    """
    favorites_recipes_model.run_insert(query, (current_user.id, recipe_id))

    return redirect(request.referrer or url_for('recipes.manual_search', meal_index=-1))


@bp.route('/remove-favorite/<int:recipe_id>', methods=['POST'])
@login_required
def remove_favorite(recipe_id):
    where_clause = "user_id = %s AND recipe_id = %s"
    favorites_recipes_model.update_with_where(where_clause=where_clause, 
                                              where_values=(current_user.id, recipe_id), 
                                              data={'deleted_at':datetime.utcnow()})

    return redirect(request.referrer or url_for('recipes.manual_search', meal_index=-1))

