UPDATE `Shopping_list_ingredients` sli
JOIN `Shopping_list` sl ON sli.shop_list_id = sl.id
SET sli.user_id = sl.user_id;

ALTER TABLE
    `Shopping_list_ingredients` ADD CONSTRAINT `shopping_list_ingredients_user_id_foreign` FOREIGN KEY(`user_id`) REFERENCES `Users`(`id`);
