ALTER TABLE telegram_users ADD COLUMN receive_notifications INTEGER NOT NULL DEFAULT 0
    CHECK (receive_notifications IN (0, 1));

UPDATE telegram_users SET receive_notifications = 1
WHERE role_id IN (SELECT id FROM roles WHERE slug = 'admin');
