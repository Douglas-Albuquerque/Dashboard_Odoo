# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Dashboard em **Streamlit** (Python) com KPIs de chamados de helpdesk exportados do **Odoo** (`helpdesk.ticket.csv`). É exibido em tela/TV de forma contínua (auto-refresh). O CSV é baixado automaticamente do Odoo por web scraping (`coletor_odoo.py`, Playwright). Não há acesso à API do Odoo. Código, UI, nomes de colunas e comentários estão em português — mantenha esse padrão.

## Comandos

```bash
# Ambiente virtual do projeto: env/ (ignorado pelo git)
source env/bin/activate
pip install -r requirements-dev.txt   # requirements.txt (streamlit, pandas, numpy, plotly, playwright, python-dotenv) + pytest

streamlit run dashboard_helpdesk.py

python -m pytest                                   # todos os testes (tests/)
python -m pytest tests/test_dados.py -k sla        # um teste específico

./run_coletor.sh                                   # coleta o CSV no Odoo agora (o mesmo que o cron roda)
./run_coletor.sh --debug                           # + screenshot de cada etapa em logs_coletor/
python -m playwright install chromium              # após recriar o venv
```

O `pyproject.toml` só configura o pytest (`pythonpath = ["."]`). Não há linter nem build. O código segue o estilo do Black (linha de 88 colunas).

Para validar a tela sem navegador, use `streamlit.testing.v1.AppTest`. Dois cuidados:
- Com o auto-refresh ligado (padrão), `at.run()` entra em loop e estoura o timeout. Rode uma cópia temporária com o checkbox em `value=False`, salva na raiz do repo para que `__file__` resolva o CSV e o logo.
- O `AppTest`, ao contrário do `streamlit run`, não põe a pasta do script no `sys.path`, então é preciso `PYTHONPATH=.` para importar `dados`/`graficos`.

```bash
sed 's/seg)", value=True)/seg)", value=False)/' dashboard_helpdesk.py > _apptest_tmp.py
PYTHONPATH=. python -c "from streamlit.testing.v1 import AppTest; at=AppTest.from_file('_apptest_tmp.py', default_timeout=120); at.run(); print(list(at.exception), len(at.get('plotly_chart')))"
rm _apptest_tmp.py
```

## Arquitetura

Três módulos, em camadas. Só `dashboard_helpdesk.py` desenha tela:

- **`dados.py`** — regras de negócio, sem layout:
  - `load_data(mtime)` (`@st.cache_data`) lê `helpdesk.ticket.csv` da pasta do módulo (`CSV_PATH`) e chama `preparar_dados()`. A data de modificação do arquivo entra na chave do cache, então o CSV só é reprocessado quando muda em disco; o botão "Recarregar Dados" limpa o cache.
  - `preparar_dados()` cria `Tempo Resolução (horas)` via `horas_uteis_entre()` (horas úteis seg–sex, 08h–17h, sem feriados, entre `Criado em` e `Última Atualização de Estágio`), `Mês/Ano`/`Mês`/`Ano` e `Cumpriu SLA` ∈ {`Sim`, `Não`, `Sem SLA`} via `status_sla()`.
  - `periodo_padrao()` define o período inicial: o mês corrente, limitado ao intervalo do CSV.
  - `aplicar_filtros(df, {coluna: selecionados}, periodo)` trata a opção `"Todos"`; `calcular_kpis()` devolve um dict com os KPIs; `contagem_top()`, `horas_por_usuario()` etc. preparam os DataFrames dos gráficos.
- **`graficos.py`** — visual: constantes `COR_*`, `CSS_GLOBAL`, `cartao_kpi()` (HTML dos cartões, não `st.metric`), `aplicar_tema_grafico()`, `grafico_barras()` (horizontal ou vertical, com rótulos e tema) e `grafico_linha()`. Todo gráfico novo deve passar por `aplicar_tema_grafico()`, o que essas funções já fazem.
- **`coletor_odoo.py`** — produz o CSV. Usa Playwright headless contra o Odoo 14 (`odoo.atlantatecnologia.com.br`) e reproduz o caminho manual: login → app Help Desk → cartão da equipe no kanban → favorito → visão lista → selecionar todos (link `a.o_list_select_domain`) → Ação → Exportar → CSV + modelo de exportação salvo (`select.o_exported_lists_select`) → download. Configuração e credenciais ficam no `.env` (gitignored, permissão 600): `ODOO_URL`, `ODOO_USUARIO`, `ODOO_SENHA`, `ODOO_EQUIPE`, `ODOO_FAVORITO`, `ODOO_MODELO_EXPORTACAO`. O download só substitui o `helpdesk.ticket.csv` (via `os.replace`, atômico) depois de validado contra `COLUNAS_OBRIGATORIAS`; o anterior vai para `.bak`. São 3 tentativas, com lock `fcntl` contra execuções simultâneas. O log fica em `coletor_odoo.log`, e um screenshot de erro vai para `logs_coletor/` (pode conter dados do Odoo e não deve ser versionado). O cron do usuário `suporte` roda `run_coletor.sh` às 08:00 e 14:30, de segunda a sexta (`--origem` é registrado no log). O dashboard detecta o arquivo novo sozinho pelo `mtime` na chave do cache.
- **`coleta.py`** — ponte leve (sem Playwright) entre dashboard e coletor: `disparar_coleta()` inicia `run_coletor.sh --origem web` via `setsid ... &`, desacoplado do Streamlit; `coleta_em_andamento()` testa o lock; `ultimo_resultado()` lê o desfecho no log. É a fonte única de `LOG_PATH`/`LOCK_PATH`, importada pelo `coletor_odoo.py`. Usada pelo botão "☁️ Atualizar do Odoo agora" na sidebar.
- **`dashboard_helpdesk.py`** — tela Streamlit, executada de cima para baixo a cada rerun: sidebar de filtros → KPIs → linhas de gráficos em `st.columns(2)` → exportação CSV → auto-refresh.

Fluxo que exige atenção:
- **Dois DataFrames filtrados:** `df_filtered` (todos os filtros) alimenta KPIs e gráficos; `df_ano_completo` usa os mesmos `filtros_coluna` com `periodo=None` e só serve à "Evolução Mensal" (histórico completo). Filtro novo entra no dict `filtros_coluna` para valer nos dois.
- **Auto-refresh:** o checkbox (ligado por padrão) faz `time.sleep(TIME_SLEEP)` (10 s) + `st.rerun()`. Precisa continuar sendo o último bloco do script, porque nada abaixo dele seria renderizado.

## Produção

O dashboard roda como `odoo-dash.service` (systemd, porta 8510) **direto desta pasta** (`WorkingDirectory=/home/suporte/helpdesk_dash`). Qualquer arquivo salvo aqui entra no ar na próxima atualização da tela, mesmo fora da `main`. Valide (pytest + AppTest) antes de salvar mudanças em `dashboard_helpdesk.py`, `dados.py`, `graficos.py` e `coleta.py`.

## Pontos de atenção

- Valores de estágio são literais em maiúsculas: `"CONCLUÍDO"`, `"CANCELADO"`; qualquer outro estágio conta como "Em Aberto". Gráficos de manutenção filtram `Tarefa == "MANUTENÇÃO REMOTA"`. `Marcadores` representa o contrato.
- Use `width="stretch"` em `st.plotly_chart`; `use_container_width` está descontinuado na versão instalada do Streamlit.
- `horas_uteis_entre` roda por linha via `df.apply` (lento). Por isso fica em `preparar_dados()`, chamada só pela função com cache.
- Peculiaridades do Odoo que o coletor já trata:
  - não use `wait_for_load_state("networkidle")`, porque o longpolling do Odoo nunca deixa a rede ociosa (use `aguardar_odoo()`);
  - o checkbox do cabeçalho da lista é desenhado por CSS (label de tamanho 0), então o clique vai na célula `th`;
  - o usuário tem um favorito padrão aplicado ao abrir a tela, que pode fechar o dropdown de Favoritos durante o re-render. Por isso há o retry, e depois a checagem de que só o favorito desejado está ativo.
- A exportação do Odoo gera linhas de continuação, sem `Número do Chamado`, para campos multivalorados como "Atrasos"; `preparar_dados()` as descarta.
- O favorito "Chamados 2026" é do ano corrente: na virada do ano é preciso criar o novo no Odoo e atualizar `ODOO_FAVORITO`.
- `helpdesk.ticket.csv` é gerado pelo coletor e está no `.gitignore`. Colunas: `Número do Chamado`, `Título`, `Tarefa`, `Usuário Atribuído`, `Projeto`, `Estágio`, `Prioridade`, `Criado em`, `Última Atualização de Estágio`, `SLA Deadline`, `Horas Planejadas`, `Horas Totais`, `Horas Restantes`, `Atrasos`, `Motivo do Chamado`, `Marcadores`; datas em `YYYY-MM-DD HH:MM:SS`.
