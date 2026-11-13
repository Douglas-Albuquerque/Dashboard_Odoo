"""Dashboard Helpdesk — tela (Streamlit).

Cálculos e filtros ficam em `dados.py`; visual e gráficos em `graficos.py`.
"""

import os
import time
from datetime import datetime

import streamlit as st

import coleta
import dados
import graficos

LOGO_PATH = os.path.join(dados.BASE_DIR, "logo.png")
TIME_SLEEP = 10

st.set_page_config(page_title="Dashboard Helpdesk", layout="wide", page_icon="📊")
st.markdown(graficos.CSS_GLOBAL, unsafe_allow_html=True)


def mostrar_grafico(titulo, fig, **kwargs):
    st.subheader(titulo)
    st.plotly_chart(fig, width="stretch", **kwargs)


# ===== Dados =====
if not os.path.exists(dados.CSV_PATH):
    st.error(f"❌ Arquivo não encontrado: {dados.CSV_PATH}")
    st.stop()

df = dados.load_data(os.path.getmtime(dados.CSV_PATH))

min_date = df["Criado em"].min().date()
max_date = df["Criado em"].max().date()

# ===== Sidebar - Filtros =====
st.sidebar.header("🔍 Filtros")
if st.sidebar.button("🔄 Recarregar Dados", type="primary"):
    st.cache_data.clear()
    st.rerun()

# ===== Atualização a partir do Odoo (coleta manual) =====
ESPERA_INICIO_COLETA_S = 20  # o coletor leva alguns segundos para pegar o lock


def secao_coleta_odoo():
    st.sidebar.caption(
        f"📅 Dados de {datetime.fromtimestamp(os.path.getmtime(dados.CSV_PATH)):%d/%m/%Y %H:%M}"
        " · coleta automática às 08:00 e 14:30 (seg–sex)"
    )
    recem_disparada = (
        time.time() - st.session_state.get("coleta_disparada_em", 0) < ESPERA_INICIO_COLETA_S
    )
    if coleta.coleta_em_andamento() or recem_disparada:
        st.sidebar.info("⏳ Coletando do Odoo… (cerca de 30 s). A tela atualiza sozinha ao terminar.")
        return

    if st.sidebar.button("☁️ Atualizar do Odoo agora", width="stretch"):
        if coleta.disparar_coleta(origem="web"):
            st.session_state["coleta_disparada_em"] = time.time()
        else:
            st.sidebar.warning("Já existe uma coleta em andamento.")
        st.rerun()

    resultado = coleta.ultimo_resultado()
    if resultado and not resultado["ok"]:
        st.sidebar.error(
            f"Última coleta falhou ({resultado['quando']:%d/%m %H:%M}): {resultado['mensagem']}"
        )


secao_coleta_odoo()

date_range = st.sidebar.date_input(
    "Período",
    value=dados.periodo_padrao(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

filtros_coluna = {
    "Estágio": st.sidebar.multiselect(
        "Estágio", dados.opcoes_filtro(df, "Estágio"), default=[dados.OPCAO_TODOS]
    ),
    "Prioridade": st.sidebar.multiselect(
        "Prioridade", dados.opcoes_filtro(df, "Prioridade"), default=[dados.OPCAO_TODOS]
    ),
    "Usuário Atribuído": st.sidebar.multiselect(
        "Usuário",
        dados.opcoes_filtro(df, "Usuário Atribuído"),
        default=[dados.OPCAO_TODOS],
    ),
}

df_filtered = dados.aplicar_filtros(df, filtros_coluna, periodo=date_range)
if df_filtered.empty:
    st.warning("Nenhum chamado encontrado para os filtros selecionados.")
    st.stop()

# Mesmos filtros, sem o de data: usado SOMENTE na Evolução Mensal (histórico completo)
df_ano_completo = dados.aplicar_filtros(df, filtros_coluna, periodo=None)

# ===== KPIs =====
st.image(LOGO_PATH, width=200)

k = dados.calcular_kpis(df_filtered)
cartoes = [
    graficos.cartao_kpi("Total de Chamados", f"{k['total']:,}"),
    graficos.cartao_kpi(
        "Em Aberto", f"{k['em_aberto']:,}",
        k["perc_em_aberto"], graficos.COR_PERCENTUAL_EM_ABERTO,
    ),
    graficos.cartao_kpi(
        "Concluídos", f"{k['concluidos']:,}",
        k["perc_concluidos"], graficos.COR_PERCENTUAL_CONCLUIDOS,
    ),
    graficos.cartao_kpi(
        "Cancelados", f"{k['cancelados']:,}",
        k["perc_cancelados"], graficos.COR_PERCENTUAL_CANCELADOS,
    ),
    graficos.cartao_kpi("Encerrados dentro do SLA", f"{k['perc_dentro_sla']:.1f}%"),
]
for coluna, cartao in zip(st.columns(len(cartoes)), cartoes):
    with coluna:
        st.markdown(cartao, unsafe_allow_html=True)

# ===== Gráficos =====
df_manutencao = df_filtered[df_filtered["Tarefa"] == dados.TAREFA_MANUTENCAO_REMOTA]

# Linha 1 - Chamados por Usuário / Top 10 Contratos
col1, col2 = st.columns(2)
with col1:
    mostrar_grafico(
        "Chamados por Usuário",
        graficos.grafico_barras(
            dados.contagem_top(df_filtered, "Usuário Atribuído", "Usuário"),
            "Usuário", "Quantidade",
        ),
    )
with col2:
    mostrar_grafico(
        "Top 10 Contratos",
        graficos.grafico_barras(
            dados.contagem_top(df_filtered, "Marcadores", "Marcador", crescente=False),
            "Marcador", "Quantidade", horizontal=False,
        ),
    )

# Linha 2 - Horas por Usuário / Ranking de Concluídos
col1, col2 = st.columns(2)
with col1:
    mostrar_grafico(
        "Horas por Usuário",
        graficos.grafico_barras(
            dados.horas_por_usuario(df_filtered),
            "Usuário", "Horas Totais",
            cor=graficos.COR_BARRAS_HORAS, formato_texto="%{text:.1f}h",
            altura=450, bargap=0.35,
            titulo_eixo_x="Horas Totais", titulo_eixo_y="Usuário",
        ),
    )
with col2:
    concluidos = df_filtered[df_filtered["Estágio"] == dados.ESTAGIO_CONCLUIDO]
    mostrar_grafico(
        "Ranking de Concluídos por Usuário",
        graficos.grafico_barras(
            dados.contagem_top(concluidos, "Usuário Atribuído", "Usuário"),
            "Usuário", "Quantidade", altura=450, bargap=0.35,
            titulo_eixo_x="Quantidade de Concluídos", titulo_eixo_y="Usuário",
        ),
    )

# Linha 3 - Top 10 Motivos / Chamados por Dia da Semana
col1, col2 = st.columns(2)
with col1:
    mostrar_grafico(
        "Top 10 Motivos de Chamados",
        graficos.grafico_barras(
            dados.contagem_top(df_filtered, "Motivo do Chamado", "Motivo"),
            "Motivo", "Quantidade", margem=None,
        ),
    )
with col2:
    mostrar_grafico(
        "Chamados por Dia da Semana",
        graficos.grafico_barras(
            dados.chamados_por_dia_semana(df_filtered),
            "Dia", "Quantidade", horizontal=False,
        ),
    )

# Linha 4 - Manutenção Remota: Usuários / Contratos
col1, col2 = st.columns(2)
with col1:
    mostrar_grafico(
        "Usuários - Manutenção Remota",
        graficos.grafico_barras(
            dados.contagem_top(df_manutencao, "Usuário Atribuído", "Usuário"),
            "Usuário", "Quantidade", altura=450, bargap=0.35,
            titulo_eixo_x="Quantidade", titulo_eixo_y="Usuário",
        ),
    )
with col2:
    mostrar_grafico(
        "Contratos - Manutenção Remota",
        graficos.grafico_barras(
            dados.contagem_top(df_manutencao, "Marcadores", "Contrato"),
            "Contrato", "Quantidade", altura=450, bargap=0.35,
            titulo_eixo_x="Quantidade", titulo_eixo_y="Contrato",
        ),
    )

# Linha 5 - Evolução Mensal (histórico completo, sem filtro de data)
mostrar_grafico(
    "Evolução Mensal de Chamados",
    graficos.grafico_linha(
        dados.chamados_por_mes(df_ano_completo), "Mês/Ano", "Quantidade",
        titulo_eixo_x="Mês/Ano", titulo_eixo_y="Quantidade de Chamados",
    ),
    key="evolucao_mensal",
)

# ===== Exportar =====
st.sidebar.markdown("---")
st.sidebar.header("📥 Exportar Dados")
st.sidebar.download_button(
    label="Download CSV Filtrado",
    data=df_filtered.to_csv(index=False).encode("utf-8"),
    file_name=f'helpdesk_filtrado_{datetime.now().strftime("%Y%m%d")}.csv',
    mime="text/csv",
)

# Auto-refresh deve ficar no FINAL do script: tudo abaixo dele não seria renderizado.
if st.sidebar.checkbox(f"🔄 Auto-atualizar ({TIME_SLEEP} seg)", value=True):
    time.sleep(TIME_SLEEP)
    st.rerun()
