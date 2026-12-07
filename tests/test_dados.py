from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

import dados

ts = pd.Timestamp


# ===== horas_uteis_entre (seg–sex, 08h–17h) =====
# 2026-11-09 é segunda-feira
@pytest.mark.parametrize(
    "inicio, fim, esperado",
    [
        ("2026-11-09 09:00", "2026-11-09 12:30", 3.5),  # mesmo dia
        ("2026-11-09 06:00", "2026-11-09 10:00", 2.0),  # começa antes do expediente
        ("2026-11-09 15:00", "2026-11-09 20:00", 2.0),  # termina depois do expediente
        ("2026-11-09 16:00", "2026-11-10 09:00", 2.0),  # vira o dia
        ("2026-11-09 08:00", "2026-11-11 17:00", 27.0),  # 3 dias cheios
        ("2026-11-13 16:00", "2026-11-16 09:00", 2.0),  # sexta -> segunda
        ("2026-11-14 10:00", "2026-11-15 10:00", 0.0),  # só fim de semana
        ("2026-11-09 18:00", "2026-11-09 19:00", 0.0),  # fora do expediente
        ("2026-11-09 12:00", "2026-11-09 10:00", 0.0),  # fim antes do início
        ("2026-11-13 10:00", "2026-11-16 07:00", 7.0),  # termina seg antes das 08h
        ("2026-11-13 18:00", "2026-11-16 10:00", 2.0),  # abre sex após as 17h
        ("2026-11-14 10:00", "2026-11-16 10:00", 2.0),  # abre no sábado
        ("2026-11-13 10:00", "2026-11-15 10:00", 7.0),  # termina no domingo
        ("2026-11-09 08:00", "2026-11-23 08:00", 90.0),  # duas semanas
    ],
)
def test_horas_uteis_entre(inicio, fim, esperado):
    assert dados.horas_uteis_entre(ts(inicio), ts(fim)) == pytest.approx(esperado)


def test_horas_uteis_com_data_ausente():
    assert np.isnan(dados.horas_uteis_entre(pd.NaT, ts("2026-11-09 10:00")))
    assert np.isnan(dados.horas_uteis_entre(ts("2026-11-09 10:00"), pd.NaT))


def _horas_uteis_forca_bruta(inicio, fim):
    """Conta, de 15 em 15 min, os intervalos dentro do expediente de dias úteis."""
    passos = pd.date_range(inicio, fim, freq="15min", inclusive="left")
    dentro = (passos.weekday < 5) & (passos.hour >= 8) & (passos.hour < 17)
    return dentro.sum() / 4


def test_horas_uteis_confere_com_forca_bruta():
    rng = np.random.default_rng(42)
    base = ts("2026-11-01")
    quartos = rng.integers(0, 4 * 24 * 21, size=(300, 2))  # 3 semanas, 15 min
    inicios = [base + pd.Timedelta(minutes=15 * int(a)) for a, _ in quartos]
    fins = [base + pd.Timedelta(minutes=15 * int(b)) for _, b in quartos]
    calculado = dados.horas_uteis_serie(inicios, fins)
    esperado = [_horas_uteis_forca_bruta(i, f) for i, f in zip(inicios, fins)]
    assert calculado == pytest.approx(esperado)


# ===== SLA =====
def test_classificar_sla():
    r = dados.classificar_sla(
        ["CONCLUÍDO", "CONCLUÍDO", "CANCELADO", "EM ATENDIMENTO", "EM ATENDIMENTO"],
        [ts("2026-11-09 10:00"), ts("2026-11-09 11:00"), ts("2026-11-09 11:00"),
         ts("2026-11-09 08:00"), ts("2026-11-09 08:00")],
        [ts("2026-11-09 10:00"), ts("2026-11-09 10:00"), pd.NaT,
         ts("2026-11-09 10:00"), pd.NaT],
    )
    # Chamado em aberto não é julgado: a última mudança de estágio não é o encerramento
    assert r.tolist() == ["Sim", "Não", "Sem SLA", "Em aberto", "Sem SLA"]


# ===== Período padrão =====
def test_periodo_padrao_mes_corrente():
    assert dados.periodo_padrao(
        date(2026, 1, 1), date(2026, 12, 31), hoje=datetime(2026, 11, 13)
    ) == (date(2026, 11, 1), date(2026, 11, 30))


def test_periodo_padrao_dezembro():
    assert dados.periodo_padrao(
        date(2026, 1, 1), date(2027, 1, 31), hoje=datetime(2026, 12, 5)
    ) == (date(2026, 12, 1), date(2026, 12, 31))


def test_periodo_padrao_limitado_ao_csv():
    assert dados.periodo_padrao(
        date(2026, 1, 1), date(2026, 11, 10), hoje=datetime(2026, 11, 13)
    ) == (date(2026, 11, 1), date(2026, 11, 10))


def test_periodo_padrao_sem_dados_no_mes():
    # CSV termina antes do mês corrente: usa o intervalo inteiro
    assert dados.periodo_padrao(
        date(2026, 1, 1), date(2026, 6, 30), hoje=datetime(2026, 11, 13)
    ) == (date(2026, 1, 1), date(2026, 6, 30))


# ===== Filtros e KPIs =====
@pytest.fixture
def df():
    return dados.preparar_dados(
        pd.DataFrame(
            {
                "Criado em": ["2026-11-09 09:00", "2026-11-10 09:00", "2026-10-01 09:00", "2026-11-11 09:00"],
                "Última Atualização de Estágio": ["2026-11-09 12:00", "2026-11-12 09:00", "2026-10-01 10:00", "2026-11-11 10:00"],
                "SLA Deadline": ["2026-11-10 00:00", "2026-11-11 00:00", None, "2026-11-12 00:00"],
                "Estágio": ["CONCLUÍDO", "CONCLUÍDO", "CANCELADO", "EM ATENDIMENTO"],
                "Prioridade": ["Alta", "Baixa", "Alta", "Alta"],
                "Usuário Atribuído": ["Ana", "Bruno", "Ana", "Carla"],
                "Horas Totais": [1.0, 2.0, 3.0, 4.0],
            }
        )
    )


def test_preparar_dados(df):
    assert df["Tempo Resolução (horas)"].tolist() == pytest.approx([3.0, 18.0, 1.0, 1.0])
    assert df["Cumpriu SLA"].tolist() == ["Sim", "Não", "Sem SLA", "Em aberto"]
    assert df["Mês/Ano"].tolist() == ["2026-11", "2026-11", "2026-10", "2026-11"]


def test_preparar_dados_descarta_linhas_de_continuacao():
    bruto = pd.DataFrame(
        {
            "Número do Chamado": ["HT1", None],
            "Criado em": ["2026-11-09 09:00", None],
            "Última Atualização de Estágio": ["2026-11-09 10:00", None],
            "SLA Deadline": [None, None],
            "Estágio": ["CONCLUÍDO", None],
            "Atrasos": ["Atraso na conclusão", "Atraso na validação"],
        }
    )
    df = dados.preparar_dados(bruto)
    assert df["Número do Chamado"].tolist() == ["HT1"]
    assert "NaT" not in set(dados.chamados_por_mes(df)["Mês/Ano"])


def test_aplicar_filtros_todos_nao_filtra(df):
    assert len(dados.aplicar_filtros(df, {"Prioridade": ["Todos", "Alta"]})) == 4
    assert len(dados.aplicar_filtros(df, {"Prioridade": []})) == 4


def test_aplicar_filtros_coluna_e_periodo(df):
    filtros = {"Prioridade": ["Alta"]}
    assert len(dados.aplicar_filtros(df, filtros)) == 3
    novembro = (date(2026, 11, 1), date(2026, 11, 30))
    assert len(dados.aplicar_filtros(df, filtros, periodo=novembro)) == 2


def test_calcular_kpis(df):
    k = dados.calcular_kpis(df)
    assert (k["total"], k["concluidos"], k["cancelados"], k["em_aberto"]) == (4, 2, 1, 1)
    assert k["perc_concluidos"] == pytest.approx(50.0)
    # 2 chamados encerrados com SLA, 1 dentro (o em aberto não entra na conta)
    assert k["perc_dentro_sla"] == pytest.approx(50.0)
    assert k["tempo_medio_horas"] == pytest.approx(10.5)


def test_calcular_kpis_vazio(df):
    k = dados.calcular_kpis(df.iloc[0:0])
    assert k["total"] == 0 and k["perc_dentro_sla"] == 0


def test_horas_por_usuario_pega_os_maiores(df):
    resultado = dados.horas_por_usuario(df, n=2)
    assert set(resultado["Usuário"]) == {"Ana", "Carla"}  # Bruno (2.0h) fica de fora
    assert set(resultado["Horas Totais"]) == {4.0}


def test_chamados_por_dia_semana(df):
    r = dados.chamados_por_dia_semana(df)
    assert r["Dia"].tolist()[0] == "Segunda"
    assert r.set_index("Dia")["Quantidade"].fillna(0).to_dict()["Segunda"] == 1


def test_csv_para_exportar_neutraliza_formulas():
    bruto = pd.DataFrame(
        {"Título": ["=HYPERLINK(\"http://x\")", "-1+1", "Normal", None], "Horas": [-1.5, 2, 3, 4]}
    )
    texto = dados.csv_para_exportar(bruto).decode("utf-8-sig")
    linhas = texto.splitlines()
    assert linhas[1].startswith("\"'=HYPERLINK") and linhas[2] == "'-1+1,2.0"
    assert linhas[3] == "Normal,3.0"
    assert ",-1.5" in linhas[1]  # número negativo continua número


def test_calcular_kpis_sla_vencido_em_aberto(df):
    # Único em aberto: prazo 2026-11-12 00:00
    assert dados.calcular_kpis(df, agora="2026-11-11 23:00")["sla_vencido_em_aberto"] == 0
    assert dados.calcular_kpis(df, agora="2026-11-12 08:00")["sla_vencido_em_aberto"] == 1
