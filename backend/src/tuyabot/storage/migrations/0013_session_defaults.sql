UPDATE app_settings
SET value = '168', updated_at = datetime('now', 'localtime')
WHERE key = 'security.session_ttl_hours' AND value = '12' AND updated_by IS NULL;

UPDATE app_settings
SET value = '0', updated_at = datetime('now', 'localtime')
WHERE key = 'security.session_idle_minutes' AND value = '60' AND updated_by IS NULL;
