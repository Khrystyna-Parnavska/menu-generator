ALTER TABLE `Ingredient_categories`
ADD COLUMN `is_food` BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE `Ingredient_categories`
SET `is_food` = FALSE
WHERE id = 1103 AND group_id IN (12, 13, 14);