"""
Ponte entre o app (Python) e os lembretes do Android (android/java/.../Lembretes.java).

No PC (testes) nada acontece: as funções só devolvem False/0.
"""

import json

from kivy.utils import platform

CLASSE = "com.sistemafotografico.lembretes.Lembretes"
PERMISSAO = "android.permission.POST_NOTIFICATIONS"


def _contexto_e_classe():
    from jnius import autoclass
    return autoclass("org.kivy.android.PythonActivity").mActivity, autoclass(CLASSE)


def _sdk() -> int:
    from jnius import autoclass
    return autoclass("android.os.Build$VERSION").SDK_INT


def pedir_permissao(depois=None):
    """Android 13+ pergunta "Permitir notificações?" uma vez. depois(ok) é chamado com a resposta."""
    if platform != "android":
        return
    try:
        if _sdk() < 33:
            if depois:
                depois(True)
            return
        from android.permissions import check_permission, request_permissions
        if check_permission(PERMISSAO):
            if depois:
                depois(True)
            return

        def resposta(_permissoes, resultados):
            if depois:
                depois(bool(resultados and resultados[0]))

        request_permissions([PERMISSAO], resposta)
    except Exception:
        pass


def permitido() -> bool:
    """False se o usuário bloqueou as notificações do app no Android."""
    if platform != "android":
        return False
    try:
        ctx, classe = _contexto_e_classe()
        return bool(classe.permitido(ctx))
    except Exception:
        return False


def agendar(lista: list[dict]) -> int:
    """Troca todos os lembretes agendados por esta lista. Devolve quantos ficaram agendados."""
    if platform != "android":
        return 0
    ctx, classe = _contexto_e_classe()
    return int(classe.agendar(ctx, json.dumps(lista, ensure_ascii=False)))


def testar() -> bool:
    if platform != "android":
        return False
    ctx, classe = _contexto_e_classe()
    classe.testar(ctx)
    return True


def abrir_ajustes_do_android():
    """Abre a tela de notificações deste app nas configurações do Android."""
    if platform != "android":
        return
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    ctx = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = Intent("android.settings.APP_NOTIFICATION_SETTINGS")
    intent.putExtra("android.provider.extra.APP_PACKAGE", ctx.getPackageName())
    ctx.startActivity(intent)
