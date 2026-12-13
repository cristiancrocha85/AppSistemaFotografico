"""
Lembretes dos trabalhos da agenda (notificações do celular).

Aqui só se calcula QUAIS avisos existem e QUANDO (sem Kivy nem Android: dá para testar no PC).
Quem agenda no Android é nucleo/notificacoes.py, que entrega esta lista para o Java
(celular/android/java/.../Lembretes.java). O Android dispara cada aviso na hora certa, mesmo
com o app fechado, e agenda de novo sozinho depois que o celular reinicia.

Ajustes (config.json → "lembretes"):
  ligado        liga/desliga tudo
  vespera       aviso no dia anterior, no horário vespera_hora ("20:00")
  antes         aviso antes_horas antes do horário do trabalho (só para trabalho com horário)
  plataformas   avisar trabalhos de plataforma
  particulares  avisar trabalhos particulares (clientes)
"""

from datetime import date, datetime, timedelta

from .dados import ativos

PADRAO = {"ligado": True, "vespera": True, "vespera_hora": "20:00", "antes": True, "antes_horas": 2,
          "plataformas": True, "particulares": True}
OPCOES_VESPERA = ("18:00", "19:00", "20:00", "21:00", "22:00")
OPCOES_ANTES = (1, 2, 3, 4, 6)
DIAS_A_FRENTE = 45          # só agenda os trabalhos das próximas semanas (o app reagenda ao abrir)
MAXIMO = 100                # limite de avisos agendados de uma vez


def ajustes(dados_config: dict) -> dict:
    """Os ajustes salvos, completados com o padrão."""
    a = dict(PADRAO)
    salvos = dados_config.get("lembretes")
    if isinstance(salvos, dict):
        a.update({k: v for k, v in salvos.items() if k in PADRAO})
    if a["vespera_hora"] not in OPCOES_VESPERA:
        a["vespera_hora"] = PADRAO["vespera_hora"]
    if a["antes_horas"] not in OPCOES_ANTES:
        a["antes_horas"] = PADRAO["antes_horas"]
    return a


def _horario(t) -> tuple[int, int] | None:
    texto = (t.get("horario") or "").strip()
    try:
        h, m = texto.split(":")[:2]
        h, m = int(h), int(m)
    except (ValueError, AttributeError):
        return None
    return (h, m) if 0 <= h < 24 and 0 <= m < 60 else None


def _quem(t) -> str:
    if t.get("particular"):
        return t.get("cliente") or "Particular"
    return t.get("plataforma") or ""


def _detalhe(t) -> str:
    partes = [t.get("horario") or "", t.get("local") or "", _quem(t)]
    return " · ".join(p for p in partes if p)


def calcular(v, a: dict, agora: datetime | None = None) -> list[dict]:
    """[{chave, quando ("aaaa-mm-ddThh:mm", hora do celular), titulo, texto}], em ordem de horário.
    Os que claramente já passaram ficam de fora; o Java confere na hora de agendar."""
    if not a.get("ligado"):
        return []
    agora = agora or datetime.now()
    limite = agora.date() + timedelta(days=DIAS_A_FRENTE)
    saida = []
    for t in ativos(v):
        dia: date = t["_data"]
        if dia < agora.date() or dia > limite or t.get("status") == "Realizado":
            continue
        if t.get("particular") and not a.get("particulares"):
            continue
        if not t.get("particular") and not a.get("plataformas"):
            continue
        evento = t.get("evento") or t.get("tipo") or "Trabalho"
        base = f"{t.get('id')}|{dia.isoformat()}|{t.get('horario', '')}"
        hm = _horario(t)
        if a.get("vespera"):
            h, m = (int(x) for x in a["vespera_hora"].split(":"))
            quando = datetime.combine(dia - timedelta(days=1), datetime.min.time()).replace(hour=h, minute=m)
            saida.append({"chave": base + "|vespera", "quando": quando,
                          "titulo": f"Amanhã: {evento}", "texto": _detalhe(t) or "Trabalho marcado para amanhã"})
        if a.get("antes") and hm:
            inicio = datetime.combine(dia, datetime.min.time()).replace(hour=hm[0], minute=hm[1])
            horas = int(a["antes_horas"])
            quando = inicio - timedelta(hours=horas)
            saida.append({"chave": base + f"|antes{horas}", "quando": quando,
                          "titulo": f"Daqui a {horas} h: {evento}", "texto": _detalhe(t)})
    # Folga de 14 h: se o relógio do Python estiver em outro fuso, o Java (que usa o fuso do
    # celular) é quem descarta de vez os que já passaram.
    saida = [s for s in saida if s["quando"] > agora - timedelta(hours=14)]
    saida.sort(key=lambda s: s["quando"])
    for s in saida:
        s["quando"] = s["quando"].strftime("%Y-%m-%dT%H:%M")
    return saida[:MAXIMO]
