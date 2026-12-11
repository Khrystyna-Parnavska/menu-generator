CREATE TABLE `Translations`(
    `id` SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `language_id` SMALLINT UNSIGNED NOT NULL,
	`is_finished` BOOLEAN NOT NULL DEFAULT FALSE,
    `comments` TEXT NULL
);

ALTER TABLE
    `Translations` ADD CONSTRAINT `translations_language_id_foreign` FOREIGN KEY(`language_id`) REFERENCES `Languages`(`id`);
    
INSERT INTO Translations (language_id)
SELECT `id` 
FROM `Languages` 
WHERE `code`='it';