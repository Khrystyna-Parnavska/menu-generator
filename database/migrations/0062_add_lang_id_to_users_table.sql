ALTER TABLE `Users`
ADD COLUMN `language_id` SMALLINT UNSIGNED NULL;

UPDATE `Users`
SET language_id = (SELECT id FROM `Languages` WHERE `name` = 'English');

ALTER TABLE `Users`
ADD CONSTRAINT `users_language_id_foreign_key` FOREIGN KEY (`language_id`) REFERENCES `Languages`(`id`);