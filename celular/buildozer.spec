[app]
# Este arquivo é o do app de TESTE. Para o oficial, o GitHub troca sozinho
# (veja .github/workflows/gerar-apk.yml): title, package.name, ícone e abertura.
title = Sistema Fotografico Teste
package.name = sistemafotograficoteste
package.domain = com.sistemafotografico

source.dir = .
source.include_exts = py,png,jpg,kv,json,ttf
source.exclude_dirs = bin,.buildozer,testes,android

# A versão vem de nucleo/versao.py (o mesmo número que aparece no app)
version.regex = __version__ = ['"](.*)['"]
version.filename = %(source.dir)s/nucleo/versao.py

requirements = python3,kivy,certifi

icon.filename = %(source.dir)s/assets/icone_teste.png
presplash.filename = %(source.dir)s/assets/abertura_teste.png
android.presplash_color = #0B0E13

orientation = portrait
fullscreen = 0

# Lembretes: só a permissão de mostrar notificação (Android 13+). As permissões de alarme exato
# e de iniciar com o celular (1.0.7) impediam a atualização por cima em alguns celulares.
android.permissions = INTERNET,POST_NOTIFICATIONS
# Código Java dos lembretes (BroadcastReceiver) e o hook que o registra no AndroidManifest.xml
android.add_src = android/java
p4a.hook = android/hook.py
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

# Versões travadas (as mesmas do Controle Financeiro; as mais novas quebram o APK)
android.ndk = 25b
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 0
