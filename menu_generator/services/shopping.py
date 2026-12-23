from menu_generator.services.utils import fetch_user_language
from menu_generator.database.models import BaseModel


def consolidate_by_ingredient(rows, units_model, ingredient_densities=None):
    """
    rows: List of dicts from SQL (ingredient_id, measure, units, category_id)
    ingredient_densities: Optional dict mapping ingredient_id to a specific density
    """

    SHOPPING_BUFFER = 1.10

    unit_rows = units_model.run_fetch("SELECT name, category, factor FROM Units")
    unit_metadata = {row['name'].lower().strip(): {'category': row['category'], 'factor': float(row['factor'])} for row in unit_rows}
    
    consolidated = {}
    ingredient_densities = ingredient_densities or {}

    for row in rows:
        ing_id = row['ingredient_id']
        measure = float(row['measure'])
        unit_name = row['units'].lower().strip()
        cat_id = row['category_id']
        
        if ing_id not in consolidated:
            consolidated[ing_id] = {
                'total_base_mass': 0.0,    # Grams
                'total_base_volume': 0.0,  # Milliliters
                'counts': {},
                'as_required': set(),               # 'pcs', 'clove', etc.
                'category_id': cat_id,   # Preserve category for UI grouping
            }

        # Look up unit details from units.csv
        u_info = unit_metadata.get(unit_name)
        if not u_info:
            # If unit is unknown, treat as a Count to avoid losing data
            consolidated[ing_id]['counts'][unit_name] = consolidated[ing_id]['counts'].get(unit_name, 0) + measure
            continue

        factor = float(u_info['factor'])
        category = u_info['category']

        if category == 'Mass':
            consolidated[ing_id]['total_base_mass'] += measure * factor
        elif category == 'Volume':
            consolidated[ing_id]['total_base_volume'] += measure * factor
        elif category == 'Count':
            consolidated[ing_id]['counts'][unit_name] = consolidated[ing_id]['counts'].get(unit_name, 0) + measure
        else:
            # Handle "to serve" or other subjective units
            consolidated[ing_id]['as_required'].add(unit_name)

    # Final conversion step
    final_shopping_list = []
    for ing_id, data in consolidated.items():
        # Get density: uses specific DB density, otherwise defaults to 1.0
        # Defaulting to 1.0 for volume-to-mass is a safe overestimate for dry goods.
        density = float(ingredient_densities.get(ing_id, SHOPPING_BUFFER))
        
        # Merge Volume into Mass: mass = volume * density
        total_grams = data['total_base_mass'] + (data['total_base_volume'] * density)

        if total_grams > 0:
            # Choose readable unit: kg if > 1000g, otherwise g
            if total_grams >= 1000:
                final_shopping_list.append({
                    'ingredient_id': ing_id,
                    'measure': round(total_grams / 1000, 1),
                    'units': 'kg',
                    'category_id': data['category_id']
                })
            else:
                final_shopping_list.append({
                    'ingredient_id': ing_id,
                    'measure': round(total_grams),
                    'units': 'g',
                    'category_id': data['category_id']
                })
        # Add separate entries for items like "2 pcs" or "3 cloves"
        for unit, qty in data['counts'].items():
            final_shopping_list.append({
                'ingredient_id': ing_id,
                'measure': qty,
                'units': unit,
                'category_id': data['category_id']
            })

    return final_shopping_list


def group_by_category(items):
    """
    Transforms a flat list of dictionaries into a grouped dictionary.
    Input: [{'name': 'Apple', 'category': 'Fruit', ...}, {'name': 'Milk', 'category': 'Dairy', ...}]
    Output: {'Fruit': [{'name': 'Apple', ...}], 'Dairy': [{'name': 'Milk', ...}]}
    """
    grouped = {}
    for item in items:
        # Use 'Other' if category is somehow missing
        cat = item.get('category') or 'Other'
        if cat not in grouped:
            grouped[cat] = []
        grouped[cat].append(item)
    return grouped


def get_or_create_ingredient(name: str, 
                             category_id: int, 
                             user_id: int, 
                             user_lang: str,
                             ALLOWED_LANGS:list,
                             users_model:BaseModel,
                             languages_model:BaseModel,
                             ingredients_model:BaseModel,
                             ingredients_categories_map:BaseModel
                             ) -> dict:
    """Return {'id': ..., 'name': ...} for this ingredient, creating it if it is new."""

    user_lang = fetch_user_language(user_id, users_model, languages_model)
    if user_lang not in ALLOWED_LANGS:
        raise ValueError(f"Invalid language: {user_lang}")

    name = name.strip().lower()
    rows = ingredients_model.run_fetch(
        f"SELECT id FROM Ingredients WHERE LOWER(name) = LOWER(%s) OR LOWER(`{user_lang}`) = LOWER(%s)",
        (name, name))

    if rows:
        rows = rows[0]
        ingredient_id = rows['id'] if rows and isinstance(rows, dict) else None
        cat_rows = ingredients_categories_map.select_columns_with_where( ['id', 'category_id'], {'ingredient_id': ingredient_id})
        cat_map = cat_rows[0] if cat_rows else None
        if not cat_map:
            ingredients_categories_map.insert(
                {'ingredient_id': ingredient_id, 'category_id': category_id, 'user_id': user_id})
        elif not cat_map['category_id']:
            ingredients_categories_map.update_with_where({'category_id': category_id}, where_params={'id': cat_map['id']})
    else:
        title = name.title()
        ingredient_id = ingredients_model.insert(
            {'created_by_user_id': user_id, user_lang: title, 'name': title})
        ingredients_categories_map.insert(
            {'ingredient_id': ingredient_id, 'category_id': category_id, 'user_id': user_id})

    shown = ingredients_model.run_fetch(
        f"SELECT COALESCE(`{user_lang}`, name) AS name FROM Ingredients WHERE id = %s", (ingredient_id,))
    return {'id': ingredient_id, 'name': shown[0]['name'] if shown else name.title()}