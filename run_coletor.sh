#!/usr/bin/env bash
# Executado pelo cron (08:00 e 14:30). Ver coletor_odoo.py e coletor_odoo.log.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec ./env/bin/python coletor_odoo.py "$@"
