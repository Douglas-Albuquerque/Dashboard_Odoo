"""Controle da coleta no Odoo a partir do dashboard: disparo manual e status.

Módulo leve (não importa Playwright). A coleta em si roda em `coletor_odoo.py`,
num processo separado, para não travar a tela do Streamlit.
"""

import fcntl
import os
import re
import subprocess
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(BASE_DIR, "coletor_odoo.log")
LOCK_PATH = os.path.join(BASE_DIR, ".coletor_odoo.lock")
SCRIPT_COLETA = os.path.join(BASE_DIR, "run_coletor.sh")
LOG_DISPARO = os.path.join(BASE_DIR, "coletor_cron.log")

_LINHA_LOG = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (\w+) (.*)$")


def coleta_em_andamento():
    """True se algum coletor_odoo.py está segurando o lock agora."""
    if not os.path.exists(LOCK_PATH):
        return False
    with open(LOCK_PATH, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(lock, fcntl.LOCK_UN)
        return False


def disparar_coleta(origem="web"):
    """Inicia a coleta em segundo plano. Retorna False se já houver uma rodando.

    Usa `setsid` + `&` para o processo ficar independente do Streamlit (não vira
    zumbi nem morre se a sessão do navegador fechar).
    """
    if coleta_em_andamento():
        return False
    comando = (
        f"setsid '{SCRIPT_COLETA}' --origem '{origem}' "
        f">> '{LOG_DISPARO}' 2>&1 < /dev/null &"
    )
    subprocess.run(["bash", "-c", comando], cwd=BASE_DIR, check=True)
    return True


def ultimo_resultado(log_path=LOG_PATH):
    """Último desfecho registrado no log: dict(quando, ok, mensagem) ou None."""
    if not os.path.exists(log_path):
        return None
    with open(log_path, encoding="utf-8", errors="replace") as f:
        linhas = f.readlines()[-300:]
    for linha in reversed(linhas):
        m = _LINHA_LOG.match(linha.strip())
        if not m:
            continue
        quando, _nivel, msg = m.groups()
        if msg.startswith("✔"):
            ok = True
        elif msg.startswith("Coleta abortada"):
            ok = False
        else:
            continue
        return {
            "quando": datetime.strptime(quando, "%Y-%m-%d %H:%M:%S"),
            "ok": ok,
            "mensagem": msg.lstrip("✔ ").strip(),
        }
    return None
