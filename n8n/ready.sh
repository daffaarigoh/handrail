#!/bin/sh
# n8n menjawab 200 di semua halaman selama migrasi, dan 404 di halaman depan saat
# database siap tetapi aplikasinya belum. Jadi keduanya harus diperiksa.
wget -qO /dev/null "http://127.0.0.1:$1/healthz/readiness" 2>/dev/null &&
  wget -qO /dev/null "http://127.0.0.1:$1/" 2>/dev/null
