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
        assert coleta.disparar_coleta() == (False, "Já existe uma coleta em andamento.")


def test_disparar_coleta_sem_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(coleta, "LOCK_PATH", str(tmp_path / ".lock"))
    monkeypatch.setattr(coleta, "LOG_DISPARO", str(tmp_path / "cron.log"))
    monkeypatch.setattr(coleta, "LOG_PATH", str(tmp_path / "nao_existe.log"))
    chamadas = []

    class PopenFalso:
        def __init__(self, args, **kwargs):
            chamadas.append((args, kwargs))

        def wait(self):
            return 0

    monkeypatch.setattr(coleta.subprocess, "Popen", PopenFalso)
    assert coleta.disparar_coleta(origem="web; rm -rf /") == (True, None)
    args, kwargs = chamadas[0]
    # origem vai como argumento literal, nunca interpretada por shell
    assert args == [coleta.SCRIPT_COLETA, "--origem", "web; rm -rf /"]
    assert not kwargs.get("shell") and kwargs["start_new_session"] is True


LOG_DISPARADA = (
    "2026-11-13 14:30:00 INFO Coleta disparada (origem: cron)\n"
    "2026-11-13 14:30:25 INFO ✔ helpdesk.ticket.csv atualizado: 10 chamados\n"
)


def test_segundos_para_liberar(tmp_path):
    log = tmp_path / "coletor.log"
    log.write_text(LOG_DISPARADA, encoding="utf-8")
    assert coleta.ultima_disparada(str(log)) == datetime(2026, 11, 13, 14, 30, 0)
    quatro_min = datetime(2026, 11, 13, 14, 34, 0)
    assert coleta.segundos_para_liberar(quatro_min, str(log)) == 6 * 60
    assert coleta.segundos_para_liberar(datetime(2026, 11, 13, 14, 41), str(log)) == 0
    assert coleta.segundos_para_liberar(quatro_min, str(tmp_path / "x.log")) == 0


def test_disparar_coleta_respeita_intervalo(tmp_path, monkeypatch):
    log = tmp_path / "coletor.log"
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log.write_text(f"{agora} INFO Coleta disparada (origem: cron)\n", encoding="utf-8")
    monkeypatch.setattr(coleta, "LOCK_PATH", str(tmp_path / ".lock"))
    monkeypatch.setattr(coleta, "LOG_PATH", str(log))
    monkeypatch.setattr(coleta.subprocess, "Popen", lambda *a, **k: 1 / 0)  # não pode rodar
    ok, motivo = coleta.disparar_coleta()
    assert ok is False and "Aguarde 10 min" in motivo


def test_origem_web_so_caracteres_seguros():
    assert coleta.origem_web("joao.silva") == "web:joao.silva"
    assert coleta.origem_web("x\n2026-01-01 INFO ✔ falso") == "web:x2026-01-01INFOfalso"
    assert coleta.origem_web(None) == "web"
