#!/usr/bin/env bash
# Executado pelo cron (08:00 e 14:30, seg–sex) e pelo botão "Atualizar do Odoo agora"
# do dashboard. Ver coletor_odoo.py e coletor_odoo.log.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
# Playwright procura o navegador em $HOME/.cache/ms-playwright; garante HOME mesmo
# quando chamado de um serviço com ambiente mínimo.
: "${HOME:=$(getent passwd "$(id -un)" | cut -d: -f6)}"
export HOME
exec ./env/bin/python coletor_odoo.py "$@"
