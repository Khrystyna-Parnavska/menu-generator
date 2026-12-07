UPDATE `Shopping_list_ingredients` sli
JOIN `Shopping_list` sl ON sli.shop_list_id = sl.id
SET sli.user_id = sl.user_id;