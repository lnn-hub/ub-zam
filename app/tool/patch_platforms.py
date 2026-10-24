"""flutter create-ийн дараа Android, iOS-ийн зөвшөөрлүүдийг нэмнэ. Дахин ажиллуулахад аюулгүй."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "android/app/src/main/AndroidManifest.xml"
PLIST = ROOT / "ios/Runner/Info.plist"

PERMISSIONS = [
    "android.permission.INTERNET",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_COARSE_LOCATION",
]
# Android 11+ дээр flutter_tts дуу хоолойн үйлчилгээг олохын тулд хэрэгтэй.
TTS_QUERY = (
    "<intent>\n"
    '            <action android:name="android.intent.action.TTS_SERVICE" />\n'
    "        </intent>"
)


def patch_manifest() -> None:
    text = MANIFEST.read_text(encoding="utf-8")
    for perm in PERMISSIONS:
        if perm not in text:
            text = text.replace(
                "<application", f'<uses-permission android:name="{perm}" />\n    <application', 1
            )
    if "usesCleartextTraffic" not in text:
        # Хөгжүүлэлтийн үед http://10.0.2.2:8000 руу хандахад хэрэгтэй. Дэлгүүрт гаргахдаа HTTPS руу шилжинэ.
        text = text.replace("<application", '<application\n        android:usesCleartextTraffic="true"', 1)
    if "TTS_SERVICE" not in text:
        if "<queries>" in text:
            text = text.replace("<queries>", "<queries>\n        " + TTS_QUERY, 1)
        else:
            text = text.replace(
                "</manifest>", f"    <queries>\n        {TTS_QUERY}\n    </queries>\n</manifest>", 1
            )
    MANIFEST.write_text(text, encoding="utf-8")
    print(f"Шинэчиллээ: {MANIFEST.relative_to(ROOT)}")


def patch_plist() -> None:
    if not PLIST.exists():
        return
    text = PLIST.read_text(encoding="utf-8")
    additions = []
    if "NSLocationWhenInUseUsageDescription" not in text:
        additions.append(
            "\t<key>NSLocationWhenInUseUsageDescription</key>\n"
            "\t<string>Навигаци хийхэд таны байршил хэрэгтэй.</string>"
        )
    if "NSAppTransportSecurity" not in text:
        additions.append(
            "\t<key>NSAppTransportSecurity</key>\n"
            "\t<dict>\n\t\t<key>NSAllowsLocalNetworking</key>\n\t\t<true/>\n\t</dict>"
        )
    if additions:
        idx = text.rindex("</dict>")
        text = text[:idx] + "\n".join(additions) + "\n" + text[idx:]
        PLIST.write_text(text, encoding="utf-8")
        print(f"Шинэчиллээ: {PLIST.relative_to(ROOT)}")


if __name__ == "__main__":
    patch_manifest()
    patch_plist()
