"""
Atualização do app (fora da Play Store o Android não deixa atualizar sem você tocar):

1. ao abrir (no máximo a cada 6 horas) o app pergunta ao GitHub qual é a última versão publicada
   (Releases do repositório; ele é público, não precisa de senha);
2. se for mais nova, a tela inicial mostra "Versão X disponível — Atualizar";
3. Atualizar abre o download do APK; o Android pergunta "Instalar?" e o app é atualizado
   por cima, sem perder login, fila nem nada (todos os APKs têm a mesma assinatura).
"""

import re
import time

from .config import TESTE

REPOSITORIO = "cristiancrocha85/AppSistemaFotografico"
API = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
ARQUIVO_APK = "app-sistema-fotografico-teste.apk" if TESTE else "app-sistema-fotografico-oficial.apk"
INTERVALO = 6 * 3600


def versao_tupla(texto) -> tuple:
    numeros = re.findall(r"\d+", str(texto or ""))
    return tuple(int(n) for n in numeros[:3]) or (0,)


def notas_da_versao(corpo: str) -> list:
    """Linhas '- novidade' do texto da Release."""
    saida = []
    for linha in (corpo or "").splitlines():
        linha = linha.strip()
        if linha[:1] in "-*•" and len(linha) > 2:
            saida.append(linha[1:].strip())
    return saida[:8]


def verificar(http, versao_atual: str):
    """{'versao', 'url', 'notas'} se tiver versão mais nova; None se não tiver (ou sem internet)."""
    r = http.get(API, headers={"Accept": "application/vnd.github+json",
                               "User-Agent": "sistema-fotografico-celular"}, timeout=15)
    if r.status_code != 200:
        return None
    d = r.json()
    nova = str(d.get("tag_name") or "").lstrip("vV")
    if not nova or versao_tupla(nova) <= versao_tupla(versao_atual):
        return None
    url = next((a.get("browser_download_url") for a in d.get("assets") or []
                if a.get("name") == ARQUIVO_APK), None)
    if not url:
        return None
    return {"versao": nova, "url": url, "notas": notas_da_versao(d.get("body", "")),
            "verificado_em": time.time()}


def precisa_verificar(dados_config: dict) -> bool:
    return time.time() - float(dados_config.get("atualizacao_verificada", 0) or 0) > INTERVALO
