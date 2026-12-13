# Sistema Fotográfico — app do celular (Android)

App Android do Sistema Fotográfico: mostra a agenda, o evento de hoje, o próximo evento,
as vendas do mês, o saldo das plataformas (liberado / bloqueado / total), os dias livres,
o fluxo de trabalho e os clientes. Pelo celular dá para cadastrar trabalho e cliente,
remarcar, cancelar, marcar "não compareci" e alterar horário/local/nome.

O celular **nunca abre o banco**. Ele troca arquivos com o sistema do PC por uma pasta
na nuvem (igual ao app do Controle Financeiro). Detalhes: `PROTOCOLO.md`.

## Duas versões

| | Teste | Oficial |
|---|---|---|
| Nome no celular | Sistema Fotografico Teste | Sistema Fotografico |
| Pacote | `com.sistemafotografico.sistemafotograficoteste` | `com.sistemafotografico.sistemafotografico` |
| Ícone | obturador com faixa **TESTE** | obturador |
| Nuvem (padrão) | Dropbox | OneDrive |
| Pasta | `Sistema Fotografico/celular_teste` | `Sistema Fotografico/celular` |
| Conversa com | `python main.py` (modo de teste do PC) | o sistema instalado |

As duas podem ficar instaladas juntas no celular.

## Ligar no PC

Sistema Fotográfico → **Configurações → Celular** → marque **App do celular pelo** e escolha
a nuvem (Dropbox no teste, OneDrive no oficial). O sistema cria a pasta e grava o `resumo.json`.
Ele troca os dados ao abrir, ao fechar e no botão **Atualizar agora**.

## Gerar os APKs (GitHub)

A cada envio que mexe em `celular/` o GitHub gera os dois APKs e publica uma **Release**
(`vX.Y.Z`, o número de `celular/nucleo/versao.py`) com os dois arquivos. Para gerar sem mudar
nada: aba **Actions** → **Gerar APK do celular** → **Run workflow**.

Baixar: aba **Releases** (lado direito da página do repositório) → `app-sistema-fotografico-teste.apk`
ou `app-sistema-fotografico-oficial.apk`.

### Chave de assinatura (obrigatória)

Os APKs são assinados sempre com a mesma chave, senão o Android não deixa instalar a versão
nova por cima (teria que desinstalar e perder os dados do app). A chave fica num segredo do GitHub:
**Settings → Secrets and variables → Actions → New repository secret**, nome `CHAVE_APP_BASE64`,
valor = o conteúdo do arquivo `CHAVE_APP_BASE64.txt` (guardado no PC, fora do GitHub).
**Não perca esse arquivo**: sem ele, uma versão nova não instala por cima da antiga.

### Atualização do app

Ao abrir (no máximo a cada 6 horas) o app confere a última Release. Se tiver versão nova, a tela
inicial mostra **Versão X disponível → Atualizar**: o celular baixa o APK e o Android pergunta
**Instalar**. Também dá para procurar em **Ajustes → Atualização do app**.

Versão nova do app: troque o número em `celular/nucleo/versao.py` (e as novidades, que aparecem
no aviso do celular).

## Pastas

```
celular/
  main.py            abre o app (no Teste grava Download/sistema_fotografico_log.txt)
  app.py             o app: navegação, sincronização, pedidos
  nucleo/            regras sem tela (dá para testar no PC)
    config.py        TESTE = True/False, pastas, serviço padrão
    fila.py          pedidos na fila / enviados / resumo do PC
    dados.py         junta o resumo do PC com os pedidos ainda não aplicados
    armazenamento.py OneDrive e Dropbox
    lembretes.py     quais notificações e quando (véspera / horas antes), pelos Ajustes
    notificacoes.py  ponte para o Android (agenda os lembretes)
  android/           Lembretes.java (mostra o aviso e reagenda ao reiniciar o celular)
                     e hook.py (registra o Lembretes no AndroidManifest.xml)
  ui/                telas (Início, Agenda, Trabalho, Novo, Clientes, Plataformas, Dias livres, Ajustes)
  assets/            ícones, abertura, fontes
ferramentas/gerar_imagens.py   refaz os ícones a partir de assets/logo_origem.png (obturador do PC)
testes/teste_nucleo.py         testa celular → nuvem → resumo → celular
```

Testar no PC: `python testes/teste_nucleo.py`
