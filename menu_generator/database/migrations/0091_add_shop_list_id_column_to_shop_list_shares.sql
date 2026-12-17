ALTER TABLE `Shopping_list_shares`
ADD COLUMN `shopping_list_id` BIGINT UNSIGNED NULL;

UPDATE `Shopping_list_shares` sls
JOIN `Shopping_list_invites` sli ON sli.id = sls.invite_id
SET sls.shopping_list_id = sli.shopping_list_id;

DELETE FROM `Shopping_list_shares` 
WHERE `shopping_list_id` IS NULL;

ALTER TABLE `Shopping_list_shares`
MODIFY COLUMN `shopping_list_id` BIGINT UNSIGNED NOT NULL;

ALTER TABLE
    `Shopping_list_shares` ADD CONSTRAINT `shopping_list_shopping_list_id_foreign` FOREIGN KEY(`shopping_list_id`) REFERENCES `Shopping_list`(`id`);