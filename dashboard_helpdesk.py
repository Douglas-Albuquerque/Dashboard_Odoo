import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from datetime import datetime, timedelta
import os
import time

# 1F3F6E ; #5B6B88 ; #1F4070 ; #ACB4BF ; #122440
# Configuração da página
st.set_page_config(page_title="Dashboard Helpdesk", layout="wide", page_icon="📊")

# ==== CORES PERSONALIZÁVEIS ====
COR_TEXTO_KPI = "#000"
COR_BARRAS = "#fff"
COR_BARRAS_HORAS = "#fff"
COR_PERCENTUAL_CONCLUIDOS = "#04875B"
COR_PERCENTUAL_CANCELADOS = "#ef4444"
COR_PERCENTUAL_EM_ABERTO = "#7f7d26"
TAMANHO_PERCENTUAL = "16px"
COR_FUNDO_KPI = "#fff"
# background-image: radial-gradient(circle at center, #284A88 0%, #1F3F6E 50% ,#122440 100%);
# CSS customizado
st.markdown(
    f"""
    <style>
    .stApp {{
        background-image: radial-gradient(circle at center, #3F6FB5 0%, #1F3F6E 50%, #122440 100%);
        
    }}

    .stMetric {{
        background-color: #fff;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
    }}
    .stMetric label {{
        font-size: 18px !important;
        font-weight: 600 !important;
        color: {COR_TEXTO_KPI} !important;
    }}

    .stMetric [data-testid="stMetricValue"] {{
        font-size: 70px !important;
        font-weight: 700 !important;
        color: {COR_TEXTO_KPI} !important;
    }}
    
    .stMetric [data-testid="stMetricDelta"] {{
        font-size: 24px !important;
        font-weight: 600 !important;
        color: {COR_TEXTO_KPI} !important;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ===== Função de horas úteis (seg–sex, 08–17) =====
def horas_uteis_entre(inicio, fim):
    if pd.isna(inicio) or pd.isna(fim):
        return np.nan
    if fim <= inicio:
        return 0.0

    inicio = pd.to_datetime(inicio)
    fim = pd.to_datetime(fim)

    hora_ini = 8
    hora_fim = 17  # se quiser 8h/dia exatos, troque para 16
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

    horas_intermed = dias_cheios * horas_dia

    return horas_primeiro + horas_intermed + horas_ultimo


# ===== Carregar dados =====
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "helpdesk.ticket.csv")
LOGO_PATH = os.path.join(BASE_DIR, "logo.png")


@st.cache_data(show_spinner=False)
def load_data(mtime):
    # `mtime` (data de modificação do CSV) faz parte da chave do cache:
    # o arquivo só é reprocessado quando muda em disco.
    df = pd.read_csv(CSV_PATH)

    # Converter datas
    df["Criado em"] = pd.to_datetime(df["Criado em"], errors="coerce")
    df["Última Atualização de Estágio"] = pd.to_datetime(
        df["Última Atualização de Estágio"], errors="coerce"
    )
    df["SLA Deadline"] = pd.to_datetime(df["SLA Deadline"], errors="coerce")

    # Tempo de resolução em HORAS ÚTEIS
    df["Tempo Resolução (horas)"] = df.apply(
        lambda x: horas_uteis_entre(x["Criado em"], x["Última Atualização de Estágio"]),
        axis=1,
    )

    # Extrair mês e ano
    df["Mês/Ano"] = df["Criado em"].dt.to_period("M").astype(str)
    df["Mês"] = df["Criado em"].dt.month_name()
    df["Ano"] = df["Criado em"].dt.year

    # Verificar SLA
    df["Cumpriu SLA"] = df.apply(
        lambda x: (
            "Sim"
            if pd.notna(x["SLA Deadline"])
            and x["Última Atualização de Estágio"] <= x["SLA Deadline"]
            else "Não" if pd.notna(x["SLA Deadline"]) else "Sem SLA"
        ),
        axis=1,
    )

    return df


# Função para aplicar tema aos gráficos
def aplicar_tema_grafico(fig):
    fig.update_layout(
        plot_bgcolor="#1F4070",
        paper_bgcolor="#1F4070",
        font=dict(color="#ffffff"),
        title_font=dict(color="#ffffff", size=18),
        xaxis=dict(gridcolor="#334155", color="#ffffff"),
        yaxis=dict(gridcolor="#334155", color="#ffffff"),
    )
    return fig


if not os.path.exists(CSV_PATH):
    st.error(f"❌ Arquivo não encontrado: {CSV_PATH}")
    st.stop()

df = load_data(os.path.getmtime(CSV_PATH))

# ====== FILTRO AUTOMÁTICO PARA MÊS CORRENTE ======
hoje = datetime.now()
primeiro_dia_mes = hoje.replace(day=1).date()

if hoje.month == 12:
    ultimo_dia_mes_calculado = hoje.replace(day=31).date()
else:
    ultimo_dia_mes_calculado = (
        hoje.replace(day=1, month=hoje.month + 1) - timedelta(days=1)
    ).date()

min_date = df["Criado em"].min().date()
max_date = df["Criado em"].max().date()

primeiro_dia_mes = max(primeiro_dia_mes, min_date)
ultimo_dia_mes = min(ultimo_dia_mes_calculado, max_date)

# Garantir intervalo válido
if primeiro_dia_mes > ultimo_dia_mes:
    primeiro_dia_mes = min_date
    ultimo_dia_mes = max_date

# Sidebar - Filtros
st.sidebar.header("🔍 Filtros")
if st.sidebar.button("🔄 Recarregar Dados", type="primary"):
    st.cache_data.clear()
    st.rerun()

date_range = st.sidebar.date_input(
    "Período",
    value=(primeiro_dia_mes, ultimo_dia_mes),
    min_value=min_date,
    max_value=max_date,
)

# Filtro de estágio
estagios = ["Todos"] + sorted(df["Estágio"].dropna().unique().tolist())
estagio_selecionado = st.sidebar.multiselect("Estágio", estagios, default=["Todos"])

# Filtro de prioridade
prioridades = ["Todos"] + sorted(df["Prioridade"].dropna().unique().tolist())
prioridade_selecionada = st.sidebar.multiselect(
    "Prioridade", prioridades, default=["Todos"]
)

# Filtro de usuário
usuarios = ["Todos"] + sorted(df["Usuário Atribuído"].dropna().unique().tolist())
usuario_selecionado = st.sidebar.multiselect("Usuário", usuarios, default=["Todos"])

# ====== APLICAR FILTROS ======
df_filtered = df.copy()

# Filtro de data
if len(date_range) == 2:
    df_filtered = df_filtered[
        (df_filtered["Criado em"].dt.date >= date_range[0])
        & (df_filtered["Criado em"].dt.date <= date_range[1])
    ]

# Filtro de estágio
if "Todos" not in estagio_selecionado and len(estagio_selecionado) > 0:
    df_filtered = df_filtered[df_filtered["Estágio"].isin(estagio_selecionado)]

# Filtro de prioridade
if "Todos" not in prioridade_selecionada and len(prioridade_selecionada) > 0:
    df_filtered = df_filtered[df_filtered["Prioridade"].isin(prioridade_selecionada)]

# Filtro de usuário
if "Todos" not in usuario_selecionado and len(usuario_selecionado) > 0:
    df_filtered = df_filtered[
        df_filtered["Usuário Atribuído"].isin(usuario_selecionado)
    ]

if df_filtered.empty:
    st.warning("Nenhum chamado encontrado para os filtros selecionados.")
    st.stop()

# ====== df_ano_completo: usado SOMENTE para o gráfico de Evolução Mensal ======
df_ano_completo = df.copy()

if "Todos" not in estagio_selecionado and len(estagio_selecionado) > 0:
    df_ano_completo = df_ano_completo[
        df_ano_completo["Estágio"].isin(estagio_selecionado)
    ]

if "Todos" not in prioridade_selecionada and len(prioridade_selecionada) > 0:
    df_ano_completo = df_ano_completo[
        df_ano_completo["Prioridade"].isin(prioridade_selecionada)
    ]

if "Todos" not in usuario_selecionado and len(usuario_selecionado) > 0:
    df_ano_completo = df_ano_completo[
        df_ano_completo["Usuário Atribuído"].isin(usuario_selecionado)
    ]

# KPIs principais
st.image(LOGO_PATH, width=200)

col1, col2, col3, col4, col5 = st.columns(5)

total_chamados = len(df_filtered)
concluidos = len(df_filtered[df_filtered["Estágio"] == "CONCLUÍDO"])
cancelados = len(df_filtered[df_filtered["Estágio"] == "CANCELADO"])
em_aberto = len(df_filtered[~df_filtered["Estágio"].isin(["CONCLUÍDO", "CANCELADO"])])
tempo_medio = df_filtered[df_filtered["Estágio"] == "CONCLUÍDO"][
    "Tempo Resolução (horas)"
].mean()

# KPI SLA (considera só chamados com SLA definido: Sim/Não)
df_sla_validos = df_filtered[df_filtered["Cumpriu SLA"].isin(["Sim", "Não"])]
total_com_sla = len(df_sla_validos)
dentro_sla = len(df_sla_validos[df_sla_validos["Cumpriu SLA"] == "Sim"])
perc_dentro_sla = (dentro_sla / total_com_sla * 100) if total_com_sla > 0 else 0

# Calcular percentuais
perc_concluidos = (concluidos / total_chamados * 100) if total_chamados > 0 else 0
perc_cancelados = (cancelados / total_chamados * 100) if total_chamados > 0 else 0
perc_em_aberto = (em_aberto / total_chamados * 100) if total_chamados > 0 else 0

# KPI 1 - Total
with col1:
    st.markdown(
        f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>Total de Chamados</p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>{total_chamados:,}</h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

# KPI 2 - Em Aberto
with col2:
    st.markdown(
        f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>Em Aberto</p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>
                {em_aberto:,} 
                <span style='font-size: {TAMANHO_PERCENTUAL}; color: {COR_PERCENTUAL_EM_ABERTO};'>({perc_em_aberto:.1f}%)</span>
            </h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

# KPI 3 - Concluídos
with col3:
    st.markdown(
        f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>Concluídos</p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>
                {concluidos:,} 
                <span style='font-size: {TAMANHO_PERCENTUAL}; color: {COR_PERCENTUAL_CONCLUIDOS};'>({perc_concluidos:.1f}%)</span>
            </h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

# KPI 4 - Cancelados
with col4:
    st.markdown(
        f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>Cancelados</p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>
                {cancelados:,} 
                <span style='font-size: {TAMANHO_PERCENTUAL}; color: {COR_PERCENTUAL_CANCELADOS};'>({perc_cancelados:.1f}%)</span>
            </h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

# KPI 5 - Tempo Médio (horas úteis)
with col5:
    st.markdown(
        f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>
                Encerrados dentro do SLA
            </p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>
                {perc_dentro_sla:.1f}%
            </h1>
        </div>
        """,
        unsafe_allow_html=True,
    )
# tempo_texto = f"{tempo_medio:.1f}h" if pd.notna(tempo_medio) else "N/A"
# st.markdown(
#     f"""
#     <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
#         <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>Tempo Médio de Resolução (horas úteis)</p>
#         <h1 style='margin: 10px 0 0 0; font-size: 70px; font-weight: 700; color: {COR_TEXTO_KPI};'>{tempo_texto}</h1>
#     </div>
#     """,
#     unsafe_allow_html=True,
# )

# ===== Gráficos (mantidos como estavam) =====
# Linha 1 - Chamados por Usuário / Top 10 Contratos
col1, col2 = st.columns(2)

with col1:
    st.subheader("Chamados por Usuário")
    usuario_perf = (
        df_filtered["Usuário Atribuído"].value_counts().head(10).reset_index()
    )
    usuario_perf.columns = ["Usuário", "Quantidade"]
    usuario_perf = usuario_perf.sort_values("Quantidade", ascending=True)

    fig4 = px.bar(
        usuario_perf,
        x="Quantidade",
        y="Usuário",
        orientation="h",
        title=" ",
        text="Quantidade",
    )

    fig4.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig4.update_layout(margin=dict(t=80, b=50, l=50, r=50))

    fig4 = aplicar_tema_grafico(fig4)
    st.plotly_chart(fig4, width="stretch")

with col2:
    st.subheader("Top 10 Contratos")
    marcadores_count = df_filtered["Marcadores"].value_counts().head(10).reset_index()
    marcadores_count.columns = ["Marcador", "Quantidade"]
    marcadores_count = marcadores_count.sort_values("Quantidade", ascending=False)

    fig_marcadores = px.bar(
        marcadores_count,
        x="Marcador",
        y="Quantidade",
        title=" ",
        text="Quantidade",
    )

    fig_marcadores.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig_marcadores.update_layout(
        margin=dict(t=80, b=50, l=50, r=50),
        yaxis=dict(range=[0, marcadores_count["Quantidade"].max() * 1.15]),
    )

    fig_marcadores = aplicar_tema_grafico(fig_marcadores)
    st.plotly_chart(fig_marcadores, width="stretch")

# Linha 2 Horas por Usuário / Cumprimento de SLA
col1, col2 = st.columns(2)

with col1:
    st.subheader("Horas por Usuário")
    horas_usuario = (
        df_filtered.groupby("Usuário Atribuído")["Horas Totais"].sum().reset_index()
    )
    horas_usuario.columns = ["Usuário", "Horas Totais"]
    horas_usuario = horas_usuario.sort_values("Horas Totais", ascending=True).head(10)

    fig_horas = px.bar(
        horas_usuario,
        x="Horas Totais",
        y="Usuário",
        orientation="h",
        title=" ",
        text="Horas Totais",
        height=450,
    )

    fig_horas.update_traces(
        marker_color=COR_BARRAS_HORAS,
        texttemplate="%{text:.1f}h",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig_horas.update_layout(
        bargap=0.35,
        title_x=0.5,
        xaxis_title="Horas Totais",
        yaxis_title="Usuário",
        margin=dict(t=80, b=50, l=50, r=50),
    )

    fig_horas = aplicar_tema_grafico(fig_horas)
    st.plotly_chart(fig_horas, width="stretch")

with col2:
    st.subheader("Ranking de Concluídos por Usuário")
    concluidos_usuario = (
        df_filtered[df_filtered["Estágio"] == "CONCLUÍDO"]["Usuário Atribuído"]
        .value_counts()
        .head(10)
        .reset_index()
    )
    concluidos_usuario.columns = ["Usuário", "Quantidade"]
    concluidos_usuario = concluidos_usuario.sort_values("Quantidade", ascending=True)
    fig_concluidos = px.bar(
        concluidos_usuario,
        x="Quantidade",
        y="Usuário",
        orientation="h",
        title=" ",
        text="Quantidade",
        height=450,
    )

    fig_concluidos.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig_concluidos.update_layout(
        bargap=0.35,
        margin=dict(t=80, b=50, l=50, r=50),
        xaxis_title="Quantidade de Concluídos",
        yaxis_title="Usuário",
    )
    fig_concluidos = aplicar_tema_grafico(fig_concluidos)
    st.plotly_chart(fig_concluidos, width="stretch")

# Linha 3: Ranking de Concluídos por Usuário / Chamados por Dia da Semana
col1, col2 = st.columns(2)

with col1:
    st.subheader("Top 10 Motivos de Chamados")
    motivos = df_filtered["Motivo do Chamado"].value_counts().head(10).reset_index()
    motivos.columns = ["Motivo", "Quantidade"]
    motivos = motivos.sort_values("Quantidade", ascending=True)
    fig5 = px.bar(
        motivos,
        x="Quantidade",
        y="Motivo",
        orientation="h",
        title=" ",
        text="Quantidade",
    )
    fig5.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )
    fig5 = aplicar_tema_grafico(fig5)
    st.plotly_chart(fig5, width="stretch")

with col2:
    st.subheader("Chamados por Dia da Semana")
    df_filtered["Dia Semana"] = df_filtered["Criado em"].dt.day_name()
    dias_ordem = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    dia_semana = (
        df_filtered["Dia Semana"].value_counts().reindex(dias_ordem).reset_index()
    )
    dia_semana.columns = ["Dia", "Quantidade"]
    dias_pt = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
    dia_semana["Dia"] = dias_pt

    fig8 = px.bar(
        dia_semana,
        x="Dia",
        y="Quantidade",
        title=" ",
        text="Quantidade",
    )

    fig8.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig8.update_layout(
        margin=dict(t=80, b=50, l=50, r=50),
        yaxis=dict(range=[0, dia_semana["Quantidade"].max() * 1.15]),
    )

    fig8 = aplicar_tema_grafico(fig8)
    st.plotly_chart(fig8, width="stretch")

# Linha 4: Usuários - Manutenção Remota / Contratos - Manutenção Remota
col1, col2 = st.columns(2)

with col1:
    st.subheader("Usuários - Manutenção Remota")
    df_manutencao = df_filtered[df_filtered["Tarefa"] == "MANUTENÇÃO REMOTA"]
    usuario_manutencao = (
        df_manutencao["Usuário Atribuído"].value_counts().head(10).reset_index()
    )
    usuario_manutencao.columns = ["Usuário", "Quantidade"]
    usuario_manutencao = usuario_manutencao.sort_values("Quantidade", ascending=True)

    fig_usuario_manut = px.bar(
        usuario_manutencao,
        x="Quantidade",
        y="Usuário",
        orientation="h",
        title=" ",
        text="Quantidade",
        height=450,
    )

    fig_usuario_manut.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig_usuario_manut.update_layout(
        bargap=0.35,
        margin=dict(t=80, b=50, l=50, r=50),
        xaxis_title="Quantidade",
        yaxis_title="Usuário",
    )

    fig_usuario_manut = aplicar_tema_grafico(fig_usuario_manut)
    st.plotly_chart(fig_usuario_manut, width="stretch")

with col2:
    st.subheader("Contratos - Manutenção Remota")
    df_manutencao = df_filtered[df_filtered["Tarefa"] == "MANUTENÇÃO REMOTA"]
    contrato_manutencao = (
        df_manutencao["Marcadores"].value_counts().head(10).reset_index()
    )
    contrato_manutencao.columns = ["Contrato", "Quantidade"]
    contrato_manutencao = contrato_manutencao.sort_values("Quantidade", ascending=True)

    fig_contrato_manut = px.bar(
        contrato_manutencao,
        x="Quantidade",
        y="Contrato",
        orientation="h",
        title=" ",
        text="Quantidade",
        height=450,
    )

    fig_contrato_manut.update_traces(
        marker_color=COR_BARRAS,
        texttemplate="%{text}",
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    fig_contrato_manut.update_layout(
        bargap=0.35,
        margin=dict(t=80, b=50, l=50, r=50),
        xaxis_title="Quantidade",
        yaxis_title="Contrato",
    )

    fig_contrato_manut = aplicar_tema_grafico(fig_contrato_manut)
    st.plotly_chart(fig_contrato_manut, width="stretch")

# Linha 5: Evolução Mensal de Chamados
st.subheader("Evolução Mensal de Chamados")
chamados_mes = df_ano_completo.groupby("Mês/Ano").size().reset_index(name="Quantidade")

fig1 = px.line(
    chamados_mes,
    x="Mês/Ano",
    y="Quantidade",
    markers=True,
    title=" ",
    text="Quantidade",
)

fig1.update_traces(
    line_color=COR_BARRAS,
    marker=dict(color=COR_BARRAS, size=8),
    textposition="top center",
    textfont=dict(size=12, color="white"),
)

fig1.update_layout(
    xaxis_title="Mês/Ano",
    yaxis_title="Quantidade de Chamados",
)

fig1 = aplicar_tema_grafico(fig1)
st.plotly_chart(fig1, width="stretch", key="evolucao_mensal")


st.sidebar.markdown("---")
st.sidebar.header("📥 Exportar Dados")
csv = df_filtered.to_csv(index=False).encode("utf-8")
st.sidebar.download_button(
    label="Download CSV Filtrado",
    data=csv,
    file_name=f'helpdesk_filtrado_{datetime.now().strftime("%Y%m%d")}.csv',
    mime="text/csv",
)

# Auto-refresh deve ficar no FINAL do script: tudo abaixo dele não seria renderizado.
TIME_SLEEP = 10

if st.sidebar.checkbox(f"🔄 Auto-atualizar ({TIME_SLEEP} seg)", value=True):
    time.sleep(TIME_SLEEP)
    st.rerun()
