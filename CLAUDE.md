# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Dashboard em **Streamlit** (Python) com KPIs de chamados de helpdesk exportados do **Odoo** (`helpdesk.ticket.csv`). É exibido em tela/TV de forma contínua (auto-refresh). O CSV é baixado automaticamente do Odoo por web scraping (`coletor_odoo.py`, Playwright). Não há acesso à API do Odoo. Código, UI, nomes de colunas e comentários estão em português — mantenha esse padrão.

## Comandos

```bash
# Ambiente virtual do projeto: env/ (ignorado pelo git)
source env/bin/activate
pip install -r requirements-dev.txt   # requirements.txt (versões fixas: streamlit, pandas, numpy, plotly, playwright, python-dotenv) + pytest

streamlit run dashboard_helpdesk.py

python -m pytest                                   # todos os testes (tests/)
python -m pytest tests/test_dados.py -k sla        # um teste específico

./run_coletor.sh                                   # coleta o CSV no Odoo agora (o mesmo que o cron roda)
./run_coletor.sh --debug                           # + screenshot de cada etapa em logs_coletor/
python -m playwright install chromium              # após recriar o venv
```

O `pyproject.toml` só configura o pytest (`pythonpath = ["."]`). Não há linter nem build. O código segue o estilo do Black (linha de 88 colunas).

Para validar a tela sem navegador, use `streamlit.testing.v1.AppTest`. O `AppTest`, ao contrário do `streamlit run`, não põe a pasta do script no `sys.path`, então é preciso `PYTHONPATH=.` para importar `dados`/`graficos`. O auto-refresh é um fragmento com `run_every`, que o `AppTest` não dispara, então dá para rodar o script como está:

```bash
PYTHONPATH=. python -c "from streamlit.testing.v1 import AppTest; at=AppTest.from_file('dashboard_helpdesk.py', default_timeout=120); at.run(); print(list(at.exception), len(at.get('plotly_chart')))"
```

O auto-refresh em si (recarregar quando o CSV muda) só dá para ver com `streamlit run` + navegador (o Playwright do coletor serve) numa porta de teste em `127.0.0.1`.

## Arquitetura

Três módulos, em camadas. Só `dashboard_helpdesk.py` desenha tela:

- **`dados.py`** — regras de negócio, sem layout:
  - `load_data(mtime)` (`@st.cache_data(max_entries=1)`, para o CSV antigo sair da memória) lê `helpdesk.ticket.csv` da pasta do módulo (`CSV_PATH`) e chama `preparar_dados()`. A data de modificação do arquivo entra na chave do cache, então o CSV só é reprocessado quando muda em disco; o botão "Recarregar Dados" limpa o cache.
  - `preparar_dados()` cria `Tempo Resolução (horas)` via `horas_uteis_serie()` (horas úteis seg–sex, 08h–17h, sem feriados, entre `Criado em` e `Última Atualização de Estágio`; vetorizado com `np.busday_count`, como diferença de "horas úteis acumuladas" desde uma data fixa), `Mês/Ano`/`Mês`/`Ano` e `Cumpriu SLA` ∈ {`Sim`, `Não`, `Sem SLA`, `Em aberto`} via `classificar_sla()`. Chamado não encerrado (nem `CONCLUÍDO` nem `CANCELADO`) é `Em aberto`: a última mudança de estágio não é o encerramento, então não dá para julgar o SLA. O KPI "Dentro do SLA" usa só `Sim`/`Não`. `calcular_kpis(df, agora)` também devolve `sla_vencido_em_aberto` (chamados em aberto com `SLA Deadline` já passado) e `tempo_medio_horas`, mas nenhum dos dois tem cartão na tela (removidos a pedido em 07/12/2026).
  - `periodo_padrao()` define o período inicial: o mês corrente, limitado ao intervalo do CSV.
  - `aplicar_filtros(df, {coluna: selecionados}, periodo)` trata a opção `"Todos"`; `calcular_kpis()` devolve um dict com os KPIs; `contagem_top()`, `horas_por_usuario()` etc. preparam os DataFrames dos gráficos.
- **`graficos.py`** — visual:
  - tokens de cor (`PAGINA`, `SUPERFICIE`, `TEXTO`, `TEXTO_SECUNDARIO`, `COR_SERIE` e os `STATUS_*`), validados com o validador da skill dataviz contra a `SUPERFICIE`, e repetidos no `[theme]` do `config.toml`;
  - `CSS_GLOBAL` e `CSS_TV`;
  - formatação pt-BR: `fmt_int`, `fmt_perc`, `fmt_horas`, `fmt_mes_ano` (`separators=",."` no Plotly);
  - `cartao_kpi()` + `grade_kpis()`: HTML com grade CSS `auto-fit`, todos os cartões com a mesma altura; a cor de status vai só na faixa do topo, nunca no texto;
  - `grafico_barras()` e `grafico_linha()`: uma série, sem legenda, rótulo de valor na ponta, barra de no máximo `ESPESSURA_MAX_BARRA`, rótulo longo cortado com "…" no eixo e inteiro no hover.

  Todo gráfico novo passa por `aplicar_tema_grafico()` e é exibido com `theme=None, config=CONFIG_PLOTLY`. Nas classes próprias use `<div>`, não `<p>`: o CSS do Streamlit para `p` vence. No Streamlit 1.65, o `st.container(border=True)` é um `stVerticalBlock` com borda (não existe `stVerticalBlockBorderWrapper`). O CSS dos cartões de gráfico o seleciona por `:has(> [data-testid="stElementContainer"] .titulo-grafico)`. No Plotly, a fonte vai com aspas simples, porque aspas duplas quebram o `style` do SVG.
- **`coletor_odoo.py`** — produz o CSV. Usa Playwright headless contra o Odoo 14 (`odoo.atlantatecnologia.com.br`) e reproduz o caminho manual: login → app Help Desk → cartão da equipe no kanban → favorito → visão lista → selecionar todos (link `a.o_list_select_domain`) → Ação → Exportar → CSV + modelo de exportação salvo (`select.o_exported_lists_select`) → download. Configuração e credenciais ficam no `.env` (gitignored, permissão 600): `ODOO_URL`, `ODOO_USUARIO`, `ODOO_SENHA`, `ODOO_EQUIPE`, `ODOO_FAVORITO`, `ODOO_MODELO_EXPORTACAO`. O download só substitui o `helpdesk.ticket.csv` (via `os.replace`, atômico) depois de validado contra `COLUNAS_OBRIGATORIAS`; o anterior vai para `.bak`. São 3 tentativas, com lock `fcntl` contra execuções simultâneas. O log fica em `coletor_odoo.log`, e um screenshot de erro vai para `logs_coletor/` (pode conter dados do Odoo e não deve ser versionado). O cron do usuário `suporte` roda `run_coletor.sh` às 08:00 e 14:30, de segunda a sexta (`--origem` é registrado no log). O dashboard detecta o arquivo novo sozinho pelo `mtime` na chave do cache.
- **`coleta.py`** — ponte leve (sem Playwright) entre dashboard e coletor: `disparar_coleta()` inicia `run_coletor.sh --origem web` com `subprocess.Popen` (lista de argumentos, sem shell, `start_new_session=True`; uma thread daemon faz o `wait()` para não sobrar zumbi); `coleta_em_andamento()` testa o lock; `ultimo_resultado()` lê o desfecho no log. Há um intervalo mínimo de 10 min entre coletas de qualquer origem (`INTERVALO_MINIMO_S`, contado a partir do último "Coleta disparada" no log), aplicado dentro de `disparar_coleta()`, que devolve `(ok, motivo)`. O botão registra a origem `web` no log. `origem_web()` (`web:<usuário>`, sem caracteres inseguros) ficou da fase com login do STOS e hoje não é usada pela tela. É a fonte única de `LOG_PATH`/`LOCK_PATH`, importada pelo `coletor_odoo.py`. Usada pelo botão "☁️ Atualizar do Odoo agora" na sidebar.
- **`dashboard_helpdesk.py`** — tela Streamlit, executada de cima para baixo a cada rerun: sidebar de filtros → cabeçalho (logo, período, filtros em uso, data dos dados) → grade de KPIs → páginas de gráficos → exportação CSV → auto-refresh. Os gráficos ficam no dict `GRAFICOS`: id → (título, subtítulo, função que recebe a altura e devolve a figura, ou `None` se não há dados, caso em que aparece "Nenhum chamado neste recorte"). As páginas ficam em `PAGINAS`: título + linhas de até 2 ids. Gráfico novo = entrada em `GRAFICOS` + lugar numa página. Os gráficos de uma mesma linha têm sempre a mesma altura (`montar_linha()`): a fixa do modo TV ou, sem ela, a maior das alturas automáticas. O menor fica com espaço vazio, e as barras dele não engordam.
- **Modo TV (`?tv=1`):** esconde a sidebar e os menus via `CSS_TV`, usa os filtros padrão e mostra uma página por vez com o fragmento `carrossel_tv` (`ROTACAO_TV_S` = 20 s). Tudo cabe em 1920×1080 sem rolagem, com `ALTURA_GRAFICO_TV` = 250. Ao mexer em altura, fonte ou cabeçalho, confira com screenshot em 1920×1080.
- **`.streamlit/config.toml`** — lido pelo `streamlit run` a partir da pasta de trabalho: `address = "0.0.0.0"`, `port = 8510` (aberto na rede, sem login, por decisão de uso); esconde detalhes de erro e o menu de desenvolvedor de quem olha a tela, desliga telemetria. Opções `--server.*` na linha de comando têm prioridade sobre ele, então o serviço não passa nenhuma.
- **`deploy/odoo-dash.service`** — cópia versionada da unit do systemd. Ao mudar a original, atualize a cópia.

Fluxo que exige atenção:
- **Dois DataFrames filtrados:** `df_filtered` (todos os filtros) alimenta KPIs e gráficos; `df_ano_completo` usa os mesmos `filtros_coluna` com `periodo=None` e só serve à "Evolução Mensal" (histórico completo). Filtro novo entra no dict `filtros_coluna` para valer nos dois.
- **Sem login:** o dashboard é aberto na rede, então não há usuário identificado. Não confie em cabeçalhos como `X-Auth-User`: qualquer cliente pode enviá-los. O botão de coleta vale para todos; o intervalo mínimo em `disparar_coleta()` é a proteção.
- **Auto-refresh:** o checkbox (ligado por padrão) ativa o fragmento `vigiar_atualizacoes`, que a cada `INTERVALO_VERIFICACAO_S` (10 s) só compara `assinatura_dados()` (mtime do CSV, coleta em andamento, intervalo mínimo liberado e data atual, para a virada do dia) com a do último rerun e chama `st.rerun(scope="app")` quando mudou. Não volte ao `time.sleep` + `st.rerun()`: ele redesenhava a tela inteira a cada 10 s por sessão aberta. Algo novo que deva atualizar a tela sozinho precisa entrar na assinatura.

## Produção

O dashboard roda como `odoo-dash.service` (systemd, `deploy/odoo-dash.service`) **direto desta pasta** (`WorkingDirectory=/home/suporte/helpdesk_dash`), em `0.0.0.0:8510`, **sem autenticação** (acesso direto `http://<ip>:8510`, inclusive pelo IP público, por decisão de uso). Qualquer arquivo salvo aqui entra no ar na próxima atualização da tela, mesmo fora da `main`. Valide (pytest + AppTest) antes de salvar mudanças em `dashboard_helpdesk.py`, `dados.py`, `graficos.py` e `coleta.py`. Mudanças em `.streamlit/config.toml` e na unit só valem após `sudo systemctl restart odoo-dash`.

Houve uma tentativa de publicar pelo gateway STOS (`/helpdesk/` com login do STOS, Streamlit só em `127.0.0.1`). Ela foi revertida em 04/12/2026 porque a diretoria precisa acessar sem login. Se voltar a ser pedida, o bloco do nginx e a liberação por IP da TV (`satisfy any`) estão em `/opt/stos/gateway-nginx/stos-locations.inc.bak-20261204-100928-com-helpdesk-antes-reverter` (seção 3.8).

O `run_coletor.sh` usa `umask 027`, e a unit usa `UMask=0027`: CSV, `.bak`, logs e screenshots não ficam legíveis por outros usuários. Os screenshots em `logs_coletor/` são apagados depois de 30 dias (`RETENCAO_SCREENSHOTS_DIAS`).

## Pontos de atenção

- Valores de estágio são literais em maiúsculas: `"CONCLUÍDO"`, `"CANCELADO"`; qualquer outro estágio conta como "Em Aberto". Gráficos de manutenção filtram `Tarefa == "MANUTENÇÃO REMOTA"`. `Marcadores` representa o contrato.
- Use `width="stretch"` em `st.plotly_chart`; `use_container_width` está descontinuado na versão instalada do Streamlit.
- `horas_uteis_entre` é só a versão escalar de `horas_uteis_serie`; em DataFrame use sempre a vetorizada. Não volte a usar `df.apply` linha a linha em `preparar_dados()` (era ~1 s; vetorizado é ~0,03 s).
- Peculiaridades do Odoo que o coletor já trata:
  - não use `wait_for_load_state("networkidle")`, porque o longpolling do Odoo nunca deixa a rede ociosa (use `aguardar_odoo()`);
  - o checkbox do cabeçalho da lista é desenhado por CSS (label de tamanho 0), então o clique vai na célula `th`;
  - o usuário tem um favorito padrão aplicado ao abrir a tela, que pode fechar o dropdown de Favoritos durante o re-render. Por isso há o retry, e depois a checagem de que só o favorito desejado está ativo.
- A exportação do Odoo gera linhas de continuação, sem `Número do Chamado`, para campos multivalorados como "Atrasos"; `preparar_dados()` as descarta.
- O favorito "Chamados 2026" é do ano corrente: na virada do ano é preciso criar o novo no Odoo e atualizar `ODOO_FAVORITO`.
- `helpdesk.ticket.csv` é gerado pelo coletor e está no `.gitignore`. Colunas: `Número do Chamado`, `Título`, `Tarefa`, `Usuário Atribuído`, `Projeto`, `Estágio`, `Prioridade`, `Criado em`, `Última Atualização de Estágio`, `SLA Deadline`, `Horas Planejadas`, `Horas Totais`, `Horas Restantes`, `Atrasos`, `Motivo do Chamado`, `Marcadores`; datas em `YYYY-MM-DD HH:MM:SS`.
