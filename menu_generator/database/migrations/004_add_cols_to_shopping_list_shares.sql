ALTER TABLE `Shopping_list_shares`
ADD COLUMN invite_id BIGINT UNSIGNED NULL,
ADD COLUMN unshared_at TIMESTAMP NULL DEFAULT NULL;

UPDATE `Shopping_list_shares` ss
JOIN `Shopping_list_invites` si ON si.shopping_list_id = ss.shopping_list_id
SET ss.invite_id = si.id;

ALTER TABLE `Shopping_list_shares`
  ADD CONSTRAINT `shopping_list_shares_invite_id_foreign`
  FOREIGN KEY (`invite_id`) REFERENCES `Shopping_list_invites`(`id`);