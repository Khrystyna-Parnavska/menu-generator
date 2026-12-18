from menu_generator.database.models import BaseModel

def fetch_existing_translates(language_model)->list[str]:
    existing_translates = language_model.run_fetch(f"SELECT l.code FROM Languages l JOIN Translations t ON t.language_id=l.id")
    if existing_translates and isinstance(existing_translates, list):
                existing_translates = [lang['code'] for lang in existing_translates if isinstance(lang, dict)]

    return existing_translates


def fetch_user_language(user_id, user_model, languages_model):
    user = user_model.select_columns_with_where(where_params={'id':user_id})
    user_lang_id = user[0]['language_id']
    if user_lang_id:
        user_lang = str(languages_model.select_columns_with_where(where_params={'id':user_lang_id})[0]['code'])
    
        existing_translates = fetch_existing_translates(languages_model)
        
        if user_lang in existing_translates:
            return user_lang
    return 'name'


def fetch_favorites(user_id, 
                    favorites_recipes_model:BaseModel, 
                    return_ids_only=False):
    '''This function retrieves the favorite recipes for a specific user. If return_ids_only is True, it returns a list of recipe IDs; otherwise,
    it returns the full recipe details.'''
    query = """
        SELECT r.*
        FROM Recipes r
        JOIN User_favorite_recipes f ON r.id = f.recipe_id
        WHERE f.user_id = %s
        AND r.deleted_at IS NULL AND f.deleted_at IS NULL
    """
    results = favorites_recipes_model.run_fetch(query, (user_id,))
    print(f"Fetched {len(results)} favorite recipes for user_id {user_id}.")
    if return_ids_only:
        return [recipe['id'] for recipe in results]
    return results


def group_ingredient_categories(ingredient_category_model):
    query = """SELECT c.id, c.name, cg.name as main_category_name
                         FROM Ingredient_categories c
                         JOIN Category_groups cg ON c.group_id = cg.id
                         ORDER BY cg.name, c.name"""
                 
    rows = ingredient_category_model.run_fetch(query)
    grouped_categories = {}
    for row in rows if rows else []:
        grouped_categories.setdefault(row['main_category_name'], []).append(row)
    return grouped_categories
