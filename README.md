# Dashboard Odoo 📊

Aplicação em **Streamlit** para monitorar e analisar chamados de helpdesk a partir de um arquivo `helpdesk.ticket.csv`, com filtros dinâmicos e KPIs em tempo real. [web:37][web:39]

## Funcionalidades

- Filtros por período, estágio, prioridade e usuário atribuído. [web:41]  
- KPIs de:
  - Total de chamados
  - Em aberto, concluídos e cancelados (com percentuais)
  - Percentual de chamados encerrados dentro do SLA (chamados ainda em aberto não entram na conta)
- Cálculo de tempo de resolução em **horas úteis** (seg–sex, 08h–17h).
- Gráficos interativos (Plotly) de:
  - Chamados por usuário
  - Top 10 contratos (marcadores)
  - Horas totais por usuário
  - Ranking de concluídos por usuário
  - Top 10 motivos de chamados
  - Chamados por dia da semana
  - Usuários e contratos de “Manutenção Remota”
  - Evolução mensal de chamados (histórico completo).
- Exportação do dataset filtrado para CSV pela própria interface. [web:37]

## Acesso

Aberto na rede, sem login: `http://<ip-do-servidor>:8510`. O botão **☁️ Atualizar do Odoo agora** tem intervalo mínimo de 10 min entre coletas. O CSV exportado pela tela neutraliza células que o Excel abriria como fórmula.

## Modo TV

Para a tela de exibição contínua, acrescente `?tv=1` ao endereço (`http://<ip>:8510/?tv=1`). Nesse modo a barra lateral some, as letras ficam maiores e as páginas de gráficos ("Equipe", "Contratos e motivos", "Evolução") se alternam a cada 20 s, sem rolagem, em 1920×1080. Os filtros ficam no padrão (mês corrente, todos os estágios, prioridades e usuários).

## Tecnologias utilizadas

- Python 3.10+
- Streamlit
- Pandas
- NumPy
- Plotly (express e graph_objects) [web:39][web:43]

## Estrutura esperada dos dados

O projeto lê um arquivo `helpdesk.ticket.csv` com, pelo menos, as seguintes colunas (nomes podem ser ajustados no código):

- `Criado em`
- `Última Atualização de Estágio`
- `SLA Deadline`
- `Estágio`
- `Prioridade`
- `Usuário Atribuído`
- `Marcadores`
- `Motivo do Chamado`
- `Tarefa`
- `Horas Totais` [web:41]

As colunas de data devem estar em um formato legível pelo `pandas.to_datetime` (por exemplo, `YYYY-MM-DD HH:MM:SS`). [web:29]

## Coleta automática do CSV (Odoo)

O `helpdesk.ticket.csv` é baixado automaticamente do Odoo por `coletor_odoo.py` (Playwright, sem API), que reproduz o caminho manual: Help Desk → equipe → favorito → lista → selecionar todos → Ação → Exportar (CSV, modelo salvo).

- Agendado no cron às **08:00** e **14:30**, de segunda a sexta, via `run_coletor.sh`.
- **Disparo manual pela web:** botão **☁️ Atualizar do Odoo agora** na barra lateral do dashboard (intervalo mínimo de 10 min entre coletas). A coleta roda em segundo plano (~30 s) e a tela se atualiza sozinha. A barra lateral mostra a data dos dados e avisa se a última coleta falhou.
- Configuração e credenciais no arquivo `.env` (não versionado): `ODOO_URL`, `ODOO_USUARIO`, `ODOO_SENHA`, `ODOO_EQUIPE`, `ODOO_FAVORITO`, `ODOO_MODELO_EXPORTACAO`.
- O CSV só é substituído se o download vier com as colunas esperadas; o anterior fica em `helpdesk.ticket.csv.bak`.
- Log em `coletor_odoo.log`. Em caso de falha, um screenshot da tela vai para `logs_coletor/`.
- Execução manual: `./run_coletor.sh` (ou `./run_coletor.sh --debug` para screenshot de cada etapa).

Na virada do ano, crie no Odoo o favorito do novo ano e atualize `ODOO_FAVORITO` no `.env`.
