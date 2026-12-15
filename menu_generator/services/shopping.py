def consolidate_by_ingredient(rows, units_model, ingredient_densities=None):
    """
    rows: List of dicts from SQL (ingredient_id, measure, units, category_id)
    ingredient_densities: Optional dict mapping ingredient_id to a specific density
    """

    unit_rows = units_model.run_query("SELECT name, category, factor FROM Units")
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
                'counts': {},              # 'pcs', 'clove', etc.
                'category_id': cat_id      # Preserve category for UI grouping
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
            consolidated[ing_id]['counts'][unit_name] = "As required"

    # Final conversion step
    final_shopping_list = []
    for ing_id, data in consolidated.items():
        # Get density: uses specific DB density, otherwise defaults to 1.0
        # Defaulting to 1.0 for volume-to-mass is a safe overestimate for dry goods.
        density = float(ingredient_densities.get(ing_id, 1.0))
        
        # Merge Volume into Mass: mass = volume * density
        total_grams = data['total_base_mass'] + (data['total_base_volume'] * density)

        if total_grams > 0:
            # Choose readable unit: kg if > 1000g, otherwise g
            if total_grams >= 1000:
                final_shopping_list.append({
                    'ingredient_id': ing_id,
                    'measure': round(total_grams / 1000, 2),
                    'units': 'kg',
                    'category_id': data['category_id']
                })
            else:
                final_shopping_list.append({
                    'ingredient_id': ing_id,
                    'measure': round(total_grams, 1),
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


def check_user_is_creator(shopping_list_model, list_id, current_user):
    '''check if user is creator of the list'''
    is_creator = shopping_list_model.run_query("SELECT * FROM Shopping_list WHERE id = %s AND user_id = %s", (list_id, current_user.id))
    print(f"check_user_is_creator: {is_creator}")
    return is_creator


def check_list_is_shared_with_user(shopping_list_model, list_id, current_user):
    '''check if list is shared already with the user'''
    is_shared = shopping_list_model.run_query("""
        SELECT sls.*
        FROM Shopping_list_shares sls
        JOIN Shopping_list_invites sli ON sls.invite_id = sli.id
        WHERE sli.shopping_list_id = %s AND sls.user_id = %s
    """, (list_id, current_user.id))
    print(f"check_list_is_shared_with_user: {is_shared}")
    return is_shared