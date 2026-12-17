from datetime import datetime
from flask import abort
from menu_generator.database.tables import shopping_list_model, menu_model


def _is_member(list_id: int, user_id: int) -> bool:
    rows = shopping_list_model.run_query(
        "SELECT 1 FROM Shopping_list_shares WHERE shopping_list_id = %s AND user_id = %s",
        (list_id, user_id),
    )
    return bool(rows)


def has_valid_invite(list_id: int, token: str | None) -> bool:
    if not token:
        return False
    rows = shopping_list_model.run_query(
        "SELECT expires_at FROM Shopping_list_invites WHERE shopping_list_id = %s AND token = %s",
        (list_id, token),
    )
    return bool(rows) and rows[0]['expires_at'] >= datetime.utcnow()


def check_user_is_creator(shopping_list_model, list_id, current_user_id):
    '''check if user is creator of the list'''
    is_creator = shopping_list_model.run_query("SELECT * FROM Shopping_list WHERE id = %s AND user_id = %s", (list_id, current_user_id))
    return is_creator


def check_list_is_shared_with_user(shopping_list_model, list_id, current_user_id):
    '''check if list is shared already with the user'''
    is_shared = shopping_list_model.run_query("""
        SELECT sls.*
        FROM Shopping_list_shares sls
        JOIN Shopping_list_invites sli ON sls.invite_id = sli.id
        WHERE sli.shopping_list_id = %s AND sls.user_id = %s
    """, (list_id, current_user_id))
    return is_shared


def get_owned_menu(menu_id: int, user_id: int) -> dict:
    rows = menu_model.run_query(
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

    row = shopping_list_model.run_query(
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

# def get_accessible_list(list_id: int, user_id: int, *, owner_only: bool = False,
#                         invite_token: str | None = None) -> dict:
#     """Return the list row if this user may use it, otherwise abort with 404.

#     owner_only=True: only the creator (delete, create share link).
#     Otherwise: the creator, a member through Shopping_list_shares,
#     or someone holding a valid invite token.
#     """
#     rows = shopping_list_model.run_query(
#         "SELECT * FROM Shopping_list WHERE id = %s AND deleted_at IS NULL", (list_id,)
#     )
#     if not rows:
#         abort(404)
#     shopping = rows[0]

#     if shopping['user_id'] == user_id:
#         return shopping
#     if not owner_only and (_is_member(list_id, user_id) or has_valid_invite(list_id, invite_token)):
#         return shopping
#     abort(404)          # 404, not 403: don't reveal that the list exists