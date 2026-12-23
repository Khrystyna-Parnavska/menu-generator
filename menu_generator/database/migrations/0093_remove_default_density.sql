ALTER TABLE `Ingredients`
MODIFY COLUMN `density` DECIMAL(6,4) NULL DEFAULT NULL;

UPDATE `Ingredients`
SET `density` = NULL
WHERE `source_id` != 2;