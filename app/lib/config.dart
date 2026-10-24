/// Backend-ийн хаяг. Android эмулятороос компьютерийн localhost руу 10.0.2.2-оор ханддаг.
/// Жинхэнэ утсанд:  flutter run --dart-define=BACKEND_URL=http://192.168.1.10:8000
const String backendUrl = String.fromEnvironment(
  'BACKEND_URL',
  defaultValue: 'http://10.0.2.2:8000',
);

/// Сүхбаатарын талбай.
const double ubCenterLat = 47.918;
const double ubCenterLon = 106.917;

/// tile.openstreetmap.org-г зөвхөн туршилтад ашиглана. Дэлгүүрт гаргахаас өмнө
/// MapTiler эсвэл өөрийн tile сервер рүү шилжинэ.
const String tileUrl = String.fromEnvironment(
  'TILE_URL',
  defaultValue: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
);

const String appPackageName = 'mn.ubzam.ub_zam';
