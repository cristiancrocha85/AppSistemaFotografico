"""
Ajuste do AndroidManifest.xml na hora de gerar o APK (buildozer.spec → p4a.hook).

O python-for-android não tem opção para registrar um BroadcastReceiver, e os lembretes
precisam de um (android/java/com/sistemafotografico/lembretes/Lembretes.java): é ele que
mostra o aviso na hora marcada e agenda tudo de novo quando o celular reinicia.
"""
from pathlib import Path

RECEPTOR = """
    <receiver android:name="com.sistemafotografico.lembretes.Lembretes" android:exported="true">
        <intent-filter>
            <action android:name="android.intent.action.BOOT_COMPLETED" />
            <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            <action android:name="android.intent.action.TIME_SET" />
            <action android:name="android.intent.action.TIMEZONE_CHANGED" />
        </intent-filter>
    </receiver>
"""


def after_apk_build(toolchain):
    manifesto = Path(toolchain._dist.dist_dir) / "src" / "main" / "AndroidManifest.xml"
    texto = manifesto.read_text(encoding="utf-8")
    if "com.sistemafotografico.lembretes.Lembretes" not in texto:
        texto = texto.replace("</application>", RECEPTOR + "</application>", 1)
        manifesto.write_text(texto, encoding="utf-8")
    print("[hook] receptor dos lembretes no AndroidManifest.xml")
