"""
Teste do núcleo do app (sem Kivy e sem internet):
celular -> pasta 'nuvem' local -> resumo.json -> o que o app mostra.

    python testes/teste_nucleo.py

O lado do PC (aplicar os pedidos de verdade no banco) é testado no Sistema Fotográfico:
servicos/app_celular.py.
"""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "celular"))

from nucleo import armazenamento as arm                                   # noqa: E402
from nucleo import dados                                                  # noqa: E402
from nucleo.config import Config                                          # noqa: E402
from nucleo.fila import (Fila, Resumo, criar_alteracao, criar_cliente,    # noqa: E402
                         criar_situacao, criar_trabalho)
from nucleo.valores import formatar, ler_horario                          # noqa: E402

HOJE = date(2026, 12, 6)
PASTA = "Sistema Fotografico/celular_teste"


class NuvemLocal(arm.Armazenamento):
    def __init__(self, raiz):
        super().__init__(Config(tempfile.mkdtemp()), PASTA, http=object())
        self.raiz = Path(raiz)

    def conectado(self):
        return True

    def enviar(self, caminho, conteudo):
        p = self.raiz / self._completo(caminho)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(conteudo)

    def baixar(self, caminho):
        p = self.raiz / self._completo(caminho)
        return p.read_bytes() if p.exists() else None


def resumo_do_pc(confirmados=(), erros=()):
    return {
        "versao": 1, "gerado_em": "2026-12-06T08:00:00", "sistema": "2.6.0", "hoje": HOJE.isoformat(),
        "trabalhos": [
            {"id": 10, "data": "2026-12-06", "horario": "07:00", "evento": "Corrida de Hoje", "tipo": "Corrida",
             "particular": False, "plataforma": "Fotop", "cliente_id": 0, "cliente": "", "local": "POA",
             "status": "Dia do Evento"},
            {"id": 11, "data": "2026-12-01", "horario": "08:00", "evento": "Já foi", "tipo": "Corrida",
             "particular": False, "plataforma": "Fotop", "local": "POA", "status": "Realizado"},
            {"id": 12, "data": "2026-12-20", "horario": "16:00", "evento": "Casamento Ana", "tipo": "Treinos",
             "particular": True, "plataforma": "", "cliente_id": 1, "cliente": "Ana Souza", "local": "Canoas",
             "status": "Agendado", "valores": {"total": 300000, "sinal": 100000, "parcelas": 2, "forma": "Pix"}},
            {"id": 13, "data": "2026-12-27", "horario": "06:00", "evento": "Cancelada", "tipo": "Corrida",
             "particular": False, "plataforma": "Fotop", "local": "X", "status": "Cancelado"},
        ],
        "clientes": [{"id": 1, "nome": "Ana Souza", "telefone": "51999998888", "trabalhos": 1}],
        "plataformas": [{"nome": "Fotop", "liberado": 50000, "bloqueado": 12000, "total": 62000, "trabalhos": 3},
                        {"nome": "Fotto", "liberado": 1000, "bloqueado": 0, "total": 1000, "trabalhos": 1}],
        "plataformas_nomes": ["Fotop", "Fotto"],
        "tipos_evento": ["Corrida", "Treinos"],
        "financeiro": {"mes": 12, "vendas_mes": 10000, "vendas_mes_anterior": 20000, "gastos_mes": 500,
                       "por_plataforma": {"Fotop": 10000}},
        "avisos": [], "fluxo": [], "prazo_entrega_padrao": 30,
        "app_confirmados": list(confirmados), "app_erros": list(erros),
    }


class TesteApp(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.nuvem = NuvemLocal(self.raiz)
        self.dados_app = tempfile.mkdtemp()
        self.fila = Fila(self.dados_app)
        self.resumo = Resumo(self.dados_app)
        self.pasta_pc = Path(self.raiz) / PASTA

    def gravar_resumo(self, r):
        self.pasta_pc.mkdir(parents=True, exist_ok=True)
        (self.pasta_pc / "resumo.json").write_text(json.dumps(r), encoding="utf-8")

    def visao(self):
        r = self.resumo.ler()
        self.fila.enviados.limpar_confirmados(r)
        return dados.montar(r, self.fila.itens(), self.fila.enviados.itens(), HOJE)

    def test_valores(self):
        self.assertEqual(formatar(123456), "R$ 1.234,56")
        self.assertEqual(ler_horario("7"), "07:00")
        self.assertEqual(ler_horario("16h30"), "16:30")

    def test_validacoes(self):
        with self.assertRaises(ValueError):
            criar_trabalho("", "Corrida", "10/01/2027", "8", "POA", False, plataforma="Fotop")
        with self.assertRaises(ValueError):
            criar_trabalho("X", "Corrida", "31/02/2027", "8", "POA", False, plataforma="Fotop")
        with self.assertRaises(ValueError):
            criar_trabalho("X", "Corrida", "10/01/2027", "8", "POA", True)          # particular sem cliente
        with self.assertRaises(ValueError):
            criar_cliente("Ana", "Pessoa Física", "", "51999998888")                 # sem CPF
        p = criar_trabalho("X", "Corrida", "10/01/2027", "8", "POA", False, plataforma="Fotop", prazo_texto="99")
        self.assertNotIn("prazo_entrega", p)                                         # plataforma: sem prazo

    def test_caminho_completo(self):
        self.gravar_resumo(resumo_do_pc())
        self.resumo.atualizar(self.nuvem)
        v = self.visao()
        self.assertEqual([t["evento"] for t in dados.do_dia(v, HOJE)], ["Corrida de Hoje"])
        self.assertEqual(dados.proximos(v, HOJE, 1)[0]["evento"], "Casamento Ana")    # cancelado não conta
        self.assertEqual(dados.saldo_total(v), {"liberado": 51000, "bloqueado": 12000, "total": 63000})
        dez = dados.dias_livres(v, 1)[0]
        self.assertEqual(dez["trabalhos"][-1]["evento"], "Já foi")                    # realizados por último

        # pedidos feitos no celular
        cli = criar_cliente("Bruno Lima", "Pessoa Física", "52998224725", "51988887777")
        tra = criar_trabalho("Ensaio Bruno", "Treinos", "15/01/2027", "9", "POA", True,
                             cliente_id=0, cliente_nome="Bruno Lima", prazo_texto="45")
        tr12 = next(t for t in v["trabalhos"] if t["id"] == 12)
        sit = criar_situacao(tr12, "remarcar", "21/12/2026", "", "chuva")
        alt = criar_alteracao(tr12, "17:00", "Canoas - salão", "", "")
        for p in (cli, tra, sit, alt):
            self.fila.adicionar(p)
        v = self.visao()
        self.assertTrue(any(t.get("pendente") for t in v["trabalhos"] if t["id"] == 12))
        self.assertTrue(any(c["nome"] == "Bruno Lima" for c in v["clientes"]))
        self.assertEqual(self.fila.enviar_todos(self.nuvem), 4)
        enviados = sorted(p.name for p in (self.pasta_pc / "pendentes").glob("*.json"))
        self.assertEqual(len(enviados), 4)

        # o PC aplica 3 e recusa 1
        self.gravar_resumo(resumo_do_pc(confirmados=[cli["id"], tra["id"], sit["id"]],
                                        erros=[{"id": alt["id"], "motivo": "teste"}]))
        self.resumo.atualizar(self.nuvem)
        v = self.visao()
        self.assertEqual(self.fila.enviados.quantidade(), 1)
        self.assertEqual([p["erro"] for p in v["pedidos_com_erro"]], ["teste"])
        self.fila.enviados.esquecer(alt["id"])
        self.assertEqual(self.fila.enviados.quantidade(), 0)


class TesteLembretes(unittest.TestCase):
    def visao(self):
        from nucleo import dados as d
        trabalhos = [
            {"id": 1, "data": "2026-12-10", "horario": "07:00", "evento": "Corrida X", "particular": False,
             "plataforma": "Fotop", "local": "Parque", "status": "Agendado"},
            {"id": 2, "data": "2026-12-12", "horario": "", "evento": "Casamento", "particular": True,
             "cliente": "Ana", "status": "Agendado"},
            {"id": 3, "data": "2026-12-11", "horario": "10:00", "evento": "Cancelado", "particular": False,
             "status": "Cancelado"},
            {"id": 4, "data": "2027-06-01", "horario": "10:00", "evento": "Longe", "particular": False,
             "status": "Agendado"},
        ]
        return d.montar({"trabalhos": trabalhos}, [], [], hoje=HOJE)

    def test_calcula_vespera_e_antes(self):
        from datetime import datetime
        from nucleo import lembretes
        a = lembretes.ajustes({})
        lista = lembretes.calcular(self.visao(), a, agora=datetime(2026, 12, 6, 12, 0))
        self.assertEqual([x["quando"] for x in lista],
                         ["2026-12-09T20:00", "2026-12-10T05:00", "2026-12-11T20:00"])
        self.assertEqual(lista[0]["titulo"], "Amanhã: Corrida X")
        self.assertIn("07:00 · Parque · Fotop", lista[0]["texto"])
        self.assertEqual(lista[1]["titulo"], "Daqui a 2 h: Corrida X")
        self.assertEqual(len({x["chave"] for x in lista}), 3)

    def test_ajustes(self):
        from datetime import datetime
        from nucleo import lembretes
        agora = datetime(2026, 12, 6, 12, 0)
        so_part = lembretes.ajustes({"lembretes": {"plataformas": False, "antes": False, "vespera_hora": "21:00"}})
        self.assertEqual([x["quando"] for x in lembretes.calcular(self.visao(), so_part, agora)],
                         ["2026-12-11T21:00"])
        self.assertEqual(lembretes.calcular(self.visao(), lembretes.ajustes({"lembretes": {"ligado": False}}), agora),
                         [])
        # horário inválido salvo volta para o padrão
        self.assertEqual(lembretes.ajustes({"lembretes": {"vespera_hora": "3:00"}})["vespera_hora"], "20:00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
