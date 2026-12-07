"""Coleta automática do helpdesk.ticket.csv no Odoo (web scraping com Playwright).

Reproduz o caminho manual: login → Help Desk → equipe → favorito → lista →
selecionar todos → Ação → Exportar (CSV, modelo salvo) → download.

O arquivo baixado só substitui o helpdesk.ticket.csv depois de validado
(colunas esperadas e ao menos 1 chamado). O anterior fica em .bak.

Uso:
    python coletor_odoo.py            # coleta normal (headless)
    python coletor_odoo.py --debug    # salva screenshot de cada etapa em logs_coletor/

Configuração no .env (não versionado): ODOO_URL, ODOO_USUARIO, ODOO_SENHA,
ODOO_EQUIPE, ODOO_FAVORITO, ODOO_MODELO_EXPORTACAO.
"""

import argparse
import fcntl
import logging
import os
import shutil
import sys
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

import pandas as pd
from dotenv import load_dotenv
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_DESTINO = os.path.join(BASE_DIR, "helpdesk.ticket.csv")
CSV_BACKUP = CSV_DESTINO + ".bak"
from coleta import LOCK_PATH, LOG_PATH  # noqa: E402  (mesmos caminhos que o dashboard lê)
DIR_DEBUG = os.path.join(BASE_DIR, "logs_coletor")
RETENCAO_SCREENSHOTS_DIAS = 30  # screenshots podem conter dados do Odoo

# Colunas que o dashboard (dados.py) precisa
COLUNAS_OBRIGATORIAS = [
    "Criado em",
    "Última Atualização de Estágio",
    "SLA Deadline",
    "Estágio",
    "Prioridade",
    "Usuário Atribuído",
    "Marcadores",
    "Motivo do Chamado",
    "Tarefa",
    "Horas Totais",
]

TENTATIVAS = 3
TIMEOUT_PADRAO_MS = 60_000
TIMEOUT_DOWNLOAD_MS = 300_000  # exportar ~16 mil chamados pode demorar

log = logging.getLogger("coletor_odoo")


def configurar_log():
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    arquivo = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    arquivo.setFormatter(fmt)
    tela = logging.StreamHandler()
    tela.setFormatter(fmt)
    log.addHandler(arquivo)
    log.addHandler(tela)


def limpar_screenshots_antigos(pasta=DIR_DEBUG, dias=RETENCAO_SCREENSHOTS_DIAS):
    """Apaga screenshots com mais de `dias` dias. Retorna quantos apagou."""
    if not os.path.isdir(pasta):
        return 0
    limite = time.time() - dias * 86400
    apagados = 0
    for nome in os.listdir(pasta):
        caminho = os.path.join(pasta, nome)
        if nome.endswith(".png") and os.path.getmtime(caminho) < limite:
            os.remove(caminho)
            apagados += 1
    return apagados


def carregar_config():
    load_dotenv(os.path.join(BASE_DIR, ".env"))
    chaves = [
        "ODOO_URL", "ODOO_USUARIO", "ODOO_SENHA",
        "ODOO_EQUIPE", "ODOO_FAVORITO", "ODOO_MODELO_EXPORTACAO",
    ]
    faltando = [c for c in chaves if not os.getenv(c)]
    if faltando:
        raise SystemExit(f"Variáveis ausentes no .env: {', '.join(faltando)}")
    cfg = {c: os.environ[c] for c in chaves}
    cfg["ODOO_URL"] = cfg["ODOO_URL"].rstrip("/")
    return cfg


class Coletor:
    def __init__(self, page, cfg, debug=False):
        self.page = page
        self.cfg = cfg
        self.debug = debug
        self.passo = 0

    def etapa(self, descricao):
        self.passo += 1
        log.info("[%d] %s", self.passo, descricao)
        if self.debug:
            self.screenshot(f"{self.passo:02d}")

    def screenshot(self, nome):
        os.makedirs(DIR_DEBUG, mode=0o700, exist_ok=True)
        caminho = os.path.join(DIR_DEBUG, f"{datetime.now():%Y%m%d_%H%M%S}_{nome}.png")
        try:
            self.page.screenshot(path=caminho, full_page=True)
        except Exception:  # screenshot nunca deve derrubar a coleta
            return None
        return caminho

    def esperar(self, locator, mensagem_erro, timeout_ms=15_000):
        """Espera o elemento aparecer; se não aparecer, erro com mensagem clara."""
        try:
            locator.first.wait_for(state="visible", timeout=timeout_ms)
        except PlaywrightTimeout:
            raise RuntimeError(mensagem_erro) from None

    def aguardar_odoo(self):
        """Espera o Odoo terminar de processar (o bloqueio de tela some).

        Não usar "networkidle": o Odoo mantém um longpolling (/longpolling/poll)
        sempre aberto, então a rede nunca fica ociosa.
        """
        self.page.wait_for_load_state("domcontentloaded")
        self.page.locator(".o_blockUI").wait_for(state="detached")
        self.page.wait_for_timeout(800)  # tempo para o Odoo re-renderizar a view

    # ---- Passos ----
    def login(self):
        self.etapa("Abrindo tela de login")
        self.page.goto(f"{self.cfg['ODOO_URL']}/web/login")
        self.page.fill("input[name=login]", self.cfg["ODOO_USUARIO"])
        self.page.fill("input[name=password]", self.cfg["ODOO_SENHA"])
        self.page.click("button[type=submit]")
        try:
            self.page.wait_for_selector(".o_main_navbar", timeout=TIMEOUT_PADRAO_MS)
        except PlaywrightTimeout:
            alerta = self.page.locator(".alert-danger")
            motivo = alerta.inner_text().strip() if alerta.count() else "tela principal não carregou"
            raise RuntimeError(f"Falha no login: {motivo}")
        self.aguardar_odoo()

    def abrir_helpdesk(self):
        self.etapa("Abrindo menu de aplicativos → Help Desk")
        self.page.click(".o_menu_apps a.full")
        self.page.click('a.o_app[data-menu-xmlid="helpdesk_mgmt.helpdesk_ticket_main_menu"]')
        self.page.wait_for_selector(".o_kanban_view")
        self.aguardar_odoo()

    def abrir_equipe(self):
        equipe = self.cfg["ODOO_EQUIPE"]
        self.etapa(f"Abrindo chamados da equipe {equipe}")
        cartao = self.page.locator(".o_kanban_record").filter(has_text=equipe)
        self.esperar(cartao, f"Equipe '{equipe}' não encontrada no kanban do Help Desk")
        cartao.first.locator("button.oe_kanban_action_button").first.click()
        self.page.wait_for_selector(".o_control_panel .o_searchview")
        self.aguardar_odoo()

    def aplicar_favorito(self):
        favorito = self.cfg["ODOO_FAVORITO"]
        self.etapa(f"Aplicando favorito '{favorito}'")
        botao = self.page.locator(".o_favorite_menu button.o_dropdown_toggler_btn")
        item = self.page.locator(".o_favorite_menu a.dropdown-item").filter(has_text=favorito)
        # O usuário tem um favorito padrão que o Odoo aplica ao abrir a tela; se o
        # clique cair durante esse re-render, o menu fecha. Reabre até 3 vezes.
        for _ in range(3):
            if not item.first.is_visible():
                botao.click()
            try:
                item.first.wait_for(state="visible", timeout=5_000)
                break
            except PlaywrightTimeout:
                self.aguardar_odoo()
        self.esperar(item, f"Favorito '{favorito}' não encontrado (o nome mudou no Odoo?)")
        item.first.click()
        self.aguardar_odoo()

        # Garante que só o favorito desejado está ativo (nada de filtro padrão junto)
        facetas = [
            " ".join(t.split())
            for t in self.page.locator(".o_searchview_facet").all_inner_texts()
        ]
        if len(facetas) != 1 or favorito not in facetas[0]:
            raise RuntimeError(f"Filtros ativos inesperados: {facetas}")

    def mudar_para_lista(self):
        self.etapa("Mudando para visualização em lista")
        self.page.click("button.o_switch_view.o_list")
        self.page.wait_for_selector(".o_list_view")
        self.aguardar_odoo()

    def selecionar_todos(self):
        self.etapa("Selecionando todos os chamados")
        # O checkbox é desenhado via CSS (label::before/::after, com tamanho 0 no DOM),
        # então clicamos no centro da célula do cabeçalho, onde ele aparece.
        self.page.locator("thead th.o_list_record_selector").click()
        marcado = self.page.locator("thead th.o_list_record_selector input[type=checkbox]")
        if not marcado.is_checked():
            marcado.check(force=True)
        dominio = self.page.locator("a.o_list_select_domain")
        try:
            dominio.wait_for(state="visible", timeout=10_000)
            log.info("    %s", " ".join(dominio.inner_text().split()))
            dominio.click()
        except PlaywrightTimeout:
            # Aparece só quando há mais chamados que os da página; senão a página já é tudo
            log.info("    todos os chamados já cabem em uma página")
        self.aguardar_odoo()

    def exportar(self, destino_tmp):
        modelo = self.cfg["ODOO_MODELO_EXPORTACAO"]
        self.etapa("Ação → Exportar")
        self.page.locator(".o_cp_action_menus button.o_dropdown_toggler_btn").filter(
            has_text="Ação"
        ).click()
        self.page.locator(".o_cp_action_menus a.dropdown-item").filter(has_text="Exportar").click()
        dialogo = self.page.locator(".modal-dialog").filter(has=self.page.locator("#o_radioCSV"))
        dialogo.wait_for()

        self.etapa(f"Formato CSV, modelo '{modelo}'")
        dialogo.locator("#o_radioCSV").check()
        seletor_modelo = dialogo.locator("select.o_exported_lists_select")
        opcoes = [o.strip() for o in seletor_modelo.locator("option").all_inner_texts()]
        if modelo not in opcoes:
            raise RuntimeError(
                f"Modelo de exportação '{modelo}' não encontrado. Disponíveis: {opcoes}"
            )
        seletor_modelo.select_option(label=modelo)
        # Odoo carrega os campos do modelo após a seleção
        dialogo.locator(".o_export_field").first.wait_for()
        self.aguardar_odoo()

        self.etapa("Exportando e aguardando download")
        with self.page.expect_download(timeout=TIMEOUT_DOWNLOAD_MS) as info:
            dialogo.locator(".modal-footer button.btn-primary").filter(has_text="Exportar").click()
        download = info.value
        falha = download.failure()
        if falha:
            raise RuntimeError(f"Download falhou: {falha}")
        download.save_as(destino_tmp)
        log.info("    download salvo (%s)", download.suggested_filename)

    def executar(self, destino_tmp):
        self.page.set_default_timeout(TIMEOUT_PADRAO_MS)
        self.login()
        self.abrir_helpdesk()
        self.abrir_equipe()
        self.aplicar_favorito()
        self.mudar_para_lista()
        self.selecionar_todos()
        self.exportar(destino_tmp)


def validar_csv(caminho):
    df = pd.read_csv(caminho)
    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in df.columns]
    if faltando:
        raise RuntimeError(f"CSV exportado sem as colunas: {faltando}. Modelo de exportação mudou?")
    if df.empty:
        raise RuntimeError("CSV exportado está vazio")
    return len(df)


def substituir_csv(tmp, linhas_novas):
    if os.path.exists(CSV_DESTINO):
        try:
            linhas_antigas = len(pd.read_csv(CSV_DESTINO))
            if linhas_novas < linhas_antigas * 0.5:
                log.warning(
                    "Novo CSV tem bem menos chamados (%d) que o anterior (%d). "
                    "Mantendo o novo; o anterior está em %s",
                    linhas_novas, linhas_antigas, CSV_BACKUP,
                )
        except Exception:
            pass
        shutil.copy2(CSV_DESTINO, CSV_BACKUP)
    os.replace(tmp, CSV_DESTINO)  # atômico: o dashboard nunca lê arquivo pela metade


def coletar(cfg, debug):
    tmp = os.path.join(BASE_DIR, ".helpdesk.ticket.download.csv")
    ultimo_erro = None
    for tentativa in range(1, TENTATIVAS + 1):
        log.info("=== Coleta: tentativa %d de %d ===", tentativa, TENTATIVAS)
        with sync_playwright() as p:
            navegador = p.chromium.launch(headless=True)
            contexto = navegador.new_context(
                accept_downloads=True, locale="pt-BR", viewport={"width": 1600, "height": 1000}
            )
            page = contexto.new_page()
            coletor = Coletor(page, cfg, debug=debug)
            try:
                coletor.executar(tmp)
                linhas = validar_csv(tmp)
                substituir_csv(tmp, linhas)
                log.info("✔ helpdesk.ticket.csv atualizado: %d chamados", linhas)
                return True
            except Exception as erro:
                ultimo_erro = erro
                tela = coletor.screenshot(f"erro_tentativa{tentativa}")
                log.error("✘ Falha na etapa %d: %s%s", coletor.passo, erro,
                          f" (screenshot: {tela})" if tela else "")
            finally:
                contexto.close()
                navegador.close()
                if os.path.exists(tmp):
                    os.remove(tmp)
        if tentativa < TENTATIVAS:
            time.sleep(60 * tentativa)
    log.error("Coleta abortada após %d tentativas. Último erro: %s", TENTATIVAS, ultimo_erro)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--debug", action="store_true", help="screenshot de cada etapa")
    parser.add_argument("--origem", default="cron", help="quem disparou (cron, web, manual)")
    args = parser.parse_args()

    configurar_log()
    log.info("Coleta disparada (origem: %s)", args.origem)
    if apagados := limpar_screenshots_antigos():
        log.info("%d screenshot(s) com mais de %d dias apagado(s)", apagados, RETENCAO_SCREENSHOTS_DIAS)
    cfg = carregar_config()

    with open(LOCK_PATH, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.warning("Outra coleta já está em andamento; saindo.")
            return 0
        return 0 if coletar(cfg, args.debug) else 1


if __name__ == "__main__":
    sys.exit(main())
