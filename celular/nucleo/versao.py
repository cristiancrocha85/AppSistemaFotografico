# Versão do app do celular. O buildozer.spec lê este número (version.regex),
# então o APK e o que aparece no app são sempre iguais. Suba a cada mudança.
__version__ = "1.0.9"

NOVIDADES = {
    "1.0.9": [
        "Sincroniza sozinho só ao abrir o app; voltando do segundo plano, não",
        "Para atualizar na hora: puxe a tela Início para baixo (Agenda e Plataformas não puxam mais)",
    ],
    "1.0.8": [
        "Correção: a 1.0.7 não instalava por cima em alguns celulares",
        "Notificações continuam: véspera e horas antes de cada trabalho (Ajustes → Notificações)",
        "Depois de reiniciar o celular, abra o app uma vez para os lembretes voltarem",
    ],
    "1.0.7": [
        "Notificações: lembrete na véspera e algumas horas antes de cada trabalho, mesmo com o app fechado",
        "Em Ajustes → Notificações: escolha os horários, se avisa plataformas e/ou particulares, e teste",
        "Atualizações do app pelo endereço novo do GitHub (AppSistemaFotografico)",
    ],
    "1.0.6": [
        "Agenda: troque de mês pelas setas, arrastando o calendário para o lado ou tocando no nome do mês",
        "Agenda: botão Voltar para hoje",
    ],
    "1.0.5": [
        "Avisa quando tem versão nova do app e atualiza com 2 toques",
        "Assinatura fixa: as próximas versões instalam por cima, sem perder nada",
    ],
    "1.0.4": [
        "Novo trabalho particular: lista suspensa com os clientes cadastrados (com busca)",
    ],
    "1.0.3": [
        "Dropbox: app próprio do Sistema Fotográfico (conecte de novo nos Ajustes)",
    ],
    "1.0.2": [
        "Correção na geração do APK (versão das ferramentas do Android fixada)",
    ],
    "1.0.1": [
        "Funciona com app do Dropbox do tipo \"App folder\" (o PC acha a pasta sozinho)",
    ],
    "1.0.0": [
        "Primeira versão: Início, Agenda, Clientes, Plataformas, Dias livres e Ajustes",
        "Cadastrar trabalho e cliente pelo celular (o PC aplica ao abrir)",
        "Remarcar, aguardar nova data, cancelar e 'não compareci'",
        "Saldo das plataformas: liberado, bloqueado e total",
        "WhatsApp, ligar e mapa direto do trabalho e do cliente",
        "Funciona sem internet: os pedidos ficam na fila e vão depois",
        "Tema claro, escuro e automático",
    ],
}
