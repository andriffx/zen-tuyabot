-- Replace only the shipped text. Keep templates edited in the dashboard.
UPDATE bot_messages SET text = '👋 Halo, {name}! Selamat datang di Zen Tuyabot.

Buka Akun Saya untuk melihat ID Telegram yang perlu dikirim ke Superadmin.'
WHERE key = 'start.public' AND text = '👋 Halo {name}!

🤖 *Bot Smart Home*
Role Anda: *Publik*

Pilih menu di bawah untuk mulai. Buka *Akun Saya* untuk melihat ID yang perlu didaftarkan Superadmin.';

UPDATE bot_messages SET text = '👋 Halo, {name}! Selamat datang di Zen Tuyabot.

Peran: {role}

Gunakan menu di bawah untuk mulai.'
WHERE key = 'start.greeting' AND text = '👋 Halo {name}!
🤖 *Bot Smart Home*
Role Anda: *{role}*

Pilih menu di bawah untuk mulai:';

UPDATE bot_messages SET text = '🪪 Akun Saya

Nama: {name}
ID Telegram: {uid}
Peran: {role}'
WHERE key = 'account.info' AND text = '🪪 *Informasi Akun Anda*
`User ID: {uid}`
Role: {role}';

UPDATE bot_messages SET text = '📖 Bantuan'
WHERE key = 'help.header' AND text = '📖 *Bantuan*';

UPDATE bot_messages SET text = 'Belum ada perangkat yang tersedia untuk akun Anda.'
WHERE key = 'help.none' AND text = 'Belum ada perangkat yang bisa Anda akses. Minta admin memberi akses.';

UPDATE bot_messages SET text = 'Perangkat'
WHERE key = 'help.text' AND text = 'Perintah: /status /devices /on <nama> /off <nama>';

UPDATE bot_messages SET text = '🪪 Akun Saya

ID Telegram: {uid}
Status: Belum mendapat akses

Kirim ID Telegram ini ke Superadmin untuk meminta akses.'
WHERE key = 'deny.public' AND text = '🚫 *Akses ditolak*
Anda belum memiliki akses.
`User ID: {uid}`

Hubungi superadmin untuk mendapatkan akses.';

UPDATE bot_messages SET text = '🔒 Akses terbatas

Peran Anda belum memiliki izin untuk {action}.'
WHERE key = 'deny.role' AND text = '⛔ *Akses ditolak*
Anda tidak memiliki izin untuk {action}.';
