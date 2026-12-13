"""
Ajuste do AndroidManifest.xml na hora de gerar o APK (buildozer.spec → p4a.hook).

O python-for-android não tem opção para registrar um BroadcastReceiver, e os lembretes
precisam de um (android/java/com/sistemafotografico/lembretes/Lembretes.java): é ele que
mostra o aviso na hora marcada.
"""
from pathlib import Path

# Só recebe os alarmes do próprio app (nada de fora, nada ao ligar o celular): depois de
# reiniciar, os lembretes voltam quando o app é aberto.
RECEPTOR = """
    <receiver android:name="com.sistemafotografico.lembretes.Lembretes" android:exported="false" />
"""


def after_apk_build(toolchain):
    manifesto = Path(toolchain._dist.dist_dir) / "src" / "main" / "AndroidManifest.xml"
    texto = manifesto.read_text(encoding="utf-8")
    if "com.sistemafotografico.lembretes.Lembretes" not in texto:
        texto = texto.replace("</application>", RECEPTOR + "</application>", 1)
        manifesto.write_text(texto, encoding="utf-8")
    print("[hook] receptor dos lembretes no AndroidManifest.xml")
