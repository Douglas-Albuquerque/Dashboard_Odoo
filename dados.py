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
def horas_uteis_entre(inicio, fim):
    if pd.isna(inicio) or pd.isna(fim):
        return np.nan
    if fim <= inicio:
        return 0.0

    inicio = pd.to_datetime(inicio)
    fim = pd.to_datetime(fim)

    hora_ini = HORA_INICIO_EXPEDIENTE
    hora_fim = HORA_FIM_EXPEDIENTE
    horas_dia = hora_fim - hora_ini

    # Ajustar para dias úteis
    while inicio.weekday() >= 5:
        inicio = (inicio + pd.Timedelta(days=1)).replace(
            hour=hora_ini, minute=0, second=0, microsecond=0
        )
    while fim.weekday() >= 5:
        fim = (fim - pd.Timedelta(days=1)).replace(
            hour=hora_fim, minute=0, second=0, microsecond=0
        )

    if fim <= inicio:
        return 0.0

    # Ajustar início para dentro do horário comercial
    if inicio.hour < hora_ini:
        inicio = inicio.replace(hour=hora_ini, minute=0, second=0, microsecond=0)
    elif inicio.hour >= hora_fim:
        inicio = (inicio + pd.Timedelta(days=1)).replace(
            hour=hora_ini, minute=0, second=0, microsecond=0
        )

    # Ajustar fim para dentro do horário comercial
    if fim.hour >= hora_fim:
        fim = fim.replace(hour=hora_fim, minute=0, second=0, microsecond=0)
    elif fim.hour < hora_ini:
        fim = (fim - pd.Timedelta(days=1)).replace(
            hour=hora_fim, minute=0, second=0, microsecond=0
        )

    if fim <= inicio:
        return 0.0

    # Mesmo dia útil
    if inicio.date() == fim.date():
        return max(0.0, (fim - inicio).total_seconds() / 3600)

    # Primeiro dia
    primeiro_fim = inicio.replace(hour=hora_fim, minute=0, second=0, microsecond=0)
    horas_primeiro = max(0.0, (primeiro_fim - inicio).total_seconds() / 3600)

    # Último dia
    ultimo_ini = fim.replace(hour=hora_ini, minute=0, second=0, microsecond=0)
    horas_ultimo = max(0.0, (fim - ultimo_ini).total_seconds() / 3600)

    # Dias cheios intermediários
    dia = (inicio + pd.Timedelta(days=1)).date()
    fim_dia = (fim - pd.Timedelta(days=1)).date()
    dias_cheios = 0
    while dia <= fim_dia:
        if pd.Timestamp(dia).weekday() < 5:
            dias_cheios += 1
        dia += pd.Timedelta(days=1)

    return horas_primeiro + dias_cheios * horas_dia + horas_ultimo


def status_sla(ultima_atualizacao, sla_deadline):
    """'Sim' se encerrou até o prazo, 'Não' se passou, 'Sem SLA' se não há prazo."""
    if pd.isna(sla_deadline):
        return "Sem SLA"
    return "Sim" if ultima_atualizacao <= sla_deadline else "Não"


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
    df["Tempo Resolução (horas)"] = df.apply(
        lambda x: horas_uteis_entre(x["Criado em"], x["Última Atualização de Estágio"]),
        axis=1,
    )

    df["Mês/Ano"] = df["Criado em"].dt.to_period("M").astype(str)
    df["Mês"] = df["Criado em"].dt.month_name()
    df["Ano"] = df["Criado em"].dt.year

    df["Cumpriu SLA"] = df.apply(
        lambda x: status_sla(x["Última Atualização de Estágio"], x["SLA Deadline"]),
        axis=1,
    )
    return df


@st.cache_data(show_spinner=False)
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
def calcular_kpis(df):
    total = len(df)
    concluidos = int((df["Estágio"] == ESTAGIO_CONCLUIDO).sum())
    cancelados = int((df["Estágio"] == ESTAGIO_CANCELADO).sum())
    em_aberto = int((~df["Estágio"].isin([ESTAGIO_CONCLUIDO, ESTAGIO_CANCELADO])).sum())

    # SLA considera só chamados com SLA definido (Sim/Não)
    sla_validos = df[df["Cumpriu SLA"].isin(["Sim", "Não"])]
    dentro_sla = int((sla_validos["Cumpriu SLA"] == "Sim").sum())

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
