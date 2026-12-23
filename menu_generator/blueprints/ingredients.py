from collections.abc import Iterable
from flask_login import login_user, login_required, logout_user, current_user
from flask import Blueprint, jsonify, flash, render_template, redirect, url_for, request, session
from menu_generator.database.tables import ingredients_model, source_model, ingredients_categories_map, users_model, languages_model
from menu_generator.services.utils import fetch_user_language

bp = Blueprint('ingredients', __name__)

@bp.route('/api/check-ingredient', methods=['GET'])
def check_ingredient():
    name = request.args.get('name', '').strip().lower()
    if not name:
        return jsonify({'exists': True}) # Don't show button for empty strings

    # Check your Ingredients table
    result = ingredients_model.run_fetch("SELECT id FROM Ingredients WHERE LOWER(name) = %s AND deleted_at IS NULL", (name,))
    len_results = len(result) if isinstance(result, Iterable) else 0
    return jsonify({'exists': len_results > 0})


@bp.route('/api/add-ingredient', methods=['POST'])
@login_required
def api_add_ingredient():
    data = request.get_json()
    name = data.get('name', '').strip().title()
    density = data.get('density')
    description = data.get('description', '')
    category_id = data.get('category_id', [])

    if not name or not category_id or not density:
        return jsonify({'error': 'Missing data'}), 400

    source_id = source_model.run_fetch("SELECT id FROM Data_sources WHERE name = %s", ('User_submitted',))
    source_id = source_id[0]['id'] if source_id else None
    user_id = current_user.id
    user_language = fetch_user_language(current_user.id, users_model, languages_model)
    try:
        # Check if exists first
        exists = ingredients_model.select_columns_with_where(['id'], {user_language: name})
        if exists:
            return jsonify({'error': 'Already exists'}), 409

        # Insert new ingredient
        
        data = {user_language:name,
                'source_id':source_id,
                'description':description,
                'density':density,
                'created_by_user_id': user_id
                }
        new_ing_id=ingredients_model.insert(data)

        data_map = {'ingredient_id':new_ing_id, 'category_id':category_id}
        ingredients_categories_map.insert(data_map)
        return jsonify({'success': True}), 201
    except Exception as e:
        print(f"DB Error: {e}")
        return jsonify({'error': str(e)}), 500