import secrets

from flask_login import login_required, current_user
from flask import Blueprint, flash, render_template, send_file, redirect, url_for, jsonify, abort, request
from datetime import datetime, timedelta
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from menu_generator.database.tables import units_model, \
                            ingredients_model, \
                            shopping_list_model, \
                            shopping_list_items_model, \
                            ingredient_categories_model, \
                            recipe_model, \
                            ingredients_categories_map, \
                            menu_model, \
                            users_model, \
                            languages_model
from menu_generator.services.utils import fetch_user_language, fetch_existing_translates, group_ingredient_categories
from menu_generator.services.time_utils import local_time_to_utc_range_now, utc_to_local_time, get_users_time_request
from menu_generator.services.emails import send_email
from menu_generator.services.shopping import consolidate_by_ingredient, group_by_category, get_or_create_ingredient
from menu_generator.services.permissions import check_list_is_shared_with_user, check_user_is_creator, get_accessible_list, get_owned_menu


TRANSLATIONS = fetch_existing_translates(languages_model)
TRANSLATIONS.append('name') # for english as original
ALLOWED_LANGS = TRANSLATIONS
bp = Blueprint('shopping_lists', __name__)


def _to_number(value, default):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number >= 0 else default  


@bp.route('/shopping-list', methods=['GET', 'POST'])
@bp.route('/shopping-lists/<int:shop_list_id>', methods=['GET', 'POST'])
@bp.route('/shopping-list/<int:menu_id>', methods=['GET', 'POST'])
@login_required
def shopping_list(menu_id=None, shop_list_id=None):
    # 1. Handle Timezone & Persistence
    user_id = current_user.id
    user = users_model.select_by_id(user_id)
    user_tz = request.form.get('user_timezone', user['timezone'] if isinstance(user, dict) else 'UTC')
    user_lang = fetch_user_language(user_id, users_model, languages_model)
    if user_lang not in ALLOWED_LANGS:
                    raise ValueError(f"Invalid language: {user_lang}")
    utc_start, utc_end, user_now = local_time_to_utc_range_now(user_tz, return_now=True)
    invite_str = request.args.get('invite_id') or ''
    invite_id = int(invite_str) if invite_str else None
    shopping_list_id = None

    # fetch the shopping list
    if not shop_list_id:
        if menu_id:
            get_owned_menu(menu_id, user_id)
            # 1. Check if list already exists for this menu today
            check = shopping_list_model.run_fetch(
                "SELECT id FROM Shopping_list WHERE menu_id = %s AND created_at BETWEEN %s AND %s AND user_id = %s AND deleted_at IS NULL LIMIT 1",
                (menu_id, utc_start, utc_end, user_id)
            )

            if check:
                # LIST EXISTS:
                shopping_list_id = check[0]['id']
                print(f"shop_lis_id value: {shopping_list} line 72")
            else:
                # NEW LIST: Create the header AND snapshot the ingredients ONCE.
                menu = menu_model.run_fetch("SELECT menu_date FROM Menus WHERE id = %s AND deleted_at IS NULL", (menu_id,))
                menu_date_row = menu[0] if isinstance(menu, list) else {}
                menu_date = menu_date_row['menu_date'] or datetime.utcnow()
                shopping_list_name = f"Shopping List for menu: {menu_date.strftime('%B %d, %Y')}"

                # Create the main list record
                shopping_list_id = shopping_list_model.run_insert(
                    "INSERT INTO Shopping_list (name, user_id, menu_id, is_menu) VALUES (%s, %s, %s, %s)",
                    (shopping_list_name, user_id, menu_id, 1)
                )
                print(f"shop_lis_id value: {shopping_list} line 82")
                select_items_query = """
                    SELECT
                        %s as shop_list_id,
                        ri.ingredient_id,
                        SUM(ri.measure) as measure,
                        u.name as units,
                        icm.category_id
                    FROM Recipes_ingredients ri
                    JOIN Menu_meals mm ON ri.recipe_id = mm.recipe_id
                    JOIN Units u ON ri.unit_id = u.id
                    LEFT JOIN Ingredients_categories_map icm ON ri.ingredient_id = icm.ingredient_id
                    WHERE mm.menu_id = %s AND mm.deleted_at IS NULL AND ri.deleted_at IS NULL
                    GROUP BY ri.ingredient_id, u.name, icm.category_id"""

                select_items = recipe_model.run_fetch(select_items_query, (shopping_list_id, menu_id))
                final_shop_list = consolidate_by_ingredient(select_items, units_model)
                
                snapshot_sql = """
                    INSERT INTO Shopping_list_ingredients (shop_list_id, ingredient_id, measure, units, category_id, user_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                """
                for item in final_shop_list:
                    shopping_list_items_model.run_insert(snapshot_sql, (shopping_list_id, item['ingredient_id'], item['measure'], item['units'], item['category_id'], user_id))

        else:
            # Handle creating a completely empty list
            shopping_list_name = f"My Shopping List - {user_now.strftime('%B %d, %Y')}"
            shopping_list_id = shopping_list_model.run_insert(
                "INSERT INTO Shopping_list (user_id, menu_id, name) VALUES (%s, NULL, %s)",
                (user_id, shopping_list_name)
            )

    else:
        get_accessible_list(shopping_list_model, shop_list_id, user_id)
        shopping_list_id = shop_list_id 
        print(f"shop_lis_id value: {shopping_list} line 121")

    # Handle Saving (POST)
    if request.method == 'POST':
        shop_list_name = request.form.get('shop_list_name', '').strip()
        if shop_list_name:
            shopping_list_model.run_write(
                "UPDATE Shopping_list SET name = %s WHERE id = %s", (shop_list_name, shopping_list_id))

        item_ids = request.form.getlist('item_ids[]')
        measures = request.form.getlist('item_measures[]')
        prices = request.form.getlist('item_prices[]')
        checked_values = request.form.getlist('item_checked[]')
        comments = request.form.getlist('item_comments[]')

        for i, raw_id in enumerate(item_ids):
            if not raw_id.isdigit():
                continue
            owned = shopping_list_items_model.run_fetch(
                "SELECT id FROM Shopping_list_ingredients "
                "WHERE id = %s AND shop_list_id = %s AND deleted_at IS NULL",
                (int(raw_id), shop_list_id))
            if not owned:
                continue
            shopping_list_items_model.update(int(raw_id), {
                'measure': _to_number(measures[i], 1),
                'price': _to_number(prices[i], 0.0),
                'if_checked': 1 if checked_values[i] == '1' else 0,
                'comment': comments[i].strip()[:250] or None,
            })
        print(shopping_list_id)
        return redirect(url_for('shopping_lists.shopping_list', shop_list_id=shopping_list_id, shop_list_name=shop_list_name))


    # --- GET Logic ---
    # 1. Fetch Items for the List
    db_query = f"""
        SELECT
            sli.id,
            COALESCE(i.{user_lang}, i.name, sli.item_name) as name,
            sli.comment,
            sli.measure, sli.units, sli.price, sli.if_checked,
            ic.name as category,
            sli.category_id,
            sli.ingredient_id
        FROM Shopping_list_ingredients sli
        LEFT JOIN Ingredients i ON sli.ingredient_id = i.id
        LEFT JOIN Ingredient_categories ic ON sli.category_id = ic.id
        WHERE sli.shop_list_id = %s AND sli.deleted_at IS NULL
        ORDER BY category, name
    """
    items = shopping_list_items_model.run_fetch(db_query, (shopping_list_id,))
    if items and isinstance(items, list):
        for item in items:
            print(item)

    shop_list = shopping_list_model.run_fetch("SELECT name FROM Shopping_list WHERE id = %s AND deleted_at IS NULL", (shopping_list_id,))
    shop_list = shop_list[0] or None
    shop_list_name = shop_list['name'] if shop_list else "My Shopping List"
    # 2. Fetch Data for Selects and Datalists
    # grouping categories for display
    grouped_categories = group_ingredient_categories(ingredient_categories_model)

    all_units = recipe_model.run_fetch("SELECT id, name FROM Units ORDER BY name")


    # TODO refactor, overcomplecated logic, since idealy user_lang should not be 'name'
    # Full list of ingredients for the datalist search
    if user_lang != 'name':
        name = f"COALESCE({user_lang}, name) as name"
    else:
        name = 'name'
    all_ingredients = ingredients_model.run_fetch(f"""SELECT id,
                                                        {name}
                                                        FROM Ingredients 
                                                        WHERE deleted_at IS NULL 
                                                        ORDER BY name ASC""")
        

    # Map for Javascript Auto-Select (Name -> Category ID)
    raw_ing_data = recipe_model.run_fetch(f"""
        SELECT COALESCE(LOWER({user_lang}), LOWER(i.name)) as name, 
        icm.category_id
        FROM Ingredients i
        JOIN Ingredients_categories_map icm ON i.id = icm.ingredient_id
    """)
    if raw_ing_data and isinstance(raw_ing_data, list):
        ing_category_map = {row['name']: row['category_id'] for row in raw_ing_data if isinstance(row, dict)}

    return render_template('shopping_list.html',
                           grouped_items=group_by_category(items),
                           menu_id=menu_id,
                           all_ingredients=all_ingredients,
                           grouped_categories=grouped_categories,
                           all_units=all_units,
                           ing_map=ing_category_map,
                           shop_list_id=shopping_list_id,
                           shop_list_name=shop_list_name,
                           invite_id=invite_id,)

@bp.route('/shopping-lists/<int:list_id>/items', methods=['POST'])
@login_required
def add_list_item(list_id):

    user_id = current_user.id
    get_accessible_list(shopping_list_model, list_id, user_id)       

    payload = request.get_json(silent=True) or {}
    name = (payload.get('name') or '').strip()
    units = payload.get('units') or'pcs'
    try:
        category_id = payload.get('category_id')
    except (TypeError, ValueError):
        category_id = None

    if not name or not category_id:
        return jsonify({'error': 'Name and category are required.'}), 400
    if not ingredient_categories_model.run_fetch(
            "SELECT id FROM Ingredient_categories WHERE id = %s", (category_id,)):
        return jsonify({'error': 'Unknown category.'}), 400

    user_lang = fetch_user_language(user_id, users_model, languages_model)
    ingredient = get_or_create_ingredient(name, 
                                          category_id, 
                                          user_id, 
                                          user_lang, 
                                          ALLOWED_LANGS,
                                          users_model,
                                          languages_model,
                                          ingredients_model,
                                          ingredients_categories_map)

    item = {
        'shop_list_id': list_id,
        'ingredient_id': ingredient['id'],
        'category_id': category_id,
        'measure': _to_number(payload.get('measure'), 1),
        'units' : units,
        'price': _to_number(payload.get('price'), 0.0),
        'if_checked': 0,
        'comment': (payload.get('comment') or '').strip()[:250] or None,
        'user_id': user_id,
    }
    item_id = shopping_list_items_model.insert(item, fast=True)
    if not item_id:
        return jsonify({'error': 'Could not save the item.'}), 500

    return jsonify({
        'id': item_id,
        'ingredient_id': ingredient['id'],
        'name': ingredient['name'],
        'category_id': category_id,
        'measure': item['measure'],
        'price': item['price'],
        'comment': item['comment'],
    }), 201

@bp.route("/shopping-items/<int:item_id>/delete", methods=["POST"])
def delete_shopping_item(item_id):
    try:
        shopping_list_items_model.update(item_id, {'deleted_at':datetime.utcnow()})
    except Exception as ex:
        flash(f'Error while removing item:{ex}', 'error')
        return {"ok": False}, 404
    return {"ok": True}

@bp.route('/merge_menus_to_shopping_list', methods=['POST', 'GET'])
@login_required
def merge_menus_to_shopping_list():
    # Use getlist to pick up multiple checked boxes
    user_id = current_user.id
    selected_ids = request.form.getlist('menu_ids')
    selected_ids = [int(id) for id in selected_ids]
    for menu_id in selected_ids:
        get_owned_menu(menu_id, user_id)

    user_now =  get_users_time_request(user_id, request.form)

    date_range = []
    if not selected_ids:
        flash("Please select at least one menu.", "error")
        return redirect(url_for('shopping_lists.manage_shopping_lists'))

    if len(selected_ids) == 1:
        menu= menu_model.run_fetch("SELECT menu_date FROM Menus WHERE id = %s AND deleted_at IS NULL", (selected_ids[0],))
        menu = menu[0] if menu else None
        menu_date = menu['menu_date'] if menu else datetime.utcnow()
        shopping_list_name =  f" Shopping List - {menu_date.strftime('%B %d, %Y')}"
    else:
        for id in [selected_ids[0], selected_ids[-1]]:
            date = menu_model.run_fetch("SELECT menu_date FROM Menus WHERE id = %s AND deleted_at IS NULL", (id,))
            date_range.append(date[0]['menu_date'] if date else user_now)
        shopping_list_name = f"Merged Shopping List - {date_range[0].strftime('%B %d')} to {date_range[-1].strftime('%B %d')}"
    shopping_list_id =shopping_list_model.insert({
        'user_id': user_id,
        'name': shopping_list_name,
        'menu_id': selected_ids[0] if len(selected_ids) == 1 else None
    })
    selected_ids_tuple = tuple(selected_ids)
    placeholders = ','.join(['%s'] * len(selected_ids_tuple))
    snapshot_sql = F"""
                    INSERT INTO Shopping_list_ingredients (shop_list_id, ingredient_id, measure, units, category_id)
                    SELECT
                        %s as shop_list_id,
                        ri.ingredient_id,
                        SUM(ri.measure) as measure,
                        u.name as units,
                        icm.category_id
                    FROM Recipes_ingredients ri
                    JOIN Menu_meals mm ON ri.recipe_id = mm.recipe_id
                    JOIN Units u ON ri.unit_id = u.id
                    LEFT JOIN Ingredients_categories_map icm ON ri.ingredient_id = icm.ingredient_id
                    WHERE mm.menu_id IN ({placeholders}) AND ri.deleted_at IS NULL AND mm.deleted_at IS NULL
                    GROUP BY ri.ingredient_id, u.name, icm.category_id
                """
    params = tuple([shopping_list_id] + list(selected_ids_tuple))

    shopping_list_items_model.run_insert(snapshot_sql, params)

    flash(f"Successfully merged {len(selected_ids)} menus into your shopping list!", "success")

    return redirect(url_for('shopping_list', shop_list_id=shopping_list_id))

@bp.route('/shopping-list-delete/<int:shop_list_id>')
@login_required
def delete_shopping_list(shop_list_id):
    get_accessible_list(shopping_list_model, shop_list_id, current_user.id, owner_only=True)

    where_params = {'shop_list_id': shop_list_id}
    shopping_list_items_model.update_with_where({'deleted_at': datetime.utcnow()}, where_params=where_params)
    shopping_list_model.update(shop_list_id, {'deleted_at': datetime.utcnow()})
    return redirect(url_for('shopping_lists.manage_shopping_lists'))


@bp.route('/manage-shopping-lists', methods=['GET', 'POST'])
@login_required
def manage_shopping_lists():
    user_id = current_user.id
    user_now = get_users_time_request(user_id, request.form)
    shopping_lists = shopping_list_model.run_fetch("SELECT *, DATE(created_at) as date_created FROM Shopping_list WHERE user_id = %s AND deleted_at IS NULL ORDER BY date_created DESC", 
                                                   (current_user.id,))
    if isinstance(shopping_lists, list):
        for sh_list in shopping_lists:
            user = users_model.select_by_id(user_id)
            user_tz = user.get('timezone') if user else None
            sh_list['date_created'] = utc_to_local_time(sh_list['created_at'], user_tz).strftime("%B %d, %Y")

            query = """SELECT COUNT(*) as count                                  
                        FROM Shopping_list_shares ss 
                        JOIN Shopping_list_invites si ON si.id = ss.invite_id
                        WHERE si.shopping_list_id = %s AND unshared_at IS NULL"""
            
            count = shopping_list_model.run_fetch(query, (sh_list['id'],))

            sh_list['shared_times'] = count[0]['count'] if count else 0
    else:        
        shopping_lists = []

    shared_lists = shopping_list_model.run_fetch("""
        SELECT sl.id, 
                sli.id as invite_id, 
                sl.name as name, 
                u.user_name as owner_name, 
                sls.shared_at as shared_at
        FROM Shopping_list_shares sls
        JOIN Shopping_list_invites sli ON sls.invite_id = sli.id
        JOIN Shopping_list sl ON sli.shopping_list_id = sl.id
        JOIN Users u ON sl.user_id = u.id
        WHERE sls.user_id = %s AND sl.deleted_at IS NULL AND sls.unshared_at IS NULL
    """, (current_user.id,))

    if isinstance(shared_lists, list):
        for sh_list in shared_lists:
            sh_list['shared_at'] = local_time_to_utc_range_now(user_tz, sh_list['shared_at'])[2].strftime("%B %d, %Y")
    else:
        shared_lists = []

    menus = menu_model.run_fetch("SELECT id, menu_date FROM Menus WHERE user_id = %s AND menu_date >= %s AND deleted_at IS NULL", (current_user.id, user_now.date(),))

    return render_template('manage_shopping_lists.html', 
                           shopping_lists=shopping_lists, 
                           shared_lists=shared_lists, 
                           menus=menus)


@bp.route('/shopping-list/<int:shop_list_id>/delete_shared_list', methods=['POST'])
@login_required
def delete_shared_list(shop_list_id:int):
    user_id = current_user.id
    get_accessible_list(shopping_list_model, shop_list_id, user_id)
    shopping_list_model.run_write(
    """
    UPDATE Shopping_list_shares 
    SET unshared_at = %s
    WHERE shopping_list_id = %s
      AND user_id = %s
      AND unshared_at IS NULL
    """,
    (datetime.utcnow(), shop_list_id, user_id),)    
    return redirect(url_for('shopping_lists.manage_shopping_lists'))


@bp.route('/shopping-list/<int:list_id>/share-link', methods=['POST'])
@login_required
def create_share_link(list_id):
    user_id = current_user.id
    get_accessible_list(shopping_list_model, list_id, user_id)

    token = secrets.token_urlsafe(24)
    expires_at = datetime.utcnow() + timedelta(hours=24)

    recipe_model.run_insert(
        "INSERT INTO Shopping_list_invites (shopping_list_id, token, created_by, expires_at) VALUES (%s, %s, %s, %s)",
        (list_id, token, user_id, expires_at))
    share_url = url_for('join_shopping_list', token=token, _external=True)
    return jsonify({"share_url": share_url})


@bp.route('/shopping-list/<int:list_id>/send-to-user', methods=['POST'])
@login_required
def send_to_user(list_id):
    # check if user is creator of the list
    get_accessible_list(shopping_list_model, list_id, current_user.id)

    user_name_to_send = request.form.get('user_name')

    user_to_send = users_model.run_fetch("SELECT id, email FROM Users WHERE user_name = %s", (user_name_to_send,))
    if not user_to_send:
        flash(f"User '{user_name_to_send}' not found.", "error")
        return redirect(url_for('shopping_list', shop_list_id=list_id))
    
    user_to_send = user_to_send[0]['email']

    token = secrets.token_urlsafe(24)
    expires_at = datetime.utcnow() + timedelta(hours=24)

    recipe_model.run_insert(
            "INSERT INTO Shopping_list_invites (shopping_list_id, token, created_by, expires_at) VALUES (%s, %s, %s, %s)",
            (list_id, token, current_user.id, expires_at))

    link = url_for('shopping_lists.join_shopping_list', token=token, _external=True)
    msg = f"You have been invited to a shared shopping list. Click the link to join: {link}"
    send_email(user_to_send, "Shared Shopping List Invitation", msg)

    flash(f"Invitation sent to {user_name_to_send}.", "success")

    return redirect(url_for('shopping_lists.shopping_list', shop_list_id=list_id))


@bp.route('/shopping-list/join/<token>')
@login_required
def join_shopping_list(token):
    invite = recipe_model.run_fetch(
        "SELECT * FROM Shopping_list_invites WHERE token = %s", (token,)
    )
    if not invite:
        abort(404)
    invite = invite[0]

    if invite['expires_at'] < datetime.utcnow():
        abort(410)  # gone/expired

    if invite['created_by'] == current_user.id:
        flash("Can't join your own list", "error")
        return render_template('manage_shopping_lists.html')
    
    is_member = check_list_is_shared_with_user(shopping_list_model, invite['shopping_list_id'], current_user.id)
    if is_member:
        flash("Already a member", "error")
        return render_template('manage_shopping_lists.html')
        
    return redirect(url_for('shopping_lists.shopping_list', shop_list_id=invite['shopping_list_id'], invite_id=invite['id']))

@bp.route("/shopping-lists/<int:shopping_list_id>/invites/save", methods=["POST"])
@login_required
def save_shared_list(shopping_list_id):
    user_id = current_user.id
    # Check if the user already has access
    get_accessible_list(shopping_list_model, shopping_list_id, user_id)
    invite_id_row = shopping_list_model.run_fetch("""SELECT id FROM Shopping_list_invites
                                                 WHERE shopping_list_id = %s AND expires_at < %s
                                                 LIMIT 1""", (shopping_list_id, datetime.utcnow()))
    if not invite_id_row:
        flash('Error saving share. Share link might be expired', 'error')
        render_template('manage_shopping_lists.html')

    invite_id = invite_id_row[0]['id']
    shopping_list_model.run_insert(
                "INSERT INTO Shopping_list_shares (user_id, invite_id, shop_list_id) VALUES (%s, %s %s)",
                (user_id, invite_id, shopping_list_id)
    )
    flash('Shopping list saved to your account.', 'success')
    return redirect(url_for('shopping_lists.shopping_list', shop_list_id=shopping_list_id))


@bp.route('/shopping-lists/<int:shop_list_id>/pdf')
@login_required
def save_pdf(shop_list_id):
    # 1. Verify the user has access (owner OR shared collaborator)
    list_row = shopping_list_model.run_fetch(
        "SELECT * FROM Shopping_list WHERE id = %s AND deleted_at IS NULL", (shop_list_id,)
    )
    if not list_row:
        abort(404)
    list_row = list_row[0]

    is_owner = list_row['user_id'] == current_user.id
    is_shared = shopping_list_model.run_fetch(
                "SELECT 1 FROM Shopping_list_shares WHERE shopping_list_id = %s AND user_id = %s AND unshared_at IS NULL",
        (shop_list_id, current_user.id)
    )
    if not is_owner and not is_shared:
        abort(403)

    # 2. Fetch items (same query pattern as the GET view)
    db_query = """
        SELECT
            COALESCE(i.name, sli.item_name) as name,
            sli.measure, sli.units, sli.price, sli.if_checked,
            ic.name as category,
            sli.category_id
        FROM Shopping_list_ingredients sli
        LEFT JOIN Ingredients i ON sli.ingredient_id = i.id
        LEFT JOIN Ingredient_categories ic ON sli.category_id = ic.id
        WHERE sli.shop_list_id = %s AND sli.deleted_at IS NULL
        ORDER BY category, name
    """
    items = shopping_list_items_model.run_fetch(db_query, (shop_list_id,))
    grouped_items = group_by_category(items)
    list_name = list_row['name'] or "My Shopping List"

    # 3. Build the PDF in memory
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=letter,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('ListTitle', parent=styles['Title'], fontSize=20, spaceAfter=6)
    category_style = ParagraphStyle('Category', parent=styles['Heading2'], spaceBefore=16, spaceAfter=6,
                                     textColor=colors.HexColor('#7b2ff7'))

    story = [Paragraph(list_name, title_style), Spacer(1, 12)]

    for category, cat_items in grouped_items.items():
        story.append(Paragraph(category or "Other", category_style))

        table_data = [["", "Item", "Qty", "Unit", "Price"]]
        for item in cat_items:
            checkbox = "[x]" if item['if_checked'] else "[ ]"
            table_data.append([
                checkbox,
                item['name'],
                str(item['measure']) if item['measure'] not in (None, '') else '',
                item['units'] or '',
                f"${item['price']:.2f}" if item['price'] is not None else ""
            ])

        table = Table(table_data, colWidths=[0.4 * inch, 3.6 * inch, 0.8 * inch, 1 * inch, 0.8 * inch])
        table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
            ('LINEBELOW', (0, 0), (-1, 0), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ('TOPPADDING', (0, 1), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
        ]))
        story.append(table)

    doc.build(story)
    buffer.seek(0)

    safe_name = "".join(c if c.isalnum() or c in " -_" else "" for c in list_name).strip() or "shopping-list"
    return send_file(
        buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f"{safe_name}.pdf"
    )