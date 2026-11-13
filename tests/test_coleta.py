import fcntl
from datetime import datetime

import coleta


def test_ultimo_resultado_sucesso(tmp_path):
    log = tmp_path / "coletor.log"
    log.write_text(
        "2026-11-13 08:00:00 INFO Coleta disparada (origem: cron)\n"
        "2026-11-13 08:00:20 ERROR Coleta abortada após 3 tentativas. Último erro: x\n"
        "2026-11-13 14:30:00 INFO Coleta disparada (origem: web)\n"
        "2026-11-13 14:30:25 INFO ✔ helpdesk.ticket.csv atualizado: 15910 chamados\n"
        "2026-11-13 14:30:25 INFO linha qualquer depois\n",
        encoding="utf-8",
    )
    r = coleta.ultimo_resultado(str(log))
    assert r["ok"] is True
    assert r["quando"] == datetime(2026, 11, 13, 14, 30, 25)
    assert r["mensagem"] == "helpdesk.ticket.csv atualizado: 15910 chamados"


def test_ultimo_resultado_falha(tmp_path):
    log = tmp_path / "coletor.log"
    log.write_text(
        "2026-11-13 14:30:25 INFO ✔ helpdesk.ticket.csv atualizado: 10 chamados\n"
        "2026-11-14 08:01:00 ERROR Coleta abortada após 3 tentativas. Último erro: Falha no login\n",
        encoding="utf-8",
    )
    r = coleta.ultimo_resultado(str(log))
    assert r["ok"] is False
    assert "Falha no login" in r["mensagem"]


def test_ultimo_resultado_sem_log(tmp_path):
    assert coleta.ultimo_resultado(str(tmp_path / "nao_existe.log")) is None


def test_coleta_em_andamento_detecta_lock(tmp_path, monkeypatch):
    lock_path = tmp_path / ".lock"
    monkeypatch.setattr(coleta, "LOCK_PATH", str(lock_path))
    assert coleta.coleta_em_andamento() is False  # nem existe

    with open(lock_path, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # simula coletor rodando
        assert coleta.coleta_em_andamento() is True
    assert coleta.coleta_em_andamento() is False  # coletor terminou


def test_disparar_coleta_recusa_se_ja_rodando(tmp_path, monkeypatch):
    lock_path = tmp_path / ".lock"
    monkeypatch.setattr(coleta, "LOCK_PATH", str(lock_path))
    with open(lock_path, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert coleta.disparar_coleta() is False
