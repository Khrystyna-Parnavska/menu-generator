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