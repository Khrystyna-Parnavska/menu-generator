ALTER TABLE `Shopping_list_ingredients`
ADD COLUMN `user_id` BIGINT UNSIGNED NOT NULL;

ALTER TABLE `Shopping_list_ingredients`
ADD COLUMN
`created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;

ALTER TABLE
    `Shopping_list_ingredients` ADD CONSTRAINT `shopping_list_ingredients_user_id_foreign` FOREIGN KEY(`user_id`) REFERENCES `Users`(`id`);
