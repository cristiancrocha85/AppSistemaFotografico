"""
As telas do app (iguais às aprovadas no quadro de design):
Início, Agenda, Trabalho, Novo trabalho, Novo cliente, Clientes, Plataformas, Plataforma,
Dias livres e Ajustes.
"""

import threading
import time
import webbrowser
from datetime import date, datetime, timedelta

from kivy.clock import Clock, mainthread
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.utils import escape_markup

from nucleo import armazenamento as arm
from nucleo import dados
from nucleo import lembretes
from nucleo.config import NOMES_SERVICO, NOMES_TEMA, PASTA_REMOTA, SERVICOS, TEMAS, TESTE, TIPOS_EVENTO_PADRAO
from nucleo.fila import DESCRICAO_ACAO, SITUACOES, criar_alteracao, criar_cliente, criar_situacao, criar_trabalho
from nucleo.valores import (DIAS_SEMANA, MESES, data_br, data_curta, data_iso, data_longa, formatar,
                            formatar_curto, somente_numeros)
from nucleo.versao import NOVIDADES, __version__

from .componentes import (Botao, BotaoIcone, Caixa, Campo, GrupoChips, Icone, PainelAtualizavel, Segmentado,
                          Tocavel, caminho, fundo, rotulo, rotulo_linha)
from .tema import CORES_PLATAFORMA


def esc(t):
    return escape_markup(str(t or ""))


def quando_texto(iso):
    """'agora', 'há 5 min', 'há 2 h', 'ontem 18:40'..."""
    if not iso:
        return "nunca"
    try:
        q = datetime.fromisoformat(str(iso)[:19])
    except ValueError:
        return str(iso)
    seg = (datetime.now() - q).total_seconds()
    if seg < 60:
        return "agora"
    if seg < 3600:
        return f"há {int(seg // 60)} min"
    if seg < 6 * 3600:
        return f"há {int(seg // 3600)} h"
    if q.date() == date.today():
        return f"hoje {q:%H:%M}"
    if q.date() == date.today() - timedelta(days=1):
        return f"ontem {q:%H:%M}"
    return f"{q:%d/%m %H:%M}"


def cor_plataforma(app, nome):
    nomes = [p.get("nome") for p in app.visao["plataformas"]]
    i = nomes.index(nome) if nome in nomes else len(nomes)
    return app.tema[CORES_PLATAFORMA[i % len(CORES_PLATAFORMA)]]


def cor_do_trabalho(app, t):
    return app.tema["roxo"] if t.get("particular") else cor_plataforma(app, t.get("plataforma"))


def quem(t):
    return f"Particular · {t.get('cliente') or '?'}" if t.get("particular") else (t.get("plataforma") or "—")


# ---------------------------------------------------------------------------
# Peças comuns
# ---------------------------------------------------------------------------
def selo(texto, cor, cor_fundo, tam=10):
    caixa = BoxLayout(size_hint=(None, None), height=dp(20), padding=(dp(7), 0))
    fundo(caixa, cor_fundo, dp(6))
    lb = rotulo_linha(texto, tam, cor, negrito=True, alinhar="center")
    caixa.add_widget(lb)
    lb.texture_update()
    caixa.width = lb.texture_size[0] + dp(16)
    return caixa


def selo_teste(t):
    return selo("TESTE", t["pendente"], t["pendente_claro"], 11)


def navegacao(app, atual):
    t = app.tema
    nav = GridLayout(cols=4, size_hint_y=None, height=dp(68), padding=(dp(6), dp(6)))
    fundo(nav, t["nav"], 0)

    def item(nome, icone, destino):
        cor = t["verde_txt"] if atual == destino else t["fraco"]
        caixa = Tocavel(ao_tocar=lambda: app.ir(destino), orientation="vertical", spacing=dp(2))
        caixa.add_widget(Widget())
        caixa.add_widget(Icone(icone, cor, 24, pos_hint={"center_x": 0.5}))
        caixa.add_widget(rotulo_linha(nome, 11, cor, negrito=atual == destino, alinhar="center",
                                      size_hint_y=None, height=dp(16)))
        caixa.add_widget(Widget())
        return caixa

    nav.add_widget(item("Início", "inicio", "inicio"))
    nav.add_widget(item("Agenda", "agenda", "agenda"))
    nav.add_widget(item("Plataformas", "plataformas", "plataformas"))
    nav.add_widget(item("Clientes", "clientes", "clientes"))
    return nav


def topo_com_voltar(app, titulo, voltar_para, direita=None):
    """voltar_para: nome da tela, ou uma função que devolve o nome (quando depende de onde veio)."""
    t = app.tema
    topo = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4), padding=(dp(4), dp(4), dp(12), dp(4)))
    destino = voltar_para if callable(voltar_para) else (lambda: voltar_para)
    topo.add_widget(BotaoIcone("voltar", t["texto"], ao_tocar=lambda: app.ir(destino()), area=44,
                               pos_hint={"center_y": 0.5}))
    topo.add_widget(rotulo_linha(titulo, 18, t["texto"], negrito=True))
    if direita is not None:
        topo.add_widget(direita)
    elif TESTE:
        topo.add_widget(rotulo_linha("TESTE", 11, t["pendente"], negrito=True, alinhar="right",
                                     size_hint_x=None, width=dp(50)))
    return topo


def rotulo_secao(texto, t):
    return rotulo(texto.upper(), 11, t["fraco"], negrito=True, altura=22)


def cartao(t, destaque=False, **kw):
    kw.setdefault("padding", dp(14))
    kw.setdefault("spacing", dp(6))
    if destaque:
        return Caixa(t["verde_claro"], 16, borda=t["destaque_borda"], **kw)
    return Caixa(t["card"], 16, borda=t["borda"], **kw)


def linha_valor(nome, valor, t, cor=None, negrito=False, altura=24, tam=14):
    ln = BoxLayout(size_hint_y=None, height=dp(altura))
    ln.add_widget(rotulo_linha(nome, tam, t["fraco"]))
    ln.add_widget(rotulo_linha(valor, tam, cor or t["texto"], negrito=negrito, alinhar="right"))
    return ln


def bloco_data(dia: date, t, destaque=False):
    caixa = BoxLayout(orientation="vertical", size_hint=(None, None), size=(dp(46), dp(48)), padding=(0, dp(4)))
    fundo(caixa, t["verde"] if destaque else t["card2"], dp(12), None if destaque else t["borda"])
    cor = t["sobre_verde"] if destaque else t["texto"]
    caixa.add_widget(rotulo_linha(DIAS_SEMANA[dia.weekday()], 10, t["sobre_verde"] if destaque else t["fraco"],
                                  negrito=True, alinhar="center"))
    caixa.add_widget(rotulo_linha(f"{dia.day:02d}", 18, cor, negrito=True, alinhar="center"))
    return caixa


def linha_trabalho(app, tr, ao_tocar=None, apagado=False):
    """Uma linha da lista de trabalhos: barra colorida, dia, nome, plataforma/cliente e etiquetas."""
    t = app.tema
    hoje = app.visao["hoje"]
    linha = Tocavel(ao_tocar=ao_tocar or (lambda: app.abrir_trabalho(tr)), size_hint_y=None, height=dp(62),
                    spacing=dp(10), padding=(dp(8), dp(6), dp(10), dp(6)))
    fundo(linha, t["card"], dp(14), t["borda"])
    barra = Widget(size_hint_x=None, width=dp(4))
    fundo(barra, t["barra"] if apagado else cor_do_trabalho(app, tr), dp(2))
    linha.add_widget(barra)
    d = tr["_data"]
    col = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(36))
    col.add_widget(rotulo_linha(DIAS_SEMANA[d.weekday()] if d else "", 10, t["fraco2"] if apagado else t["fraco"],
                                negrito=True, alinhar="center"))
    col.add_widget(rotulo_linha(f"{d.day:02d}" if d else "--", 17, t["fraco"] if apagado else t["texto"],
                                negrito=True, alinhar="center"))
    linha.add_widget(col)
    meio = BoxLayout(orientation="vertical")
    meio.add_widget(rotulo_linha(esc(tr.get("evento")), 14, t["fraco"] if apagado else t["texto"], negrito=True))
    sub = f"{tr.get('horario', '')} · {esc(quem(tr))}"
    if tr.get("pendente"):
        sub = f"[color={t.h('pendente')}]{esc(tr['pendente'])}[/color]"
    meio.add_widget(rotulo_linha(sub, 12, t["fraco2"] if apagado else t["fraco"]))
    linha.add_widget(meio)
    status = tr.get("status")
    if d == hoje and status not in dados.PARADOS:
        linha.add_widget(selo("HOJE", t["sobre_verde"], t["verde"]))
    elif apagado:
        linha.add_widget(selo("REALIZADO", t["ok"], t["ok_claro"]))
    elif status in dados.PARADOS:
        linha.add_widget(selo(status.upper()[:14], t["erro"] if status != "Aguardando Remarcação" else t["pendente"],
                              t["erro_claro"] if status != "Aguardando Remarcação" else t["pendente_claro"]))
    return linha


class Pergunta(ModalView):
    """Caixa com uma pergunta e botões."""

    def __init__(self, tema, titulo, texto, botoes, conteudo=None, **kw):
        super().__init__(size_hint=(0.92, None), auto_dismiss=False, background_color=(0, 0, 0, 0),
                         overlay_color=(0, 0, 0, 0.6), **kw)
        caixa = Caixa(tema["card"], 18, padding=dp(18), spacing=dp(10))
        caixa.add_widget(rotulo(titulo, 17, tema["texto"], negrito=True))
        if texto:
            caixa.add_widget(rotulo(texto, 14, tema["fraco"]))
        if conteudo is not None:
            caixa.add_widget(conteudo)
        for (rot, acao, estilo) in botoes:
            cores = {"principal": (tema["verde"], tema["sobre_verde"]),
                     "perigo": (tema["erro_claro"], tema["erro"]),
                     "normal": (tema["card2"], tema["texto"])}[estilo]

            def tocar(a=acao):
                if a is not None and a() is False:       # a ação pode pedir para não fechar (erro no campo)
                    return
                self.dismiss()
            caixa.add_widget(Botao(rot, ao_tocar=tocar, cor_fundo=cores[0], cor_texto=cores[1]))
        caixa.bind(height=lambda w, h: setattr(self, "height", h))
        self.add_widget(caixa)


def tela_com_rolagem(nome, app, com_nav=None, topo=None):
    """Screen com (topo) + rolagem + (barra de navegação). Devolve (screen, conteudo)."""
    tela = Screen(name=nome)
    raiz = BoxLayout(orientation="vertical")
    if topo is not None:
        raiz.add_widget(topo)
    rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
    c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10), padding=(dp(16), dp(8), dp(16), dp(24)))
    c.bind(minimum_height=c.setter("height"))
    rol.add_widget(c)
    raiz.add_widget(rol)
    if com_nav:
        raiz.add_widget(navegacao(app, com_nav))
    tela.add_widget(raiz)
    return tela, c, rol


# ---------------------------------------------------------------------------
# Início
# ---------------------------------------------------------------------------
class TelaInicio(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="inicio", **kw)
        self.app = app
        raiz = BoxLayout(orientation="vertical")
        self.painel = PainelAtualizavel(app.tema, ao_atualizar=lambda: app.sincronizar(manual=True))
        raiz.add_widget(self.painel)
        raiz.add_widget(navegacao(app, "inicio"))
        self.add_widget(raiz)

    def atualizar(self):
        app, t, v = self.app, self.app.tema, self.app.visao
        hoje = v["hoje"]
        c = self.painel.conteudo
        c.clear_widgets()

        # Cabeçalho: data, olá, ajustes
        topo = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        textos = BoxLayout(orientation="vertical")
        textos.add_widget(rotulo_linha(data_longa(hoje), 13, t["fraco"]))
        textos.add_widget(rotulo_linha("Sistema Fotográfico", 21, t["texto"], negrito=True))
        topo.add_widget(textos)
        if TESTE:
            topo.add_widget(BoxLayout(size_hint_x=None, width=dp(4)))
            s = selo_teste(t)
            s.pos_hint = {"center_y": 0.5}
            topo.add_widget(s)
        topo.add_widget(BotaoIcone("config", t["verde_txt"], ao_tocar=lambda: app.ir("config"), area=44,
                                   pos_hint={"center_y": 0.5}))
        c.add_widget(topo)

        nova = app.nova_versao()
        if nova:
            faixa = Caixa(t["verde_claro"], 16, borda=t["destaque_borda"], padding=dp(14), spacing=dp(6))
            faixa.add_widget(rotulo(f"Versão {esc(nova['versao'])} disponível", 15, t["verde_txt"], negrito=True))
            for n in nova.get("notas") or []:
                faixa.add_widget(rotulo(f"•  {esc(n)}", 12, t["texto"]))
            faixa.add_widget(Botao("Atualizar", ao_tocar=app.atualizar_app, cor_fundo=t["verde"],
                                   cor_texto=t["sobre_verde"], altura=44, tam_texto=14))
            c.add_widget(faixa)

        aviso = app.aviso_conexao()
        if aviso:
            a = cartao(t)
            a.add_widget(rotulo(aviso, 13, t["pendente"]))
            c.add_widget(a)
        elif not v["gerado_em"]:
            a = cartao(t)
            a.add_widget(rotulo("Ainda não chegou nada do PC. Abra o Sistema Fotográfico no computador "
                                "(ele grava os dados na pasta da nuvem) e puxe esta tela para baixo.", 13, t["fraco"]))
            c.add_widget(a)

        # Evento de hoje
        de_hoje = dados.do_dia(v, hoje)
        for tr in de_hoje:
            card = Tocavel(ao_tocar=lambda x=tr: app.abrir_trabalho(x), orientation="vertical", size_hint_y=None,
                           padding=dp(14), spacing=dp(4))
            card.bind(minimum_height=card.setter("height"))
            fundo(card, t["verde_claro"], dp(16), t["destaque_borda"])
            cab = BoxLayout(size_hint_y=None, height=dp(18))
            cab.add_widget(rotulo_linha("EVENTO DE HOJE", 11, t["verde_txt"], negrito=True))
            cab.add_widget(rotulo_linha(tr.get("horario", ""), 12, t["verde_txt"], negrito=True, alinhar="right"))
            card.add_widget(cab)
            card.add_widget(rotulo(esc(tr.get("evento")), 17, t["texto"], negrito=True))
            card.add_widget(rotulo(f"{esc(tr.get('tipo'))} · {esc(quem(tr))} · {esc(tr.get('local'))}", 13, t["fraco"]))
            c.add_widget(card)

        # Avisos (do PC + pedidos recusados)
        avisos = list(v["avisos"])
        for p in v["pedidos_com_erro"]:
            avisos.insert(0, {"titulo": f"O PC recusou: {DESCRICAO_ACAO.get(p.get('acao'), 'pedido')}",
                              "texto": p["erro"], "cor": "erro"})
        if avisos:
            card = cartao(t, spacing=dp(6))
            card.add_widget(rotulo_linha(f"AVISOS · {len(avisos)}", 11, t["pendente"], negrito=True,
                                         size_hint_y=None, height=dp(18)))
            for av in avisos[:6]:
                cor = av.get("cor", "pendente")
                cor = cor if cor in ("erro", "pendente", "roxo", "azul", "ok") else "pendente"
                ln = BoxLayout(orientation="vertical", size_hint_y=None, padding=(dp(10), dp(6)), spacing=dp(1))
                ln.bind(minimum_height=ln.setter("height"))
                fundo(ln, t[cor + "_claro"], dp(10))
                ln.add_widget(rotulo(esc(av.get("titulo")), 13, t[cor], negrito=True))
                if av.get("texto"):
                    ln.add_widget(rotulo(esc(av.get("texto")), 12, t["fraco"]))
                card.add_widget(ln)
            c.add_widget(card)

        # Próximo evento
        prox = dados.proximos(v, hoje, 1)
        if prox:
            tr = prox[0]
            dias = (tr["_data"] - hoje).days
            card = Tocavel(ao_tocar=lambda: app.abrir_trabalho(tr), size_hint_y=None, height=dp(80), spacing=dp(12),
                           padding=dp(14))
            fundo(card, t["card"], dp(16), t["borda"])
            card.add_widget(bloco_data(tr["_data"], t))
            meio = BoxLayout(orientation="vertical")
            meio.add_widget(rotulo_linha(f"PRÓXIMO EVENTO · {'AMANHÃ' if dias == 1 else f'EM {dias} DIAS'}", 11,
                                         t["fraco"], negrito=True))
            meio.add_widget(rotulo_linha(esc(tr.get("evento")), 15, t["texto"], negrito=True))
            meio.add_widget(rotulo_linha(f"{esc(tr.get('tipo'))} · {esc(quem(tr))}", 12, t["fraco"]))
            card.add_widget(meio)
            c.add_widget(card)

        # Vendas do mês
        f = v["financeiro"]
        if f:
            card = cartao(t, spacing=dp(8))
            cab = BoxLayout(size_hint_y=None, height=dp(18))
            nome_mes = MESES[hoje.month - 1].upper()
            cab.add_widget(rotulo_linha(f"VENDAS DE {nome_mes}", 11, t["fraco"], negrito=True))
            ant, atual = f.get("vendas_mes_anterior", 0), f.get("vendas_mes", 0)
            if ant:
                pct = round((atual - ant) / ant * 100)
                cab.add_widget(rotulo_linha(f"{'+' if pct >= 0 else ''}{pct}% vs mês anterior", 12,
                                            t["ok"] if pct >= 0 else t["erro"], negrito=True, alinhar="right"))
            card.add_widget(cab)
            card.add_widget(rotulo(formatar(atual), 28, t["verde_txt"], negrito=True, altura=38))
            por = f.get("por_plataforma") or {}
            total = sum(por.values()) or 1
            if por:
                barra = BoxLayout(size_hint_y=None, height=dp(8), spacing=dp(2))
                for nome, valor in por.items():
                    w = Widget(size_hint_x=max(valor / total, 0.02))
                    fundo(w, cor_plataforma(app, nome), dp(3))
                    barra.add_widget(w)
                card.add_widget(barra)
                leg = GridLayout(cols=2, size_hint_y=None, spacing=(dp(10), dp(2)))
                leg.bind(minimum_height=leg.setter("height"))
                for nome, valor in por.items():
                    cor = cor_plataforma(app, nome)
                    cor_hex = "#%02x%02x%02x" % tuple(int(x * 255) for x in cor[:3])
                    leg.add_widget(rotulo_linha(f"[color={cor_hex}]●[/color] {esc(nome)} {formatar_curto(valor)}", 12,
                                                t["fraco"], size_hint_y=None, height=dp(18)))
                card.add_widget(leg)
            gastos = f.get("gastos_mes", 0)
            ln = BoxLayout(size_hint_y=None, height=dp(22))
            ln.add_widget(rotulo_linha(f"Gastos [color={t.h('erro')}]{formatar(gastos)}[/color]", 12, t["fraco"]))
            ln.add_widget(rotulo_linha(f"Lucro [b][color={t.h('ok')}]{formatar(atual - gastos)}[/color][/b]", 12,
                                       t["fraco"], alinhar="right"))
            card.add_widget(ln)
            c.add_widget(card)

        # Saldo das plataformas + dias livres
        duas = GridLayout(cols=2, spacing=dp(12), size_hint_y=None)
        duas.bind(minimum_height=duas.setter("height"))
        s = dados.saldo_total(v)
        q1 = Tocavel(ao_tocar=lambda: app.ir("plataformas"), orientation="vertical", size_hint_y=None,
                     padding=dp(14), spacing=dp(3))
        q1.bind(minimum_height=q1.setter("height"))
        fundo(q1, t["card"], dp(16), t["borda"])
        q1.add_widget(rotulo("SALDO PLATAFORMAS", 11, t["fraco"], negrito=True))
        q1.add_widget(rotulo("LIBERADO", 10, t["ok"], negrito=True))
        q1.add_widget(rotulo(formatar(s["liberado"]), 18, t["ok"], negrito=True))
        q1.add_widget(rotulo("BLOQUEADO", 10, t["erro"], negrito=True))
        q1.add_widget(rotulo(formatar(s["bloqueado"]), 12, t["erro"], negrito=True))
        q1.add_widget(linha_valor("Total", formatar(s["total"]), t, tam=12, altura=20))
        duas.add_widget(q1)
        livres = dados.dias_livres(v, 1)[0]
        q2 = Tocavel(ao_tocar=lambda: app.ir("livres"), orientation="vertical", size_hint_y=None,
                     padding=dp(14), spacing=dp(3))
        q2.bind(minimum_height=q2.setter("height"))
        fundo(q2, t["card"], dp(16), t["borda"])
        q2.add_widget(rotulo("DIAS LIVRES", 11, t["fraco"], negrito=True))
        q2.add_widget(rotulo(f"{livres['livres']} em {MESES[hoje.month - 1][:3]}", 18, t["pendente"], negrito=True))
        n = len(livres["trabalhos"])
        q2.add_widget(rotulo(f"{n} trabalho{'s' if n != 1 else ''} no mês ›", 12, t["fraco"]))
        duas.add_widget(q2)
        c.add_widget(duas)

        # Fluxo de trabalho
        if v["fluxo"]:
            card = cartao(t, spacing=dp(8))
            card.add_widget(rotulo("FLUXO DE TRABALHO", 11, t["fraco"], negrito=True))
            grade = GridLayout(cols=max(min(len(v["fluxo"]), 4), 1), spacing=dp(6), size_hint_y=None, height=dp(62))
            cores = ["verde_txt", "pendente", "roxo", "ok", "azul"]
            for i, item in enumerate(v["fluxo"][:4]):
                cx = BoxLayout(orientation="vertical", padding=(dp(2), dp(6)))
                fundo(cx, t["card2"], dp(10))
                cx.add_widget(rotulo_linha(str(item.get("quantidade", 0)), 18, t[cores[i % len(cores)]], negrito=True,
                                           alinhar="center"))
                cx.add_widget(rotulo_linha(esc(item.get("etapa")), 10, t["fraco"], alinhar="center"))
                grade.add_widget(cx)
            card.add_widget(grade)
            c.add_widget(card)

        c.add_widget(rotulo(f"Atualizado pelo PC: {quando_texto(v['gerado_em'])} · puxe para baixo para atualizar",
                            11, t["fraco2"], alinhar="center"))


# ---------------------------------------------------------------------------
# Agenda
# ---------------------------------------------------------------------------
class CalendarioDeslizavel(GridLayout):
    """Grade do mês que troca de mês arrastando o dedo para o lado."""

    def __init__(self, ao_deslizar, **kw):
        super().__init__(**kw)
        self.ao_deslizar = ao_deslizar
        self.deslizou_em = 0.0

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.ud["calendario_inicio"] = touch.pos
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        inicio = touch.ud.get("calendario_inicio")
        if inicio and not touch.ud.get("calendario_deslizou"):
            dx, dy = touch.x - inicio[0], touch.y - inicio[1]
            if abs(dx) > dp(45) and abs(dx) > abs(dy) * 1.5:
                touch.ud["calendario_deslizou"] = 1 if dx < 0 else -1      # para a esquerda = próximo mês
                self.deslizou_em = time.time()
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        passo = touch.ud.pop("calendario_deslizou", None)
        if passo:
            touch.ud.pop("calendario_inicio", None)
            Clock.schedule_once(lambda dt: self.ao_deslizar(passo), 0)
            return True
        return super().on_touch_up(touch)


class TelaAgenda(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="agenda", **kw)
        self.app = app
        hoje = date.today()
        self.ano, self.mes = hoje.year, hoje.month
        self.filtro = "todos"
        raiz = BoxLayout(orientation="vertical")
        self.painel = PainelAtualizavel(app.tema, ao_atualizar=None)   # puxar para atualizar só no Início
        raiz.add_widget(self.painel)
        raiz.add_widget(navegacao(app, "agenda"))
        self.add_widget(raiz)

    def _mudar_mes(self, passo):
        m = self.mes + passo
        self.ano, self.mes = (self.ano + (m - 1) // 12, (m - 1) % 12 + 1)
        self.atualizar()

    def _ir_para_mes(self, ano, mes):
        self.ano, self.mes = ano, mes
        self.atualizar()

    def _escolher_mes(self):
        """Lista de meses (6 para trás, 18 para frente) com quantos trabalhos cada um tem."""
        app, t, v = self.app, self.app.tema, self.app.visao
        hoje = v["hoje"]
        corpo = GridLayout(cols=3, spacing=dp(6), size_hint_y=None)
        corpo.bind(minimum_height=corpo.setter("height"))
        janela = {}
        for k in range(-6, 18):
            m = hoje.month - 1 + k
            ano, mes = hoje.year + m // 12, m % 12 + 1
            n = sum(1 for tr in dados.do_mes(v, ano, mes) if tr.get("status") not in dados.PARADOS)
            atual = (ano, mes) == (self.ano, self.mes)
            texto = f"{MESES[mes - 1][:3].capitalize()} {str(ano)[2:]}" + (f"\n[size=11sp]{n} trab.[/size]" if n else "")
            corpo.add_widget(Botao(texto, ao_tocar=lambda a=ano, mm=mes: (janela["p"].dismiss(), self._ir_para_mes(a, mm)),
                                   cor_fundo=t["verde"] if atual else (t["card2"] if n else t["card"]),
                                   cor_texto=t["sobre_verde"] if atual else (t["texto"] if n else t["fraco"]),
                                   borda=None if atual else t["borda"], altura=52, tam_texto=13))
        rol = ScrollView(do_scroll_x=False, size_hint_y=None, height=dp(330))
        rol.add_widget(corpo)
        janela["p"] = Pergunta(t, "Ir para o mês", None, [("Fechar", None, "normal")], conteudo=rol)
        janela["p"].open()

    def _filtrar(self, f):
        self.filtro = f
        self.atualizar()

    def atualizar(self):
        app, t, v = self.app, self.app.tema, self.app.visao
        hoje = v["hoje"]
        c = self.painel.conteudo
        c.clear_widgets()

        cab = BoxLayout(size_hint_y=None, height=dp(48))
        cab.add_widget(rotulo_linha("Agenda", 22, t["texto"], negrito=True))
        cab.add_widget(Botao("+ Novo", ao_tocar=lambda: app.novo_trabalho(), cor_fundo=t["verde"],
                             cor_texto=t["sobre_verde"], altura=40, tam_texto=14, size_hint_x=None, width=dp(96),
                             pos_hint={"center_y": 0.5}))
        c.add_widget(cab)

        # Troca de mês: setas, arrastar o calendário para o lado, ou tocar no nome do mês
        nav = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        anterior = BoxLayout(size_hint_x=None, width=dp(48))
        fundo(anterior, t["card"], dp(12), t["borda"])
        anterior.add_widget(BotaoIcone("voltar", t["texto"], ao_tocar=lambda: self._mudar_mes(-1), area=48))
        nav.add_widget(anterior)
        nav.add_widget(Botao(f"{MESES[self.mes - 1].capitalize()} {self.ano}  ▾", ao_tocar=self._escolher_mes,
                             cor_fundo=t["card"], cor_texto=t["texto"], borda=t["borda"], altura=48, tam_texto=16))
        proximo = BoxLayout(size_hint_x=None, width=dp(48))
        fundo(proximo, t["card"], dp(12), t["borda"])
        proximo.add_widget(BotaoIcone("avancar", t["texto"], ao_tocar=lambda: self._mudar_mes(1), area=48))
        nav.add_widget(proximo)
        c.add_widget(nav)
        if (self.ano, self.mes) != (hoje.year, hoje.month):
            c.add_widget(Botao("Voltar para hoje", ao_tocar=lambda: self._ir_para_mes(hoje.year, hoje.month),
                               cor_fundo=(0, 0, 0, 0), cor_texto=t["verde_txt"], altura=30, tam_texto=13))

        # Calendário
        semana = GridLayout(cols=7, size_hint_y=None, height=dp(18))
        for d in DIAS_SEMANA:
            semana.add_widget(rotulo_linha(d, 10, t["fraco"], negrito=True, alinhar="center"))
        c.add_widget(semana)
        trabalhos_mes = dados.do_mes(v, self.ano, self.mes)
        por_dia = {}
        for tr in trabalhos_mes:
            if tr.get("status") not in dados.PARADOS:
                por_dia.setdefault(tr["_data"].day, []).append(tr)
        import calendar as _cal
        grade = CalendarioDeslizavel(self._mudar_mes, cols=7, spacing=dp(4), size_hint_y=None)
        grade.bind(minimum_height=grade.setter("height"))
        self._grade = grade
        primeiro = date(self.ano, self.mes, 1)
        for _ in range(primeiro.weekday()):
            grade.add_widget(Widget(size_hint_y=None, height=dp(40)))
        for dia in range(1, _cal.monthrange(self.ano, self.mes)[1] + 1):
            d = date(self.ano, self.mes, dia)
            tem = por_dia.get(dia)
            if d == hoje:
                cor_fundo, cor_txt, borda = t["verde"], t["sobre_verde"], None
            elif tem:
                cor_fundo, cor_txt, borda = t["card"], t["texto"], t["borda"]
            elif d < hoje:
                cor_fundo, cor_txt, borda = (0, 0, 0, 0), t["fraco2"], None
            else:
                cor_fundo, cor_txt, borda = (0, 0, 0, 0), t["pendente"], None
            cel = Tocavel(ao_tocar=(lambda x=d, lista=tem: self._tocar_dia(x, lista)), orientation="vertical",
                          size_hint_y=None, height=dp(40), padding=(0, dp(3)))
            fundo(cel, cor_fundo, dp(10), borda)
            cel.add_widget(rotulo_linha(str(dia), 13, cor_txt, negrito=bool(tem) or d == hoje, alinhar="center"))
            pontos = BoxLayout(size_hint_y=None, height=dp(6))
            pontos.add_widget(Widget())
            for tr in (tem or [])[:3]:
                p = Widget(size_hint=(None, None), size=(dp(5), dp(5)))
                fundo(p, t["sobre_verde"] if d == hoje else cor_do_trabalho(app, tr), dp(3))
                pontos.add_widget(p)
            pontos.add_widget(Widget())
            cel.add_widget(pontos)
            grade.add_widget(cel)
        c.add_widget(grade)
        c.add_widget(rotulo(f"[color={t.h('roxo')}]●[/color] Particular   [color={t.h('verde_txt')}]●[/color] Plataforma   "
                            f"[color={t.h('pendente')}]Amarelo[/color] = livre (toque para agendar)", 11, t["fraco"]))

        # Filtro
        filtros = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        for chave, nome in (("todos", "Todos"), ("plat", "Plataformas"), ("part", "Particulares")):
            ativo = chave == self.filtro
            filtros.add_widget(Botao(nome, ao_tocar=lambda k=chave: self._filtrar(k),
                                     cor_fundo=t["verde"] if ativo else t["card"],
                                     cor_texto=t["sobre_verde"] if ativo else t["fraco"],
                                     borda=None if ativo else t["borda"], altura=36, raio=18, tam_texto=13))
        c.add_widget(filtros)

        lista = [tr for tr in trabalhos_mes
                 if self.filtro == "todos" or (self.filtro == "part") == bool(tr.get("particular"))]
        lista.sort(key=lambda tr: (dados.realizado(tr, hoje), tr["_data"], tr.get("horario", "")))
        c.add_widget(rotulo_secao(f"Trabalhos de {MESES[self.mes - 1]}", t))
        if not lista:
            c.add_widget(rotulo("Nenhum trabalho neste mês.", 13, t["fraco"]))
        for tr in lista:
            c.add_widget(linha_trabalho(self.app, tr, apagado=dados.realizado(tr, hoje)))

    def _tocar_dia(self, dia, lista):
        if time.time() - getattr(getattr(self, "_grade", None), "deslizou_em", 0) < 0.5:
            return                                   # foi um arrasto para trocar de mês, não um toque
        if lista:
            if len(lista) == 1:
                self.app.abrir_trabalho(lista[0])
            else:
                self.app.perguntar(f"{data_br(dia)}", "Qual trabalho?",
                                   [(f"{tr.get('horario')} · {esc(tr.get('evento'))}",
                                     (lambda x=tr: self.app.abrir_trabalho(x)), "normal") for tr in lista]
                                   + [("Novo trabalho neste dia", lambda: self.app.novo_trabalho(dia), "principal"),
                                      ("Fechar", None, "normal")])
        elif dia >= self.app.visao["hoje"]:
            self.app.novo_trabalho(dia)


# ---------------------------------------------------------------------------
# Trabalho (detalhe)
# ---------------------------------------------------------------------------
class TelaTrabalho(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="trabalho", **kw)
        self.app = app
        self.tr = None
        raiz = BoxLayout(orientation="vertical")
        raiz.add_widget(topo_com_voltar(app, "Trabalho", "agenda"))
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        self.rol = rol
        raiz.add_widget(rol)
        raiz.add_widget(navegacao(app, "agenda"))
        self.add_widget(raiz)

    def abrir(self, tr):
        self.tr = tr
        self.montar()
        self.rol.scroll_y = 1

    def montar(self):
        app, t, tr = self.app, self.app.tema, self.tr
        c = self.c
        c.clear_widgets()
        if tr is None:
            return
        d = tr["_data"]
        hoje = app.visao["hoje"]
        selos = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(6))
        if tr.get("particular"):
            selos.add_widget(selo("PARTICULAR", t["roxo"], t["roxo_claro"]))
        else:
            selos.add_widget(selo(esc(tr.get("plataforma") or "PLATAFORMA").upper()[:24], t["verde_txt"], t["verde_claro"]))
        selos.add_widget(selo(esc(tr.get("status") or "").upper()[:22], t["fraco"], t["card2"]))
        if isinstance(tr.get("id"), int):
            selos.add_widget(selo(f"Nº {tr['id']}", t["fraco"], t["card2"]))
        selos.add_widget(Widget())
        c.add_widget(selos)
        c.add_widget(rotulo(esc(tr.get("evento")), 22, t["texto"], negrito=True))
        dias = (d - hoje).days if d else 0
        quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias" if dias > 0 else f"há {-dias} dias"
        c.add_widget(rotulo(f"{data_longa(d)} · {tr.get('horario', '')} · {quando}", 14, t["fraco"]))
        if tr.get("pendente"):
            p = cartao(t)
            p.add_widget(rotulo(esc(tr["pendente"]), 13, t["pendente"], negrito=True))
            c.add_widget(p)

        info = cartao(t, spacing=dp(2), padding=(dp(14), dp(6)))
        info.add_widget(linha_valor("Tipo", esc(tr.get("tipo")), t))
        if tr.get("particular"):
            info.add_widget(linha_valor("Cliente", esc(tr.get("cliente")), t))
            if tr.get("prazo_entrega"):
                info.add_widget(linha_valor("Entrega", f"{tr['prazo_entrega']} dias após o evento", t))
        else:
            info.add_widget(linha_valor("Plataforma", esc(tr.get("plataforma")), t))
        info.add_widget(linha_valor("Local", esc(tr.get("local")), t))
        c.add_widget(info)

        # Atalhos
        cliente = self._cliente()
        atalhos = GridLayout(cols=3, spacing=dp(10), size_hint_y=None, height=dp(64))
        tel = (cliente or {}).get("telefone", "")
        atalhos.add_widget(Botao("WhatsApp", icone="whatsapp", tam_icone=18, ao_tocar=lambda: self._whatsapp(tel),
                                 cor_fundo=t["card"], cor_texto=t["ok"] if tel else t["fraco2"], borda=t["borda"],
                                 altura=64, tam_texto=12))
        atalhos.add_widget(Botao("Ligar", icone="telefone", tam_icone=18, ao_tocar=lambda: self._ligar(tel),
                                 cor_fundo=t["card"], cor_texto=t["texto"] if tel else t["fraco2"], borda=t["borda"],
                                 altura=64, tam_texto=12))
        atalhos.add_widget(Botao("Mapa", icone="mapa", tam_icone=18, ao_tocar=self._mapa,
                                 cor_fundo=t["card"], cor_texto=t["verde_txt"], borda=t["borda"], altura=64,
                                 tam_texto=12))
        c.add_widget(atalhos)

        # Fluxo, valores, contrato (só o que o PC mandou)
        fl = tr.get("fluxo")
        if fl:
            c.add_widget(rotulo_secao("Fluxo de trabalho", t))
            card = cartao(t, spacing=dp(8))
            barra = BoxLayout(size_hint_y=None, height=dp(6), spacing=dp(4))
            for i in range(fl.get("total", 5)):
                w = Widget()
                fundo(w, t["verde_txt"] if i <= fl.get("ordem", 0) else t["barra"], dp(3))
                barra.add_widget(w)
            card.add_widget(barra)
            card.add_widget(rotulo(f"{esc(fl.get('etapa'))} · etapa {fl.get('ordem', 0) + 1} de {fl.get('total', 5)}",
                                   15, t["texto"], negrito=True))
            if fl.get("situacao"):
                card.add_widget(rotulo(esc(fl["situacao"]), 13, t[fl.get("cor", "fraco")] if fl.get("cor") in
                                       ("erro", "pendente", "ok", "azul", "roxo") else t["fraco"]))
            card.add_widget(rotulo("Avançar a etapa: pelo PC (no próximo app dá para fazer por aqui).", 11, t["fraco2"]))
            c.add_widget(card)
        val = tr.get("valores")
        if val and val.get("total"):
            c.add_widget(rotulo_secao("Valores", t))
            card = cartao(t, spacing=dp(2), padding=(dp(14), dp(6)))
            card.add_widget(linha_valor("Total", formatar(val["total"]), t, negrito=True))
            card.add_widget(linha_valor("Sinal", formatar(val.get("sinal", 0)), t, cor=t["ok"]))
            restante = val["total"] - val.get("sinal", 0)
            card.add_widget(linha_valor("A receber", formatar(restante), t, cor=t["pendente"], negrito=True))
            parc = max(val.get("parcelas", 1), 1)
            card.add_widget(rotulo(f"Restante em {parc}x de {formatar(restante / parc)}"
                                   + (f" · {esc(val.get('forma'))}" if val.get("forma") else ""), 12, t["fraco"]))
            c.add_widget(card)
        con = tr.get("contrato")
        if con:
            c.add_widget(rotulo_secao("Contrato", t))
            card = cartao(t)
            cor = {"Assinado": "ok", "Enviado": "azul"}.get(con.get("situacao"), "pendente")
            card.add_widget(rotulo(f"Nº {esc(con.get('numero'))} · [color={t.h(cor)}]{esc(con.get('situacao'))}[/color]",
                                   15, t["texto"], negrito=True))
            c.add_widget(card)

        # Situação
        if isinstance(tr.get("id"), int):
            c.add_widget(rotulo_secao("Situação", t))
            grade = GridLayout(cols=2, spacing=dp(10), size_hint_y=None)
            grade.bind(minimum_height=grade.setter("height"))
            parado = tr.get("status") in dados.PARADOS
            opcoes = [("remarcar", "Remarcar", "texto"), ("aguardando", "Aguardando data", "pendente"),
                      ("cancelado", "Cancelado", "erro"), ("nao_compareci", "Não compareci", "cinza")]
            if parado:
                opcoes.append(("normal", "Voltar ao normal", "ok"))
            for chave, nome, cor in opcoes:
                grade.add_widget(Botao(nome, ao_tocar=lambda k=chave: self._situacao(k), cor_fundo=t["card"],
                                       cor_texto=t[cor], borda=t["borda"], altura=46, tam_texto=14))
            c.add_widget(grade)
            c.add_widget(Botao("Alterar horário, local ou nome", icone="editar", tam_icone=18,
                               ao_tocar=self._alterar, cor_fundo=t["card2"], cor_texto=t["verde_txt"],
                               borda=t["borda"], altura=46, tam_texto=14))
        else:
            c.add_widget(rotulo("Cadastrado pelo celular: as ações aparecem depois que o PC aplicar.", 12, t["fraco"]))

        if tr.get("observacao"):
            c.add_widget(rotulo_secao("Observações", t))
            card = cartao(t)
            card.add_widget(rotulo(esc(tr["observacao"]), 13, t["texto"]))
            c.add_widget(card)

    def _cliente(self):
        tr = self.tr
        if not tr.get("particular"):
            return None
        for cl in self.app.visao["clientes"]:
            if cl.get("id") == tr.get("cliente_id") or cl.get("nome") == tr.get("cliente"):
                return cl
        return None

    def _whatsapp(self, tel):
        if not tel:
            self.app.mensagem("Trabalho sem telefone de cliente")
            return
        self.app.abrir_link(f"https://wa.me/55{somente_numeros(tel)}")

    def _ligar(self, tel):
        if not tel:
            self.app.mensagem("Trabalho sem telefone de cliente")
            return
        self.app.abrir_link(f"tel:{somente_numeros(tel)}")

    def _mapa(self):
        from urllib.parse import quote
        local = self.tr.get("local") or ""
        if not local:
            self.app.mensagem("Trabalho sem local")
            return
        self.app.abrir_link("https://www.google.com/maps/search/?api=1&query=" + quote(local))

    def _situacao(self, chave):
        app, t, tr = self.app, self.app.tema, self.tr
        corpo = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        corpo.bind(minimum_height=corpo.setter("height"))
        nova = hora = None
        if chave == "remarcar":
            nova = Campo(t, hint_text="Nova data (dd/mm/aaaa)")
            hora = Campo(t, hint_text=f"Horário (vazio = {tr.get('horario', '')})")
            corpo.add_widget(nova)
            corpo.add_widget(hora)
        motivo = Campo(t, hint_text="Motivo (opcional)")
        corpo.add_widget(motivo)

        def confirmar():
            try:
                p = criar_situacao(tr, chave, nova.text if nova else "", hora.text if hora else "", motivo.text)
            except ValueError as e:
                app.mensagem(str(e))
                return False
            app.enviar_pedido(p, "Pedido enviado. O PC aplica ao abrir.")
            app.ir("agenda")
            return True

        app.perguntar(SITUACOES[chave], esc(tr.get("evento")), [("Confirmar", confirmar, "principal"),
                                                                ("Cancelar", None, "normal")], conteudo=corpo)

    def _alterar(self):
        app, t, tr = self.app, self.app.tema, self.tr
        corpo = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        corpo.bind(minimum_height=corpo.setter("height"))
        hora = Campo(t, hint_text=f"Horário (agora {tr.get('horario', '')})")
        local = Campo(t, hint_text="Local", text=tr.get("local", ""))
        nome = Campo(t, hint_text="Nome do evento", text=tr.get("evento", ""))
        obs = Campo(t, hint_text="Observação para anotar (opcional)")
        for w in (hora, local, nome, obs):
            corpo.add_widget(w)

        def confirmar():
            try:
                p = criar_alteracao(tr, hora.text, local.text, nome.text, obs.text)
            except ValueError as e:
                app.mensagem(str(e))
                return False
            app.enviar_pedido(p, "Alteração enviada. O PC aplica ao abrir.")
            app.ir("agenda")
            return True

        app.perguntar("Alterar trabalho", None, [("Enviar", confirmar, "principal"), ("Cancelar", None, "normal")],
                      conteudo=corpo)


# ---------------------------------------------------------------------------
# Novo trabalho
# ---------------------------------------------------------------------------
class TelaNovo(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="novo", **kw)
        self.app = app
        self.cliente = None          # dict do cliente escolhido
        self.data_inicial = None
        raiz = BoxLayout(orientation="vertical")
        raiz.add_widget(topo_com_voltar(app, "Novo trabalho", "agenda"))
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        self.add_widget(raiz)
        self.campos = {}

    def preparar(self, dia=None, manter=False):
        t, v = self.app.tema, self.app.visao
        if manter and self.campos:
            self._montar_cliente()
            return
        self.cliente = None
        self.data_inicial = dia or v["hoje"]
        c = self.c
        c.clear_widgets()
        self.segmento = Segmentado([("plat", "Plataforma"), ("part", "Particular")], t, self._mudar_para_quem)
        c.add_widget(rotulo_secao("Para quem", t))
        c.add_widget(self.segmento)
        self.area_quem = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.area_quem.bind(minimum_height=self.area_quem.setter("height"))
        c.add_widget(self.area_quem)

        self.campos = {
            "evento": Campo(t, hint_text="Nome do evento *"),
            "data": Campo(t, hint_text="Data (dd/mm/aaaa) *", text=data_br(self.data_inicial)),
            "horario": Campo(t, hint_text="Horário (hh:mm) *"),
            "local": Campo(t, hint_text="Local (cidade/UF ou endereço) *"),
            "observacao": Campo(t, hint_text="Observação"),
        }
        c.add_widget(rotulo_secao("Evento", t))
        c.add_widget(self.campos["evento"])
        tipos = v["tipos_evento"] or TIPOS_EVENTO_PADRAO
        self.tipos = GrupoChips(tipos, t)
        c.add_widget(rotulo_secao("Tipo de evento", t))
        c.add_widget(self.tipos)
        duas = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(46))
        duas.add_widget(self.campos["data"])
        duas.add_widget(self.campos["horario"])
        c.add_widget(rotulo_secao("Quando", t))
        c.add_widget(duas)
        c.add_widget(rotulo_secao("Onde", t))
        c.add_widget(self.campos["local"])
        c.add_widget(self.campos["observacao"])
        c.add_widget(Botao("Salvar trabalho", ao_tocar=self.salvar, cor_fundo=t["verde"], cor_texto=t["sobre_verde"],
                           altura=52))
        self.segmento.escolher("plat", avisar=True)

    def _mudar_para_quem(self, chave):
        t, v = self.app.tema, self.app.visao
        a = self.area_quem
        a.clear_widgets()
        self.particular = chave == "part"
        if not self.particular:
            nomes = v["plataformas_nomes"] or [p.get("nome") for p in v["plataformas"]]
            self.plataformas = GrupoChips(nomes, t)
            if nomes:
                self.plataformas.escolher(nomes[0])
            a.add_widget(self.plataformas)
            if not nomes:
                a.add_widget(rotulo("O PC ainda não mandou as plataformas.", 12, t["fraco"]))
            return
        # Lista suspensa com os clientes cadastrados (toque para abrir; dá para procurar dentro)
        self.btn_cliente = Botao(" ", ao_tocar=self._abrir_lista_clientes, cor_fundo=t["card"],
                                 cor_texto=t["fraco"], borda=t["borda"], altura=48, tam_texto=15, negrito=False)
        a.add_widget(self.btn_cliente)
        a.add_widget(Botao("+ Cliente não encontrado? Cadastrar novo", ao_tocar=lambda: self.app.ir("cliente_novo"),
                           cor_fundo=(0, 0, 0, 0), cor_texto=t["verde_txt"], altura=36, tam_texto=13))
        self.prazo = Campo(t, hint_text=f"Prazo de entrega em dias (vazio = {v['prazo_entrega_padrao']})",
                           input_filter="int")
        a.add_widget(self.prazo)
        self._montar_cliente()

    def _montar_cliente(self):
        """Mostra no botão o cliente escolhido (ou o convite para escolher)."""
        if not getattr(self, "particular", False):
            return
        t = self.app.tema
        if self.cliente:
            texto, cor = f"{esc(self.cliente.get('nome'))}   ▾", t["texto"]
        else:
            n = len(self.app.visao["clientes"])
            texto = f"Selecione o cliente ({n})   ▾" if n else "Nenhum cliente: cadastre um novo   ▾"
            cor = t["fraco"]
        self.btn_cliente.rotulo.text = texto
        self.btn_cliente.rotulo.color = cor

    def _abrir_lista_clientes(self):
        t = self.app.tema
        janela = ModalView(size_hint=(0.94, 0.86), auto_dismiss=True, background_color=(0, 0, 0, 0),
                           overlay_color=(0, 0, 0, 0.6))
        caixa = Caixa(t["card"], 18, padding=dp(14), spacing=dp(8), size_hint_y=1)
        caixa.add_widget(rotulo("Cliente", 17, t["texto"], negrito=True))
        busca = Campo(t, hint_text="Procurar por nome, telefone ou CPF")
        caixa.add_widget(busca)
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        lista = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        lista.bind(minimum_height=lista.setter("height"))
        rol.add_widget(lista)
        caixa.add_widget(rol)

        def escolher(cl):
            janela.dismiss()
            self._escolher(cl)

        def novo():
            janela.dismiss()
            self.app.ir("cliente_novo")

        def preencher(*_):
            lista.clear_widgets()
            achados = dados.buscar_clientes(self.app.visao, busca.text)
            if not achados:
                lista.add_widget(rotulo("Nenhum cliente encontrado.", 13, t["fraco"]))
            for cl in achados[:300]:
                escolhido = self.cliente is not None and cl.get("id") == self.cliente.get("id") \
                    and cl.get("nome") == self.cliente.get("nome")
                nome = esc(cl.get("nome"))
                if cl.get("pendente"):
                    nome += f"  [size=11sp][color={t.h('pendente')}](aguardando o PC)[/color][/size]"
                lista.add_widget(Botao(nome, ao_tocar=lambda x=cl: escolher(x),
                                       cor_fundo=t["verde_claro"] if escolhido else t["card2"],
                                       cor_texto=t["verde_txt"] if escolhido else t["texto"],
                                       borda=t["destaque_borda"] if escolhido else t["borda"],
                                       altura=46, tam_texto=15, negrito=escolhido))

        busca.bind(text=preencher)
        preencher()
        caixa.add_widget(Botao("+ Cadastrar cliente novo", ao_tocar=novo, cor_fundo=t["verde"],
                               cor_texto=t["sobre_verde"], altura=46, tam_texto=14))
        caixa.add_widget(Botao("Fechar", ao_tocar=janela.dismiss, cor_fundo=t["card2"], cor_texto=t["texto"],
                               borda=t["borda"], altura=42, tam_texto=14))
        janela.add_widget(caixa)
        janela.open()

    def _escolher(self, cl):
        self.cliente = cl
        self._montar_cliente()

    def escolher_cliente_novo(self, cl):
        """Volta do cadastro de cliente já com ele escolhido."""
        self.cliente = cl
        self.app.telas.current = "novo"
        if getattr(self, "particular", False):
            self._montar_cliente()

    def salvar(self):
        app = self.app
        cf = self.campos
        try:
            if self.particular and not self.cliente:
                raise ValueError("Escolha o cliente na lista (ou cadastre um novo)")
            cid = self.cliente.get("id") if self.cliente else 0
            p = criar_trabalho(cf["evento"].text, self.tipos.valor, cf["data"].text, cf["horario"].text,
                               cf["local"].text, self.particular,
                               plataforma=None if self.particular else self.plataformas.valor,
                               cliente_id=cid if isinstance(cid, int) else 0,
                               cliente_nome=self.cliente.get("nome", "") if self.cliente else "",
                               prazo_texto=self.prazo.text if self.particular else "",
                               observacao=cf["observacao"].text)
        except ValueError as e:
            app.mensagem(str(e), 3)
            return
        app.enviar_pedido(p, "Trabalho enviado. O PC cadastra ao abrir.")
        app.ir("agenda")


# ---------------------------------------------------------------------------
# Novo cliente
# ---------------------------------------------------------------------------
class TelaClienteNovo(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="cliente_novo", **kw)
        self.app = app
        self.voltar_para = "clientes"
        raiz = BoxLayout(orientation="vertical")
        self.topo = topo_com_voltar(app, "Novo cliente", lambda: self.voltar_para)
        raiz.add_widget(self.topo)
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        self.add_widget(raiz)

    def preparar(self, voltar_para):
        t = self.app.tema
        self.voltar_para = voltar_para
        c = self.c
        c.clear_widgets()
        if voltar_para == "novo":
            c.add_widget(rotulo("O cliente volta já escolhido no trabalho.", 13, t["fraco"]))
        self.tipo = Segmentado([("Pessoa Física", "Pessoa Física"), ("Pessoa Jurídica", "Pessoa Jurídica")], t,
                               self._mudar_tipo)
        c.add_widget(self.tipo)
        self.f = {
            "nome": Campo(t, hint_text="Nome completo *"),
            "documento": Campo(t, hint_text="CPF *", input_filter="int"),
            "telefone": Campo(t, hint_text="Telefone com DDD (WhatsApp)", input_filter="int"),
            "email": Campo(t, hint_text="E-mail"),
            "endereco": Campo(t, hint_text="Endereço (vai para o contrato)"),
            "observacao": Campo(t, hint_text="Observação"),
        }
        for w in self.f.values():
            c.add_widget(w)
        c.add_widget(Botao("Salvar cliente", ao_tocar=self.salvar, cor_fundo=t["verde"], cor_texto=t["sobre_verde"],
                           altura=52))
        c.add_widget(Botao("Cancelar", ao_tocar=lambda: self.app.ir(self.voltar_para), cor_fundo=t["card2"],
                           cor_texto=t["texto"], borda=t["borda"], altura=46))
        self.tipo.escolher("Pessoa Física", avisar=True)

    def _mudar_tipo(self, tipo):
        self.f["documento"].hint_text = "CNPJ *" if tipo == "Pessoa Jurídica" else "CPF *"

    def salvar(self):
        f = self.f
        try:
            p = criar_cliente(f["nome"].text, self.tipo.valor, f["documento"].text, f["telefone"].text,
                              f["email"].text, f["endereco"].text, f["observacao"].text)
        except ValueError as e:
            self.app.mensagem(str(e), 3)
            return
        self.app.enviar_pedido(p, "Cliente enviado. O PC cadastra ao abrir.")
        if self.voltar_para == "novo":
            novo = {"id": 0, "nome": p["nome"], "telefone": p["telefone"]}
            self.app.t_novo.escolher_cliente_novo(novo)
        else:
            self.app.ir("clientes")


# ---------------------------------------------------------------------------
# Clientes
# ---------------------------------------------------------------------------
class TelaClientes(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="clientes", **kw)
        self.app = app
        raiz = BoxLayout(orientation="vertical")
        t = app.tema
        cab = BoxLayout(size_hint_y=None, height=dp(56), padding=(dp(16), dp(8), dp(16), 0))
        cab.add_widget(rotulo_linha("Clientes", 22, t["texto"], negrito=True))
        cab.add_widget(Botao("+ Novo", ao_tocar=lambda: app.ir("cliente_novo"), cor_fundo=t["verde"],
                             cor_texto=t["sobre_verde"], altura=40, tam_texto=14, size_hint_x=None, width=dp(96),
                             pos_hint={"center_y": 0.5}))
        raiz.add_widget(cab)
        busca_box = BoxLayout(size_hint_y=None, height=dp(56), padding=(dp(16), dp(5)))
        self.busca = Campo(t, hint_text="Buscar por nome, telefone ou CPF")
        self.busca.bind(text=lambda *_: self.atualizar())
        busca_box.add_widget(self.busca)
        raiz.add_widget(busca_box)
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        raiz.add_widget(navegacao(app, "clientes"))
        self.add_widget(raiz)

    def atualizar(self):
        app, t = self.app, self.app.tema
        c = self.c
        c.clear_widgets()
        lista = dados.buscar_clientes(app.visao, self.busca.text)
        c.add_widget(rotulo(f"{len(lista)} cliente{'s' if len(lista) != 1 else ''}", 12, t["fraco"]))
        cores = ["roxo", "verde_txt", "pendente", "ok", "azul"]
        for i, cl in enumerate(lista[:200]):
            linha = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(8), padding=(dp(10), dp(8)))
            fundo(linha, t["card"], dp(14), t["borda"])
            nome = cl.get("nome") or "?"
            iniciais = "".join(p[0] for p in nome.split()[:2]).upper()
            av = BoxLayout(size_hint=(None, None), size=(dp(40), dp(40)), pos_hint={"center_y": 0.5})
            fundo(av, t["card2"], dp(20), t[cores[i % len(cores)]])
            av.add_widget(rotulo_linha(iniciais, 13, t[cores[i % len(cores)]], negrito=True, alinhar="center"))
            linha.add_widget(av)
            meio = Tocavel(ao_tocar=lambda x=cl: self._detalhe(x), orientation="vertical")
            meio.add_widget(rotulo_linha(esc(nome), 15, t["texto"], negrito=True))
            if cl.get("pendente"):
                sub = f"[color={t.h('pendente')}]{cl['pendente']}[/color]"
            else:
                n = cl.get("trabalhos", 0)
                sub = f"{n} trabalho{'s' if n != 1 else ''}" + (f" · último em {data_br(data_iso(cl.get('ultimo')))}"
                                                              if cl.get("ultimo") else "")
            meio.add_widget(rotulo_linha(sub, 12, t["fraco"]))
            linha.add_widget(meio)
            tel = cl.get("telefone", "")
            if tel:
                linha.add_widget(BotaoIcone("whatsapp", t["ok"], area=44, pos_hint={"center_y": 0.5},
                                            ao_tocar=lambda x=tel: app.abrir_link(f"https://wa.me/55{somente_numeros(x)}")))
                linha.add_widget(BotaoIcone("telefone", t["texto"], area=44, pos_hint={"center_y": 0.5},
                                            ao_tocar=lambda x=tel: app.abrir_link(f"tel:{somente_numeros(x)}")))
            c.add_widget(linha)

    def _detalhe(self, cl):
        app, t = self.app, self.app.tema
        corpo = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        corpo.bind(minimum_height=corpo.setter("height"))
        for rot, val in (("Telefone", cl.get("telefone")), ("E-mail", cl.get("email")), ("Endereço", cl.get("endereco"))):
            if val:
                corpo.add_widget(rotulo(f"{rot}: [b]{esc(val)}[/b]", 13, t["texto"]))
        trabs = dados.trabalhos_do_cliente(app.visao, cl)
        if trabs:
            corpo.add_widget(rotulo("Trabalhos:", 13, t["fraco"], negrito=True))
            for tr in trabs[-6:]:
                corpo.add_widget(rotulo(f"{data_br(tr['_data'])} · {esc(tr.get('evento'))}", 13, t["texto"]))
        botoes = [("Novo trabalho para este cliente", lambda: app.novo_trabalho(cliente=cl), "principal"),
                  ("Fechar", None, "normal")]
        app.perguntar(esc(cl.get("nome")), None, botoes, conteudo=corpo)


# ---------------------------------------------------------------------------
# Plataformas
# ---------------------------------------------------------------------------
class TelaPlataformas(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="plataformas", **kw)
        self.app = app
        raiz = BoxLayout(orientation="vertical")
        self.painel = PainelAtualizavel(app.tema, ao_atualizar=None)   # puxar para atualizar só no Início
        raiz.add_widget(self.painel)
        raiz.add_widget(navegacao(app, "plataformas"))
        self.add_widget(raiz)

    def atualizar(self):
        app, t, v = self.app, self.app.tema, self.app.visao
        c = self.painel.conteudo
        c.clear_widgets()
        c.add_widget(rotulo("Plataformas", 22, t["texto"], negrito=True, altura=40))
        s = dados.saldo_total(v)
        top = cartao(t, destaque=True, spacing=dp(8))
        cab = BoxLayout(size_hint_y=None, height=dp(22))
        cab.add_widget(rotulo_linha("SALDO PLATAFORMAS", 11, t["verde_txt"], negrito=True))
        cab.add_widget(rotulo_linha(formatar(s["total"]), 16, t["texto"], negrito=True, alinhar="right"))
        top.add_widget(cab)
        duas = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(64))
        b1 = BoxLayout(orientation="vertical", padding=(dp(10), dp(6)))
        fundo(b1, t["ok_claro"], dp(12))
        b1.add_widget(rotulo_linha("LIBERADO", 11, t["ok"], negrito=True))
        b1.add_widget(rotulo_linha(formatar(s["liberado"]), 19, t["ok"], negrito=True))
        b2 = BoxLayout(orientation="vertical", padding=(dp(10), dp(6)))
        fundo(b2, t["card"], dp(12), t["borda"])
        b2.add_widget(rotulo_linha("BLOQUEADO", 11, t["erro"], negrito=True))
        b2.add_widget(rotulo_linha(formatar(s["bloqueado"]), 15, t["erro"], negrito=True))
        duas.add_widget(b1)
        duas.add_widget(b2)
        top.add_widget(duas)
        n_trab = sum(p.get("trabalhos", 0) for p in v["plataformas"])
        top.add_widget(rotulo(f"{len(v['plataformas'])} plataformas · {n_trab} trabalhos", 12, t["fraco"]))
        c.add_widget(top)
        maior = max([p.get("trabalhos", 0) for p in v["plataformas"]] + [1])
        for p in v["plataformas"]:
            cor = cor_plataforma(app, p.get("nome"))
            card = Tocavel(ao_tocar=lambda x=p: app.abrir_plataforma(x), orientation="vertical", size_hint_y=None,
                           padding=dp(14), spacing=dp(8))
            card.bind(minimum_height=card.setter("height"))
            fundo(card, t["card"], dp(16), t["borda"])
            cab = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
            ponto = Widget(size_hint=(None, None), size=(dp(10), dp(10)), pos_hint={"center_y": 0.5})
            fundo(ponto, cor, dp(5))
            cab.add_widget(ponto)
            cab.add_widget(rotulo_linha(esc(p.get("nome")), 15, t["texto"], negrito=True))
            cab.add_widget(rotulo_linha(formatar(p.get("total", 0)), 15, t["texto"], negrito=True, alinhar="right",
                                        size_hint_x=0.55))
            card.add_widget(cab)
            grade = GridLayout(cols=4, size_hint_y=None, height=dp(36))
            for rot, val, cor_v in (("LIBERADO", formatar(p.get("liberado", 0)), t["ok"]),
                                    ("BLOQUEADO", formatar(p.get("bloqueado", 0)), t["erro"]),
                                    ("VENDAS MÊS", formatar(p.get("vendas_mes", 0)), t["texto"]),
                                    ("TRABALHOS", str(p.get("trabalhos", 0)), t["texto"])):
                cx = BoxLayout(orientation="vertical")
                cx.add_widget(rotulo_linha(rot, 9, t["fraco"], negrito=True))
                cx.add_widget(rotulo_linha(val, 11, cor_v, negrito=True))
                grade.add_widget(cx)
            card.add_widget(grade)
            barra = BoxLayout(size_hint_y=None, height=dp(6))
            fundo(barra, t["card2"], dp(3))
            enc = Widget(size_hint_x=max(p.get("trabalhos", 0) / maior, 0.01))
            fundo(enc, cor, dp(3))
            barra.add_widget(enc)
            if p.get("trabalhos", 0) < maior:
                barra.add_widget(Widget(size_hint_x=1 - p.get("trabalhos", 0) / maior))
            card.add_widget(barra)
            c.add_widget(card)


class TelaPlataforma(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="plataforma", **kw)
        self.app = app
        self.p = None
        raiz = BoxLayout(orientation="vertical")
        self.titulo = topo_com_voltar(app, "Plataforma", "plataformas")
        raiz.add_widget(self.titulo)
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        raiz.add_widget(navegacao(app, "plataformas"))
        self.add_widget(raiz)

    def abrir(self, p):
        self.p = p
        self.montar()

    def montar(self):
        app, t, p = self.app, self.app.tema, self.p
        c = self.c
        c.clear_widgets()
        if not p:
            return
        c.add_widget(rotulo(esc(p.get("nome")), 22, t["texto"], negrito=True))
        card = cartao(t, spacing=dp(2), padding=(dp(14), dp(6)))
        card.add_widget(linha_valor("Liberado", formatar(p.get("liberado", 0)), t, cor=t["ok"], negrito=True))
        card.add_widget(linha_valor("Bloqueado", formatar(p.get("bloqueado", 0)), t, cor=t["erro"]))
        card.add_widget(linha_valor("Total", formatar(p.get("total", 0)), t, negrito=True))
        card.add_widget(linha_valor("Trabalhos", f"{p.get('trabalhos', 0)} ({p.get('trabalhos_ano', 0)} este ano)", t))
        c.add_widget(card)
        meses = p.get("vendas_6m") or []
        if meses:
            c.add_widget(rotulo_secao("Vendas · últimos 6 meses", t))
            card = cartao(t, spacing=dp(4))
            maior = max([m.get("valor", 0) for m in meses] + [1])
            barras = BoxLayout(size_hint_y=None, height=dp(120), spacing=dp(8))
            for i, m in enumerate(meses):
                col = BoxLayout(orientation="vertical", spacing=dp(2))
                col.add_widget(Widget())
                ultimo = i == len(meses) - 1
                col.add_widget(rotulo_linha(formatar_curto(m.get("valor", 0)).replace("R$ ", ""), 9,
                                            t["verde_txt"] if ultimo else t["fraco"], alinhar="center",
                                            size_hint_y=None, height=dp(14)))
                b = Widget(size_hint_y=None, height=max(dp(80) * m.get("valor", 0) / maior, dp(2)))
                fundo(b, t["verde_txt"] if ultimo else t["destaque_borda"], dp(4))
                col.add_widget(b)
                col.add_widget(rotulo_linha(m.get("mes", ""), 10, t["fraco"], alinhar="center",
                                            size_hint_y=None, height=dp(14)))
                barras.add_widget(col)
            card.add_widget(barras)
            c.add_widget(card)
        extrato = p.get("extrato") or []
        if extrato:
            c.add_widget(rotulo_secao("Extrato", t))
            card = cartao(t, spacing=dp(0), padding=(dp(14), dp(4)))
            for e in extrato:
                ln = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
                ln.add_widget(rotulo_linha(data_curta(data_iso(e.get("data"))) or "—", 12, t["fraco"],
                                           size_hint_x=None, width=dp(42)))
                meio = BoxLayout(orientation="vertical")
                meio.add_widget(rotulo_linha(esc(e.get("descricao")), 13, t["texto"], negrito=True))
                meio.add_widget(rotulo_linha(esc(e.get("tipo")), 11, t["fraco"]))
                ln.add_widget(meio)
                valor = e.get("valor", 0)
                ln.add_widget(rotulo_linha(formatar(valor, com_sinal=True), 13, t["ok"] if valor >= 0 else t["erro"],
                                           negrito=True, alinhar="right", size_hint_x=None, width=dp(104)))
                card.add_widget(ln)
            c.add_widget(card)


# ---------------------------------------------------------------------------
# Dias livres
# ---------------------------------------------------------------------------
class TelaLivres(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="livres", **kw)
        self.app = app
        self.aberto = None
        raiz = BoxLayout(orientation="vertical")
        raiz.add_widget(topo_com_voltar(app, "Dias livres", "inicio"))
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        raiz.add_widget(navegacao(app, "inicio"))
        self.add_widget(raiz)

    def _alternar(self, chave):
        self.aberto = None if self.aberto == chave else chave
        self.atualizar()

    def atualizar(self):
        app, t, v = self.app, self.app.tema, self.app.visao
        hoje = v["hoje"]
        if self.aberto is None:
            self.aberto = (hoje.year, hoje.month)
        c = self.c
        c.clear_widgets()
        c.add_widget(rotulo("Dias sem trabalho na agenda, a partir de amanhã. Toque no mês para ver os trabalhos.",
                            13, t["fraco"]))
        for m in dados.dias_livres(v, 6):
            chave = (m["ano"], m["mes"])
            aberto = chave == self.aberto
            caixa = Caixa(t["card"], 16, borda=t["borda"], padding=dp(0), spacing=dp(0))
            topo = Tocavel(ao_tocar=lambda k=chave: self._alternar(k), orientation="vertical", size_hint_y=None,
                           height=dp(76), padding=(dp(14), dp(10)), spacing=dp(6))
            cab = BoxLayout(size_hint_y=None, height=dp(22))
            cab.add_widget(rotulo_linha(m["nome"], 15, t["texto"], negrito=True))
            cab.add_widget(rotulo_linha(f"{m['livres']} livres", 15, t["pendente"], negrito=True, alinhar="right"))
            topo.add_widget(cab)
            barra = BoxLayout(size_hint_y=None, height=dp(6))
            fundo(barra, t["barra"], dp(3))
            enc = Widget(size_hint_x=max(m["livres"] / m["dias"], 0.01))
            fundo(enc, t["pendente"], dp(3))
            barra.add_widget(enc)
            if m["livres"] < m["dias"]:
                barra.add_widget(Widget(size_hint_x=1 - m["livres"] / m["dias"]))
            topo.add_widget(barra)
            n = len(m["trabalhos"])
            rod = BoxLayout(size_hint_y=None, height=dp(18))
            rod.add_widget(rotulo_linha(f"{n} trabalho{'s' if n != 1 else ''} no mês" if n else "Nenhum trabalho no mês",
                                        12, t["fraco"]))
            rod.add_widget(rotulo_linha("Fechar ▴" if aberto else "Ver ▾", 12, t["fraco"], alinhar="right"))
            topo.add_widget(rod)
            caixa.add_widget(topo)
            if aberto:
                lista = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6),
                                  padding=(dp(10), dp(4), dp(10), dp(10)))
                lista.bind(minimum_height=lista.setter("height"))
                if not m["trabalhos"]:
                    lista.add_widget(rotulo("Mês todo livre.", 13, t["fraco"]))
                for tr in m["trabalhos"]:
                    lista.add_widget(linha_trabalho(app, tr, apagado=dados.realizado(tr, hoje)))
                caixa.add_widget(lista)
            c.add_widget(caixa)


# ---------------------------------------------------------------------------
# Ajustes
# ---------------------------------------------------------------------------
class TelaConfig(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="config", **kw)
        self.app = app
        self._cancelar_login = False
        raiz = BoxLayout(orientation="vertical")
        raiz.add_widget(topo_com_voltar(app, "Ajustes", "inicio"))
        rol = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                           padding=(dp(16), dp(4), dp(16), dp(24)))
        self.c.bind(minimum_height=self.c.setter("height"))
        rol.add_widget(self.c)
        raiz.add_widget(rol)
        self.add_widget(raiz)
        self.instrucao = ""

    def on_leave(self, *_):
        self._cancelar_login = True

    def atualizar(self, instrucao=None):
        app, t = self.app, self.app.tema
        if instrucao is not None:
            self.instrucao = instrucao
        c = self.c
        c.clear_widgets()

        # Sincronização
        c.add_widget(rotulo_secao("Sincronização com o PC", t))
        sec = cartao(t, spacing=dp(10))
        servicos = GrupoChips([NOMES_SERVICO[s] for s in SERVICOS], t,
                              ao_mudar=lambda nome: self.escolher({v: k for k, v in NOMES_SERVICO.items()}[nome]))
        servicos.escolher(NOMES_SERVICO[app.config_app.servico])
        sec.add_widget(servicos)
        s = app.config_app.servico
        if s == "nenhum":
            sec.add_widget(rotulo("Sincronização desligada: o app não recebe nem manda nada.", 13, t["fraco"]))
        else:
            con = app.nuvem.conectado()
            sec.add_widget(rotulo(f"{NOMES_SERVICO[s]}: [b]{'conectado' if con else 'não conectado'}[/b]",
                                  14, t["ok"] if con else t["pendente"]))
            sec.add_widget(Botao("Conectar de novo" if con else "Conectar", ao_tocar=self.conectar,
                                 cor_fundo=t["verde"], cor_texto=t["sobre_verde"], altura=46))
            if self.instrucao:
                sec.add_widget(rotulo(self.instrucao, 13, t["texto"]))
            if s == "dropbox" and not con:
                self.codigo = Campo(t, hint_text="Cole aqui o código do Dropbox")
                sec.add_widget(self.codigo)
                sec.add_widget(Botao("Confirmar código", ao_tocar=self.confirmar_dropbox, cor_fundo=t["card2"],
                                     cor_texto=t["texto"], borda=t["borda"], altura=44))
            if con:
                sec.add_widget(Botao("Sair da conta", ao_tocar=self.sair_conta, cor_fundo=t["card2"],
                                     cor_texto=t["texto"], borda=t["borda"], altura=44))
        sec.add_widget(rotulo(f"Pasta na nuvem: /{PASTA_REMOTA}\nO Sistema Fotográfico no PC usa a mesma pasta, "
                              "dentro do Dropbox/OneDrive do computador.", 12, t["fraco"]))
        c.add_widget(sec)

        # Envio
        c.add_widget(rotulo_secao("Pedidos para o PC", t))
        env = cartao(t, spacing=dp(6))
        for nome, valor, cor in (("Na fila do celular", str(app.fila.quantidade()), t["texto"]),
                                 ("Enviados, aguardando o PC", str(app.fila.enviados.quantidade()), t["pendente"]),
                                 ("Dados do PC de", quando_texto(app.visao.get("gerado_em")), t["texto"]),
                                 ("Última sincronização", quando_texto(app.ultima_sinc), t["texto"])):
            env.add_widget(linha_valor(nome, valor, t, cor=cor, negrito=True))
        env.add_widget(Botao("Enviar e atualizar agora", ao_tocar=lambda: app.sincronizar(manual=True),
                             cor_fundo=t["verde"], cor_texto=t["sobre_verde"], altura=46))
        for p in app.visao["pedidos_com_erro"]:
            caixa = Caixa(t["erro_claro"], 12, padding=dp(10), spacing=dp(4))
            caixa.add_widget(rotulo(f"{DESCRICAO_ACAO.get(p.get('acao'), 'Pedido')} recusado: {esc(p['erro'])}",
                                    12, t["erro"], negrito=True))
            caixa.add_widget(Botao("Apagar este aviso", ao_tocar=lambda x=p: self._esquecer(x), cor_fundo=t["card"],
                                   cor_texto=t["texto"], altura=36, tam_texto=12))
            env.add_widget(caixa)
        c.add_widget(env)

        # Aparência
        c.add_widget(rotulo_secao("Aparência", t))
        sec2 = cartao(t, spacing=dp(8))
        temas = GrupoChips([NOMES_TEMA[x] for x in TEMAS], t,
                           ao_mudar=lambda nome: app.mudar_tema({v: k for k, v in NOMES_TEMA.items()}[nome]))
        temas.escolher(NOMES_TEMA[app.config_app.tema])
        sec2.add_widget(temas)
        sec2.add_widget(rotulo("Automático segue o tema do celular.", 12, t["fraco"]))
        c.add_widget(sec2)

        self._secao_notificacoes(c, t)

        c.add_widget(rotulo_secao("Atualização do app", t))
        sec_at = cartao(t, spacing=dp(8))
        nova = app.nova_versao()
        sec_at.add_widget(rotulo(f"Instalada: [b]{__version__}[/b]" + (f"   ·   disponível: [b]{esc(nova['versao'])}[/b]"
                                                                        if nova else "   ·   em dia"),
                                 14, t["pendente"] if nova else t["texto"]))
        if nova:
            sec_at.add_widget(Botao("Atualizar agora", ao_tocar=app.atualizar_app, cor_fundo=t["verde"],
                                    cor_texto=t["sobre_verde"], altura=46))
        sec_at.add_widget(Botao("Procurar atualização", ao_tocar=lambda: app.verificar_atualizacao(manual=True),
                                cor_fundo=t["card2"], cor_texto=t["texto"], borda=t["borda"], altura=44))
        c.add_widget(sec_at)

        nov = NOVIDADES.get(__version__)
        if nov:
            c.add_widget(rotulo_secao(f"Novidades da versão {__version__}", t))
            sec3 = cartao(t, spacing=dp(4))
            for n in nov:
                sec3.add_widget(rotulo(f"•  {n}", 13, t["texto"]))
            c.add_widget(sec3)

        rod = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(10), padding=(dp(2), 0))
        rod.add_widget(Image(source=caminho("logo.png"), size_hint=(None, None), size=(dp(28), dp(28)),
                             pos_hint={"center_y": 0.5}, fit_mode="contain"))
        sistema = app.visao.get("sistema")
        rod.add_widget(rotulo_linha(f"{'Sistema Fotográfico Teste' if TESTE else 'Sistema Fotográfico'} · "
                                    f"app {__version__}" + (f" · PC {sistema}" if sistema else ""), 12, t["fraco"]))
        c.add_widget(rod)

    # -- notificações (lembretes dos trabalhos) ---------------------------------
    def _secao_notificacoes(self, c, t):
        app = self.app
        a = lembretes.ajustes(app.config_app.dados)
        c.add_widget(rotulo_secao("Notificações", t))
        sec = cartao(t, spacing=dp(8))
        liga = GrupoChips(["Ligadas", "Desligadas"], t,
                          ao_mudar=lambda nome: self._mudar_lembrete("ligado", nome == "Ligadas"))
        liga.escolher("Ligadas" if a["ligado"] else "Desligadas")
        sec.add_widget(liga)
        if a["ligado"]:
            sec.add_widget(rotulo("[b]Na véspera[/b]", 13, t["texto"]))
            vespera = GrupoChips(["Não"] + list(lembretes.OPCOES_VESPERA), t,
                                 ao_mudar=lambda nome: self._mudar_vespera(nome))
            vespera.escolher(a["vespera_hora"] if a["vespera"] else "Não")
            sec.add_widget(vespera)
            sec.add_widget(rotulo("[b]Antes do horário do trabalho[/b]", 13, t["texto"]))
            nomes_antes = {f"{h} h antes": h for h in lembretes.OPCOES_ANTES}
            antes = GrupoChips(["Não"] + list(nomes_antes), t,
                               ao_mudar=lambda nome: self._mudar_antes(nomes_antes.get(nome)))
            antes.escolher(f"{a['antes_horas']} h antes" if a["antes"] else "Não")
            sec.add_widget(antes)
            sec.add_widget(rotulo("[b]Avisar trabalhos de[/b]", 13, t["texto"]))
            opcoes = {"Plataformas e particulares": (True, True), "Só plataformas": (True, False),
                      "Só particulares": (False, True)}
            quais = GrupoChips(list(opcoes), t, ao_mudar=lambda nome: self._mudar_quais(*opcoes[nome]))
            atual = next((n for n, v in opcoes.items() if v == (a["plataformas"], a["particulares"])),
                         "Plataformas e particulares")
            quais.escolher(atual)
            sec.add_widget(quais)
            qtd = getattr(app, "lembretes_agendados", None)
            if qtd is not None:
                sec.add_widget(rotulo(f"Avisos agendados: [b]{qtd}[/b] (próximas {lembretes.DIAS_A_FRENTE // 7} "
                                      "semanas). Funcionam com o app fechado; se reiniciar o celular, abra o app uma vez.", 12, t["fraco"]))
            from nucleo import notificacoes
            from kivy.utils import platform
            if platform == "android" and not notificacoes.permitido():
                sec.add_widget(rotulo("As notificações deste app estão bloqueadas no Android.", 13, t["pendente"]))
                sec.add_widget(Botao("Permitir notificações", ao_tocar=self._permitir, cor_fundo=t["verde"],
                                     cor_texto=t["sobre_verde"], altura=44))
            sec.add_widget(Botao("Testar notificação", ao_tocar=self._testar_notificacao, cor_fundo=t["card2"],
                                 cor_texto=t["texto"], borda=t["borda"], altura=44))
        c.add_widget(sec)

    def _salvar_lembretes(self, **mudancas):
        a = lembretes.ajustes(self.app.config_app.dados)
        a.update(mudancas)
        self.app.config_app.dados["lembretes"] = a
        try:
            self.app.config_app.salvar()
        except OSError:
            pass
        if a["ligado"]:
            from nucleo import notificacoes
            notificacoes.pedir_permissao()
        self.app.agendar_lembretes()
        self.atualizar()

    def _mudar_lembrete(self, chave, valor):
        self._salvar_lembretes(**{chave: valor})

    def _mudar_vespera(self, nome):
        if nome == "Não":
            self._salvar_lembretes(vespera=False)
        else:
            self._salvar_lembretes(vespera=True, vespera_hora=nome)

    def _mudar_antes(self, horas):
        if horas is None:
            self._salvar_lembretes(antes=False)
        else:
            self._salvar_lembretes(antes=True, antes_horas=horas)

    def _mudar_quais(self, plataformas, particulares):
        self._salvar_lembretes(plataformas=plataformas, particulares=particulares)

    def _permitir(self):
        from nucleo import notificacoes

        @mainthread
        def depois(ok):
            if not ok:
                try:
                    notificacoes.abrir_ajustes_do_android()
                except Exception:
                    pass
            self.atualizar()

        notificacoes.pedir_permissao(depois)

    def _testar_notificacao(self):
        from nucleo import notificacoes

        @mainthread
        def depois(ok):
            try:
                if ok and notificacoes.testar():
                    self.app.mensagem("Notificação enviada: olhe na barra do celular", 3)
                elif not ok:
                    self.app.mensagem("Permita as notificações para o app avisar", 3)
                else:
                    self.app.mensagem("As notificações só funcionam no celular", 3)
            except Exception as e:
                self.app.mensagem(f"Não deu para testar ({e.__class__.__name__})", 3)
            self.atualizar()

        from kivy.utils import platform
        if platform == "android":
            notificacoes.pedir_permissao(depois)
        else:
            depois(True)

    def _esquecer(self, p):
        self.app.fila.enviados.esquecer(p["id"])
        self.app.atualizar_telas()
        self.atualizar()

    # -- troca de serviço ----------------------------------------------------
    def escolher(self, novo):
        app = self.app
        if novo == app.config_app.servico:
            return
        n = app.fila.quantidade()
        if novo == "nenhum" and n:
            app.perguntar("Desligar sincronização", f"Você tem {n} pedido(s) que ainda não saíram do celular.",
                          [("Descartar", lambda: (app.fila.descartar_todos(), self._trocar("nenhum")), "perigo"),
                           ("Cancelar", self.atualizar, "normal")])
            return
        self._trocar(novo)

    def _trocar(self, novo):
        app = self.app
        self._cancelar_login = True
        app.nuvem.sair()
        app.config_app.servico = novo
        app.criar_nuvem()
        app.resumo.apagar()                 # o resumo era do outro serviço
        app.ultimo_erro = ""
        self.instrucao = ""
        app.atualizar_telas()
        self.atualizar()

    # -- login ---------------------------------------------------------------
    def conectar(self):
        nuvem = self.app.nuvem
        self._cancelar_login = False
        self.atualizar("Abrindo…")
        threading.Thread(target=self._login, args=(nuvem,), daemon=True).start()

    def _login(self, nuvem):
        try:
            info = nuvem.iniciar_login()
            if isinstance(nuvem, arm.OneDrive):
                self._mostrar_codigo(info)
                nuvem.aguardar_login(info, cancelado=lambda: self._cancelar_login)
                self._fim_login("Conectado ao OneDrive!")
            else:
                self._abrir(info["site"], "Autorize no site do Dropbox, copie o código que aparecer e cole abaixo.")
        except arm.ErroArmazenamento as e:
            self._fim_login(str(e))
        except Exception as e:
            self._fim_login(f"Erro: {e}")

    @mainthread
    def _mostrar_codigo(self, info):
        Clipboard.copy(info["codigo"])
        self.atualizar(f"Código: [b]{info['codigo']}[/b] (já copiado)\nNo site da Microsoft, cole o código e entre "
                       "na sua conta. Depois volte para cá.")
        webbrowser.open(info["site"])

    @mainthread
    def _abrir(self, url, msg):
        self.atualizar(msg)
        webbrowser.open(url)

    @mainthread
    def _fim_login(self, msg):
        self.atualizar(msg)
        self.app.atualizar_telas()
        self.app.sincronizar()

    def confirmar_dropbox(self):
        codigo = self.codigo.text
        nuvem = self.app.nuvem

        def tarefa():
            try:
                nuvem.concluir_login(codigo)
                self._fim_login("Conectado ao Dropbox!")
            except Exception as e:
                self._fim_login(str(e))

        threading.Thread(target=tarefa, daemon=True).start()

    def sair_conta(self):
        self.app.nuvem.sair()
        self.atualizar("Saiu da conta.")
        self.app.atualizar_telas()
