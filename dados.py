"""Camada de dados: carga do CSV do Odoo, colunas derivadas, filtros e KPIs.

Nada aqui desenha tela; as funções recebem e devolvem DataFrames/valores.
"""

import os
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import streamlit as st

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "helpdesk.ticket.csv")

ESTAGIO_CONCLUIDO = "CONCLUÍDO"
ESTAGIO_CANCELADO = "CANCELADO"
TAREFA_MANUTENCAO_REMOTA = "MANUTENÇÃO REMOTA"
OPCAO_TODOS = "Todos"

HORA_INICIO_EXPEDIENTE = 8
HORA_FIM_EXPEDIENTE = 17  # se quiser 8h/dia exatos, troque para 16


# ===== Horas úteis (seg–sex, 08–17) =====
# Referência fixa (uma segunda-feira) para contar horas úteis acumuladas.
_EPOCA = np.datetime64("2000-01-03")


def _horas_uteis_acumuladas(datas):
    """Horas úteis decorridas de _EPOCA até cada data (NaN onde a data falta).

    A diferença entre dois desses valores é o total de horas úteis entre as
    duas datas, o que evita ajustes caso a caso de fim de semana/expediente.
    """
    datas = pd.to_datetime(pd.Series(datas)).reset_index(drop=True)
    horas_dia = HORA_FIM_EXPEDIENTE - HORA_INICIO_EXPEDIENTE
    ausente = datas.isna().to_numpy()

    meia_noite = datas.dt.normalize()
    dias = meia_noite.to_numpy().astype("datetime64[D]")
    dias = np.where(ausente, _EPOCA, dias)

    dias_uteis_antes = np.busday_count(_EPOCA, dias)
    hora_do_dia = (datas - meia_noite).dt.total_seconds().to_numpy() / 3600
    horas_no_dia = np.clip(hora_do_dia - HORA_INICIO_EXPEDIENTE, 0, horas_dia)
    horas_no_dia = np.where(np.is_busday(dias), horas_no_dia, 0.0)

    acumuladas = dias_uteis_antes * horas_dia + horas_no_dia
    return np.where(ausente, np.nan, acumuladas)


def horas_uteis_serie(inicio, fim):
    """Horas úteis entre `inicio` e `fim` (vetorizado). 0 se fim <= início."""
    return np.maximum(_horas_uteis_acumuladas(fim) - _horas_uteis_acumuladas(inicio), 0.0)


def horas_uteis_entre(inicio, fim):
    """Versão escalar de horas_uteis_serie."""
    return float(horas_uteis_serie([inicio], [fim])[0])


# ===== SLA =====
SLA_SIM = "Sim"
SLA_NAO = "Não"
SLA_SEM = "Sem SLA"
SLA_EM_ABERTO = "Em aberto"


def classificar_sla(estagio, ultima_atualizacao, sla_deadline):
    """Situação de SLA por chamado (vetorizado).

    'Sem SLA' se não há prazo; 'Em aberto' se o chamado ainda não foi encerrado
    (a última mudança de estágio não diz quando ele terminou); senão 'Sim' se
    encerrou até o prazo e 'Não' se passou.
    """
    estagio = pd.Series(estagio).reset_index(drop=True)
    ultima = pd.to_datetime(pd.Series(ultima_atualizacao)).reset_index(drop=True)
    prazo = pd.to_datetime(pd.Series(sla_deadline)).reset_index(drop=True)
    encerrado = estagio.isin([ESTAGIO_CONCLUIDO, ESTAGIO_CANCELADO])
    return np.select(
        [prazo.isna(), ~encerrado, ultima <= prazo],
        [SLA_SEM, SLA_EM_ABERTO, SLA_SIM],
        default=SLA_NAO,
    )


# ===== Carga =====
def preparar_dados(df):
    """Converte datas e cria as colunas derivadas usadas pelo dashboard."""
    # Exportação do Odoo gera linhas de continuação (sem Número do Chamado) quando um
    # campo multivalorado como "Atrasos" tem mais de um valor; não são chamados.
    if "Número do Chamado" in df.columns:
        df = df[df["Número do Chamado"].notna()]
    df = df.copy()
    for coluna in ["Criado em", "Última Atualização de Estágio", "SLA Deadline"]:
        df[coluna] = pd.to_datetime(df[coluna], errors="coerce")

    # Tempo de resolução em HORAS ÚTEIS
    df["Tempo Resolução (horas)"] = horas_uteis_serie(
        df["Criado em"], df["Última Atualização de Estágio"]
    )

    df["Mês/Ano"] = df["Criado em"].dt.to_period("M").astype(str)
    df["Mês"] = df["Criado em"].dt.month_name()
    df["Ano"] = df["Criado em"].dt.year

    df["Cumpriu SLA"] = classificar_sla(
        df["Estágio"], df["Última Atualização de Estágio"], df["SLA Deadline"]
    )
    return df


# max_entries=1: cada CSV novo descarta o anterior da memória.
@st.cache_data(show_spinner=False, max_entries=1)
def load_data(mtime):
    # `mtime` (data de modificação do CSV) faz parte da chave do cache:
    # o arquivo só é reprocessado quando muda em disco.
    return preparar_dados(pd.read_csv(CSV_PATH))


# ===== Filtros =====
def periodo_padrao(min_date, max_date, hoje=None):
    """Mês corrente, limitado ao intervalo de datas disponível no CSV."""
    hoje = hoje or datetime.now()
    primeiro_dia_mes = hoje.replace(day=1).date()

    if hoje.month == 12:
        ultimo_dia_mes = hoje.replace(day=31).date()
    else:
        ultimo_dia_mes = (
            hoje.replace(day=1, month=hoje.month + 1) - timedelta(days=1)
        ).date()

    inicio = max(primeiro_dia_mes, min_date)
    fim = min(ultimo_dia_mes, max_date)

    if inicio > fim:
        return min_date, max_date
    return inicio, fim


def opcoes_filtro(df, coluna):
    return [OPCAO_TODOS] + sorted(df[coluna].dropna().unique().tolist())


def aplicar_filtros(df, filtros_coluna, periodo=None):
    """Aplica filtros de multiselect e, opcionalmente, de período.

    filtros_coluna: {coluna: valores selecionados}. Seleção vazia ou contendo
    "Todos" não filtra. periodo: tupla (data_inicio, data_fim) ou None para
    ignorar o filtro de data.
    """
    df = df.copy()

    if periodo is not None and len(periodo) == 2:
        datas = df["Criado em"].dt.date
        df = df[(datas >= periodo[0]) & (datas <= periodo[1])]

    for coluna, selecionados in filtros_coluna.items():
        if OPCAO_TODOS not in selecionados and len(selecionados) > 0:
            df = df[df[coluna].isin(selecionados)]

    return df


# ===== KPIs =====
def calcular_kpis(df, agora=None):
    """KPIs do recorte. `agora` (padrão: hora atual) define o que é SLA vencido."""
    agora = pd.Timestamp(agora or datetime.now())
    total = len(df)
    concluidos = int((df["Estágio"] == ESTAGIO_CONCLUIDO).sum())
    cancelados = int((df["Estágio"] == ESTAGIO_CANCELADO).sum())
    aberto = ~df["Estágio"].isin([ESTAGIO_CONCLUIDO, ESTAGIO_CANCELADO])
    em_aberto = int(aberto.sum())
    # Ainda em aberto e com o prazo já estourado (calculado aqui, não no cache,
    # porque depende da hora atual)
    sla_vencido = int((aberto & (df["SLA Deadline"] < agora)).sum())

    # SLA considera só chamados encerrados com SLA definido (Sim/Não)
    sla_validos = df[df["Cumpriu SLA"].isin([SLA_SIM, SLA_NAO])]
    dentro_sla = int((sla_validos["Cumpriu SLA"] == SLA_SIM).sum())

    def perc(parte, todo):
        return (parte / todo * 100) if todo > 0 else 0

    return {
        "total": total,
        "em_aberto": em_aberto,
        "concluidos": concluidos,
        "cancelados": cancelados,
        "perc_em_aberto": perc(em_aberto, total),
        "perc_concluidos": perc(concluidos, total),
        "perc_cancelados": perc(cancelados, total),
        "perc_dentro_sla": perc(dentro_sla, len(sla_validos)),
        "sla_vencido_em_aberto": sla_vencido,
        "tempo_medio_horas": df[df["Estágio"] == ESTAGIO_CONCLUIDO][
            "Tempo Resolução (horas)"
        ].mean(),
    }


# ===== Agregações para os gráficos =====
def contagem_top(df, coluna, nome_coluna, n=10, crescente=True):
    """value_counts dos n maiores, como DataFrame [nome_coluna, 'Quantidade']."""
    contagem = df[coluna].value_counts().head(n).reset_index()
    contagem.columns = [nome_coluna, "Quantidade"]
    return contagem.sort_values("Quantidade", ascending=crescente)


def horas_por_usuario(df, n=10):
    horas = df.groupby("Usuário Atribuído")["Horas Totais"].sum().reset_index()
    horas.columns = ["Usuário", "Horas Totais"]
    # Pega os n com MAIS horas e ordena crescente (barra maior fica no topo)
    return horas.nlargest(n, "Horas Totais").sort_values("Horas Totais", ascending=True)


DIAS_SEMANA = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DIAS_SEMANA_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def chamados_por_dia_semana(df):
    contagem = df["Criado em"].dt.day_name().value_counts().reindex(DIAS_SEMANA)
    return pd.DataFrame({"Dia": DIAS_SEMANA_PT, "Quantidade": contagem.values})


def chamados_por_mes(df):
    return df.groupby("Mês/Ano").size().reset_index(name="Quantidade")


# ===== Exportação =====
# Texto que o Excel/LibreOffice interpretaria como fórmula ("CSV injection").
_INICIO_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def csv_para_exportar(df):
    """CSV (bytes UTF-8 com BOM, para o Excel acertar os acentos) do DataFrame.

    Células de texto que começam como fórmula ganham um apóstrofo na frente, para
    serem abertas como texto e não executadas.
    """
    df = df.copy()
    for coluna in df.select_dtypes(include=["object", "string"]).columns:
        df[coluna] = df[coluna].map(
            lambda v: "'" + v if isinstance(v, str) and v.startswith(_INICIO_FORMULA) else v
        )
    return df.to_csv(index=False).encode("utf-8-sig")
