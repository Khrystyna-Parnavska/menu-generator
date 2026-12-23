from datetime import datetime
from flask import abort
from menu_generator.database.tables import shopping_list_model, menu_model, recipe_model, journal_model
from menu_generator.database.models import BaseModel
from menu_generator.services.utils import get_user_data_source_id


def _is_member(list_id: int, user_id: int) -> bool:
    rows = shopping_list_model.run_fetch(
        "SELECT 1 FROM Shopping_list_shares WHERE shopping_list_id = %s AND user_id = %s",
        (list_id, user_id),
    )
    return bool(rows)


def has_valid_invite(list_id: int, token: str | None) -> bool:
    if not token:
        return False
    rows = shopping_list_model.run_fetch(
        "SELECT expires_at FROM Shopping_list_invites WHERE shopping_list_id = %s AND token = %s",
        (list_id, token),
    )
    return bool(rows) and rows[0]['expires_at'] >= datetime.utcnow()


def check_user_is_creator(shopping_list_model, list_id, current_user_id):
    '''check if user is creator of the list'''
    is_creator = shopping_list_model.run_fetch("SELECT * FROM Shopping_list WHERE id = %s AND user_id = %s", (list_id, current_user_id))
    return is_creator


def check_list_is_shared_with_user(shopping_list_model, list_id, current_user_id):
    '''check if list is shared already with the user'''
    is_shared = shopping_list_model.run_fetch("""
        SELECT sls.*
        FROM Shopping_list_shares sls
        JOIN Shopping_list_invites sli ON sls.invite_id = sli.id
        WHERE sli.shopping_list_id = %s AND sls.user_id = %s
    """, (list_id, current_user_id))
    return is_shared


def get_owned_menu(menu_id: int, user_id: int) -> dict:
    rows = menu_model.run_fetch(
        "SELECT * FROM Menus WHERE id = %s AND user_id = %s AND deleted_at IS NULL",
        (menu_id, user_id),
    )
    if not rows:
        abort(404)
    return rows[0]


def get_accessible_list(shopping_list_model, list_id:int, user_id, owner_only: bool = False):
    """Return the list row if this user may use it, otherwise abort with 404.

#     owner_only=True: only the creator (delete, create share link).
#     Otherwise: the creator, a member through Shopping_list_shares,
#     or someone holding a valid invite token.
#     """
    is_member = check_list_is_shared_with_user(shopping_list_model, list_id, user_id)

    row = shopping_list_model.run_fetch(
         "SELECT * FROM Shopping_list WHERE id = %s AND deleted_at IS NULL", (list_id,)
     )
    if not row:
        abort(404)
    shopping = row[0]
    if shopping['user_id'] == user_id: # owner
        return shopping
    if not owner_only and is_member:
        return shopping
    abort(404)         

def get_accessible_recipe(recipe_id, user_id, owner_only: bool= False):
    ds_id = get_user_data_source_id()
    clause = "id = %s AND (source_id = %s OR created_by_user_id = %s OR created_by_user_id IS NULL)"
    rows = recipe_model.select_columns_with_where(cols=['id',],
                                                               where_clause=clause, where_values=(recipe_id, ds_id, user_id))
    if not rows:
        abort(404)
    recipe = rows[0]
    if owner_only and recipe['created_by_user_id'] != user_id:
        abort(404)
    return recipe

def accessible_journal(journal_id, user_id):
    journal_owner = journal_model.select_columns_with_where(cols=['id'], where_params={'id': journal_id, 'user_id': user_id})
    if not journal_owner:
        abort(404)
    journal = journal_owner[0]
    if journal['user_id'] == user_id: # owner
        return journal
    abort(404)