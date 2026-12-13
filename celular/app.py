"""
Sistema Fotográfico - app do celular.

Mostra a agenda, os clientes, as plataformas e os avisos que o PC grava no resumo.json
(na pasta da nuvem) e manda para o PC os pedidos feitos no celular: trabalho novo,
cliente novo, remarcar/cancelar/não compareci e alterações. O PC aplica ao abrir.
"""

import os
import threading
import webbrowser
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import NoTransition, ScreenManager

from nucleo import armazenamento as arm
from nucleo import dados
from nucleo.config import DROPBOX_APP_KEY, NOME_APP, NOMES_SERVICO, ONEDRIVE_CLIENT_ID, PASTA_REMOTA, Config
from nucleo.fila import Fila, Resumo
from ui.componentes import Botao, TelaCarregando, caminho, rotulo
from ui.tema import Tema, pintar_barras_do_android
from ui.telas import (Pergunta, TelaAgenda, TelaClienteNovo, TelaClientes, TelaConfig, TelaInicio, TelaLivres,
                      TelaNovo, TelaPlataforma, TelaPlataformas, TelaTrabalho)

LabelBase.register(name="Inter",
                   fn_regular=caminho("fontes", "Inter-Regular.ttf"),
                   fn_bold=caminho("fontes", "Inter-SemiBold.ttf"))

# Para onde o botão "voltar" do Android leva em cada tela
VOLTAR = {"trabalho": "agenda", "novo": "agenda", "cliente_novo": "clientes", "plataforma": "plataformas",
          "livres": "inicio", "config": "inicio"}


def log(msg):
    try:
        import __main__
        __main__.log(msg)
    except Exception:
        pass


class SistemaFotograficoApp(App):
    title = NOME_APP

    def build(self):
        try:
            self.config_app = Config(self.user_data_dir)
            self.tema = Tema(self.config_app.tema)
            Window.clearcolor = self.tema["fundo"]
            self.raiz = FloatLayout()
            self.carregando = TelaCarregando(self.tema)
            self.raiz.add_widget(self.carregando)
            Clock.schedule_once(self._montar_depois, 0.15)
            return self.raiz
        except Exception:
            import traceback
            return tela_de_erro(traceback.format_exc(), self.user_data_dir)

    def _montar_depois(self, _dt):
        try:
            self._montar()
        except Exception:
            import traceback
            self.raiz.clear_widgets()
            self.raiz.add_widget(tela_de_erro(traceback.format_exc(), self.user_data_dir))

    def _montar(self):
        log("montando telas")
        self.fila = Fila(self.user_data_dir)
        self.resumo = Resumo(self.user_data_dir)
        self.criar_nuvem()
        self._sincronizando = False
        self.ultimo_erro = ""
        self.ultima_sinc = self.config_app.dados.get("ultima_sinc")
        self.visao = self._calcular_visao()
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._tecla)
        self._montar_telas("inicio")
        Clock.schedule_once(lambda dt: self.sincronizar(), 0.6)
        Clock.schedule_once(lambda dt: self.verificar_atualizacao(), 3)
        Clock.schedule_once(lambda dt: self._permissao_lembretes(), 2)

    def _montar_telas(self, abrir):
        self.tema = Tema(self.config_app.tema)
        Window.clearcolor = self.tema["fundo"]
        pintar_barras_do_android(self.tema)
        if getattr(self, "carregando", None) is not None:
            self.carregando.parar()
            self.carregando = None
        self.raiz.clear_widgets()
        self.telas = ScreenManager(transition=NoTransition())
        self.t_inicio = TelaInicio(self)
        self.t_agenda = TelaAgenda(self)
        self.t_trabalho = TelaTrabalho(self)
        self.t_novo = TelaNovo(self)
        self.t_cliente_novo = TelaClienteNovo(self)
        self.t_clientes = TelaClientes(self)
        self.t_plataformas = TelaPlataformas(self)
        self.t_plataforma = TelaPlataforma(self)
        self.t_livres = TelaLivres(self)
        self.t_config = TelaConfig(self)
        for t in (self.t_inicio, self.t_agenda, self.t_trabalho, self.t_novo, self.t_cliente_novo, self.t_clientes,
                  self.t_plataformas, self.t_plataforma, self.t_livres, self.t_config):
            self.telas.add_widget(t)
        self.raiz.add_widget(self.telas)
        self.atualizar_telas()
        self.telas.current = abrir

    # -- navegação -------------------------------------------------------------
    def ir(self, nome):
        atual = self.telas.current
        if nome == "novo" and atual != "cliente_novo":
            self.t_novo.preparar()
        if nome == "cliente_novo":
            self.t_cliente_novo.preparar("novo" if atual == "novo" else "clientes")
        if nome == "config":
            self.t_config.atualizar()
        if nome == "livres":
            self.t_livres.atualizar()
        self.telas.current = nome

    def novo_trabalho(self, dia=None, cliente=None):
        self.t_novo.preparar(dia)
        self.telas.current = "novo"
        if cliente:
            self.t_novo.segmento.escolher("part", avisar=True)
            self.t_novo.escolher_cliente_novo(cliente)

    def abrir_trabalho(self, tr):
        self.t_trabalho.abrir(tr)
        self.telas.current = "trabalho"

    def abrir_plataforma(self, p):
        self.t_plataforma.abrir(p)
        self.telas.current = "plataforma"

    def _tecla(self, _janela, tecla, *_):
        if tecla == 27:                       # botão voltar do Android
            atual = self.telas.current
            if atual == "cliente_novo":
                self.ir(self.t_cliente_novo.voltar_para)
                return True
            if atual in VOLTAR:
                self.telas.current = VOLTAR[atual]
                return True
            if atual != "inicio":
                self.ir("inicio")
                return True
        return False

    def mudar_tema(self, tema):
        if tema == self.config_app.tema:
            return
        self.config_app.tema = tema
        Clock.schedule_once(lambda dt: self._montar_telas("config"), 0)
        Clock.schedule_once(lambda dt: self.t_config.atualizar(), 0.05)

    def abrir_link(self, url):
        """WhatsApp, ligação e mapa: abre o app certo do celular."""
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            atividade = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = Intent(Intent.ACTION_DIAL if url.startswith("tel:") else Intent.ACTION_VIEW, Uri.parse(url))
            atividade.startActivity(intent)
        except Exception:
            webbrowser.open(url)

    # -- avisos ------------------------------------------------------------------
    def avisar(self, titulo, texto):
        Pergunta(self.tema, titulo, texto, [("OK", None, "normal")]).open()

    def perguntar(self, titulo, texto, botoes, conteudo=None):
        Pergunta(self.tema, titulo, texto, botoes, conteudo=conteudo).open()

    def mensagem(self, texto, segundos=2.5):
        t = self.tema
        b = Botao(texto, cor_fundo=t["texto"], cor_texto=t["fundo"], tam_texto=13, altura=44, raio=22,
                  size_hint=(None, None), width=min(Window.width - dp(40), dp(340)),
                  pos_hint={"center_x": 0.5, "y": 0.11})
        self.raiz.add_widget(b)
        Clock.schedule_once(lambda dt: self.raiz.remove_widget(b), segundos)

    def aviso_conexao(self):
        s = self.config_app.servico
        if s == "nenhum":
            return "Sincronização desligada. Escolha Dropbox ou OneDrive nos Ajustes para usar o app."
        if not self.nuvem.conectado():
            return f"Conecte o {NOMES_SERVICO[s]} nos Ajustes (engrenagem lá em cima) para ver os dados do PC."
        return ""

    # -- dados ---------------------------------------------------------------------
    def criar_nuvem(self):
        self.nuvem = arm.criar(self.config_app.servico, self.config_app, PASTA_REMOTA,
                               ONEDRIVE_CLIENT_ID, DROPBOX_APP_KEY)

    def _calcular_visao(self):
        resumo = self.resumo.ler()
        self.fila.enviados.limpar_confirmados(resumo)
        return dados.montar(resumo, self.fila.itens(), self.fila.enviados.itens())

    def atualizar_telas(self):
        self.visao = self._calcular_visao()
        self.agendar_lembretes()
        for tela in (self.t_inicio, self.t_agenda, self.t_clientes, self.t_plataformas):
            try:
                tela.atualizar()
            except Exception:
                import traceback
                log("ERRO AO ATUALIZAR TELA:\n" + traceback.format_exc())
                raise
        atual = self.telas.current
        if atual == "config":
            self.t_config.atualizar()
        elif atual == "livres":
            self.t_livres.atualizar()
        elif atual == "trabalho" and self.t_trabalho.tr is not None:
            # pega a versão nova do mesmo trabalho
            id_ = self.t_trabalho.tr.get("id")
            novo = next((x for x in self.visao["trabalhos"] if x.get("id") == id_), None)
            if novo:
                self.t_trabalho.abrir(novo)

    # -- lembretes (notificações) ---------------------------------------------------
    def agendar_lembretes(self):
        """Agenda no Android os avisos dos próximos trabalhos (troca os anteriores)."""
        from nucleo import lembretes, notificacoes
        try:
            lista = lembretes.calcular(self.visao, lembretes.ajustes(self.config_app.dados))
            self.lembretes_agendados = notificacoes.agendar(lista)
        except Exception:
            import traceback
            log("ERRO AO AGENDAR LEMBRETES:\n" + traceback.format_exc())

    def _permissao_lembretes(self):
        """Android 13+: pede uma vez para mostrar notificações (se os lembretes estiverem ligados)."""
        from nucleo import lembretes, notificacoes
        if lembretes.ajustes(self.config_app.dados)["ligado"] and not self.config_app.dados.get("pediu_notificacao"):
            self.config_app.dados["pediu_notificacao"] = True
            try:
                self.config_app.salvar()
            except OSError:
                pass
            notificacoes.pedir_permissao()

    def enviar_pedido(self, pedido, texto):
        self.fila.adicionar(pedido)
        self.mensagem(texto, 3)
        self.atualizar_telas()
        self.sincronizar()

    # -- sincronização -------------------------------------------------------------
    def _paineis(self):
        return (self.t_inicio.painel, self.t_agenda.painel, self.t_plataformas.painel)

    def sincronizar(self, manual=False, depois=None):
        if self._sincronizando:
            return
        if not self.nuvem.conectado():
            for p in self._paineis():
                p.terminar()
            self.atualizar_telas()
            if manual:
                aviso = self.aviso_conexao()
                if aviso:
                    self.mensagem(aviso, 4)
            if depois:
                depois()
            return
        self._sincronizando = True
        for p in self._paineis():
            p.comecar()
        threading.Thread(target=self._sync, args=(self.nuvem, depois), daemon=True).start()

    def _sync(self, nuvem, depois):
        erro = ""
        try:
            self._marcar_pasta(nuvem)
            self.fila.enviar_todos(nuvem)
            self.resumo.atualizar(nuvem)
        except arm.ErroArmazenamento as e:
            erro = str(e)
        except Exception as e:
            log(f"erro na sincronização: {e!r}")
            erro = "Sem internet? Os pedidos ficam guardados no celular e vão depois."
        self._fim_sync(erro, depois)

    def _marcar_pasta(self, nuvem):
        """Grava celular.json na pasta da nuvem (uma vez por conta). Assim o PC acha a pasta mesmo
        quando o Dropbox guarda os arquivos do app em Apps/<nome do app>/."""
        chave = "marcou_pasta_" + self.config_app.servico
        if self.config_app.dados.get(chave):
            return
        import json
        from nucleo.versao import __version__
        info = {"app": NOME_APP, "versao": __version__, "conectado_em": datetime.now().isoformat(timespec="seconds")}
        nuvem.enviar("celular.json", json.dumps(info, ensure_ascii=False).encode("utf-8"))
        self.config_app.dados[chave] = True
        try:
            self.config_app.salvar()
        except OSError:
            pass

    @mainthread
    def _fim_sync(self, erro, depois):
        self._sincronizando = False
        self.ultimo_erro = erro
        if not erro:
            self.ultima_sinc = datetime.now().isoformat(timespec="seconds")
            self.config_app.dados["ultima_sinc"] = self.ultima_sinc
            try:
                self.config_app.salvar()
            except OSError:
                pass
        elif erro:
            self.mensagem(erro, 4)
        for p in self._paineis():
            p.terminar()
        self.atualizar_telas()
        if depois:
            depois()

    # -- ciclo de vida do Android ----------------------------------------------------
    def on_pause(self):
        return True

    def on_resume(self):
        # Voltando do segundo plano NÃO sincroniza sozinho: só ao abrir o app e quando
        # puxar a tela Início para baixo (pedido do usuário, 1.0.9).
        self.atualizar_telas()
        Clock.schedule_once(lambda dt: self.verificar_atualizacao(), 2)

    # -- atualização do app (Releases do GitHub) ---------------------------------------
    def nova_versao(self):
        """Versão mais nova já encontrada (fica guardada até instalar)."""
        from nucleo.atualizacao import versao_tupla
        from nucleo.versao import __version__
        info = self.config_app.dados.get("nova_versao")
        if info and versao_tupla(info.get("versao")) > versao_tupla(__version__):
            return info
        return None

    def verificar_atualizacao(self, manual=False):
        from nucleo import atualizacao
        if not manual and not atualizacao.precisa_verificar(self.config_app.dados):
            return

        def tarefa():
            from nucleo.http import Sessao
            from nucleo.versao import __version__
            try:
                info = atualizacao.verificar(Sessao(), __version__)
                erro = ""
            except Exception as e:
                info, erro = None, f"Não deu para conferir agora ({e.__class__.__name__})"
            self._fim_atualizacao(info, erro, manual)

        threading.Thread(target=tarefa, daemon=True).start()

    @mainthread
    def _fim_atualizacao(self, info, erro, manual):
        import time
        if not erro:
            self.config_app.dados["atualizacao_verificada"] = time.time()
            self.config_app.dados["nova_versao"] = info
            try:
                self.config_app.salvar()
            except OSError:
                pass
        if manual:
            self.mensagem(erro or (f"Versão {info['versao']} disponível!" if info else "O app já está atualizado"), 3)
        self.atualizar_telas()

    def atualizar_app(self):
        """Baixa o APK novo: o Android abre o download e pergunta se quer instalar."""
        info = self.nova_versao()
        if not info:
            self.mensagem("O app já está atualizado")
            return
        self.mensagem("Baixando… quando terminar, toque no aviso do download e em Instalar", 6)
        self.abrir_link(info["url"])


def tela_de_erro(texto_erro, pasta=None):
    """Mostra o erro na tela (em vez de o app fechar) e grava em erro.txt."""
    log("ERRO AO MONTAR A TELA:\n" + texto_erro)
    if pasta:
        try:
            with open(os.path.join(pasta, "erro.txt"), "w", encoding="utf-8") as f:
                f.write(texto_erro)
        except OSError:
            pass
    from kivy.uix.scrollview import ScrollView
    rolagem = ScrollView()
    lb = rotulo("O app encontrou um erro. Tire um print e mande:\n\n" + texto_erro, 12, (1, 1, 1, 1))
    rolagem.add_widget(lb)
    return rolagem
