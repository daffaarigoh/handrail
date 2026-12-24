#!/bin/sh
# Pasang kredensial dan workflow dari folder ini, lalu jalankan n8n.
# Dilewati jika tidak ada yang berubah sejak pemasangan terakhir.
set -e
mark=/home/node/.n8n/.handrail-setup
hash=$( (cat /setup/start.sh /setup/workflows/*.json; echo "$TELEGRAM_BOT_TOKEN|$TELEGRAM_API_URL|$ADMIN_TELEGRAM_ID|$INTERNAL_API_KEY") | sha256sum)

if [ "$(cat "$mark" 2>/dev/null)" != "$hash" ]; then
  tmp=$(mktemp -d)
  mkdir "$tmp/workflows"
  node - "$tmp" <<'JS'
const fs = require('fs');
const [tmp] = process.argv.slice(2);
const env = process.env;
fs.writeFileSync(`${tmp}/credentials.json`, JSON.stringify([
  { id: 'handrailBotCred01', name: 'Bot Telegram Handrail', type: 'telegramApi',
    data: { accessToken: env.TELEGRAM_BOT_TOKEN || 'belum-diisi', baseUrl: env.TELEGRAM_API_URL || 'https://api.telegram.org' } },
  { id: 'handrailApiCred01', name: 'API Handrail', type: 'httpHeaderAuth',
    data: { name: 'X-API-Key', value: env.INTERNAL_API_KEY } },
]));
const admin = /^\d+$/.test(env.ADMIN_TELEGRAM_ID || '') ? env.ADMIN_TELEGRAM_ID : '0';
for (const file of fs.readdirSync('/setup/workflows')) {
  const text = fs.readFileSync(`/setup/workflows/${file}`, 'utf8');
  fs.writeFileSync(`${tmp}/workflows/${file}`, text.replaceAll('__ADMIN_TELEGRAM_ID__', admin));
}
JS
  if [ ! -e "$mark" ]; then
    # Kunci enkripsi n8n baru dibuat saat pertama kali menyala, dan impor membutuhkannya.
    echo "Menyiapkan n8n untuk pertama kali ..."
    N8N_PORT=5999 n8n start &
    pid=$!
    until sh /setup/ready.sh 5999; do
      kill -0 $pid
      sleep 1
    done
    kill $pid
    wait $pid || true
  fi
  n8n import:credentials --input="$tmp/credentials.json"
  n8n import:workflow --separate --input="$tmp/workflows"
  n8n publish:workflow --id=handrailErrors001
  n8n publish:workflow --id=handrailTelegram1
  rm -rf "$tmp"
  echo "$hash" > "$mark"
fi
exec n8n start
