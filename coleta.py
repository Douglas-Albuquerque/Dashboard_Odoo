"""Controle da coleta no Odoo a partir do dashboard: disparo manual e status.

Módulo leve (não importa Playwright). A coleta em si roda em `coletor_odoo.py`,
num processo separado, para não travar a tela do Streamlit.
"""

import fcntl
import os
import re
import subprocess
import threading
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(BASE_DIR, "coletor_odoo.log")
LOCK_PATH = os.path.join(BASE_DIR, ".coletor_odoo.lock")
SCRIPT_COLETA = os.path.join(BASE_DIR, "run_coletor.sh")
LOG_DISPARO = os.path.join(BASE_DIR, "coletor_cron.log")

_LINHA_LOG = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (\w+) (.*)$")

# Intervalo mínimo entre duas coletas (de qualquer origem): cada coleta abre uma
# sessão no Odoo e exporta a base inteira.
INTERVALO_MINIMO_S = 10 * 60


def _ultimas_linhas(log_path=None, n=300):
    log_path = log_path or LOG_PATH  # lido na chamada (os testes trocam LOG_PATH)
    if not os.path.exists(log_path):
        return []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        return f.readlines()[-n:]


def _eventos_log(log_path):
    """(quando, mensagem) das linhas do log, da mais recente para a mais antiga."""
    for linha in reversed(_ultimas_linhas(log_path)):
        m = _LINHA_LOG.match(linha.strip())
        if m:
            quando, _nivel, msg = m.groups()
            yield datetime.strptime(quando, "%Y-%m-%d %H:%M:%S"), msg


def ultima_disparada(log_path=None):
    """Quando a última coleta (cron, web ou manual) começou, ou None."""
    for quando, msg in _eventos_log(log_path):
        if msg.startswith("Coleta disparada"):
            return quando
    return None


def segundos_para_liberar(agora=None, log_path=None):
    """Quanto falta para o intervalo mínimo entre coletas acabar (0 = liberado)."""
    ultima = ultima_disparada(log_path)
    if ultima is None:
        return 0
    decorrido = ((agora or datetime.now()) - ultima).total_seconds()
    return max(0, int(INTERVALO_MINIMO_S - decorrido))


def origem_web(usuario):
    """Texto de origem para o log: 'web:<usuário>' (só caracteres seguros)."""
    limpo = re.sub(r"[^\w.@-]", "", usuario or "")[:64]
    return f"web:{limpo}" if limpo else "web"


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
    """Inicia a coleta em segundo plano.

    Retorna (True, None) se disparou, ou (False, motivo) se já há uma rodando ou
    se o intervalo mínimo desde a última coleta ainda não passou.

    Executa o script direto (sem shell) numa sessão própria (`start_new_session`),
    para não receber sinais da sessão do Streamlit. Uma thread daemon espera o
    processo terminar, para ele não virar zumbi.
    """
    if coleta_em_andamento():
        return False, "Já existe uma coleta em andamento."
    falta = segundos_para_liberar()
    if falta:
        return False, f"Aguarde {falta // 60 + 1} min: houve uma coleta há pouco."
    with open(LOG_DISPARO, "ab") as saida:
        processo = subprocess.Popen(
            [SCRIPT_COLETA, "--origem", origem],
            cwd=BASE_DIR,
            stdin=subprocess.DEVNULL,
            stdout=saida,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    threading.Thread(target=processo.wait, daemon=True).start()
    return True, None


def ultimo_resultado(log_path=None):
    """Último desfecho registrado no log: dict(quando, ok, mensagem) ou None."""
    for quando, msg in _eventos_log(log_path):
        if msg.startswith("✔"):
            ok = True
        elif msg.startswith("Coleta abortada"):
            ok = False
        else:
            continue
        return {"quando": quando, "ok": ok, "mensagem": msg.lstrip("✔ ").strip()}
    return None
