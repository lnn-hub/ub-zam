#!/usr/bin/env bash
# Flutter-ийн android/, ios/ хавтсуудыг үүсгээд шаардлагатай зөвшөөрлүүдийг нэмнэ.
# Flutter SDK суулгасны дараа нэг удаа ажиллуулна:  ./tool/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

flutter create --org mn.ubzam --project-name ub_zam --platforms=android,ios .

# flutter create-ийн жишээ тест (MyApp) энэ төсөлд ажиллахгүй
if grep -q "MyApp" test/widget_test.dart 2>/dev/null; then
  rm test/widget_test.dart
fi

python3 tool/patch_platforms.py
flutter pub get
echo "Бэлэн. Эмулятор асаагаад:  flutter run"
