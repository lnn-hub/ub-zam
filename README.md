# УБ Зам

Улаанбаатарын жолооч нарт зориулсан, монгол хэлтэй навигаци. Дугаарын хязгаарлалтыг мэддэг,
алхам алхмаар заавар өгнө: *"300 метрийн дараа баруун тийш эргэнэ үү"*.

```
backend/   Python + FastAPI — маршрут, монгол заавар, дугаарын хязгаарлалт
app/       Flutter — газрын зураг, навигаци, дуут заавар
docker-compose.yml   Valhalla маршрутын сервер (OpenStreetMap)
```

## Хурдан эхлэх

```bash
./dev.sh          # Docker → Valhalla → backend-ийг нэг дор асаана
./dev.sh demo     # туршилтын түгжрэлийн өгөгдөлтэй
```

Доорх 1, 2-р алхмыг энэ скрипт автоматаар хийнэ.

## 1. Valhalla асаах

Docker Desktop асаагаад:

```bash
docker compose up -d
docker logs -f valhalla      # анх удаа 10–30 минут болно
```

Шалгах:

```bash
curl http://localhost:8002/route --data '{"locations":[{"lat":47.9188,"lon":106.9176},{"lat":47.8870,"lon":106.9120}],"costing":"auto","units":"kilometers"}'
```

## 2. Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest              # тестүүд (Valhalla шаардлагагүй)
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

http://localhost:8000/docs дээр `/route`, `/restriction`-ийг туршина.

| Файл | Юу хийдэг |
|---|---|
| `app/main.py` | `/route`, `/restriction` API |
| `app/instructions_mn.py` | Valhalla-гийн маневр → монгол заавар, зайг монголоор хэлэх |
| `app/restrictions.py` + `data/restrictions.json` | Дугаарын хязгаарлалт. Журам өөрчлөгдөхөд зөвхөн JSON-ыг засна |
| `data/zones.geojson` | Хязгаарлалтын бүсийн хил. **Хоосон** — журмын дагуу зурж нэмнэ |
| `data/landmarks.json` | Уулзварын нэрс ("Их дэлгүүрийн уулзвараас..."). Координатыг шалгаад `verified: true` болгоно |

## 3. Flutter апп

[Flutter SDK](https://docs.flutter.dev/get-started/install) суулгаад:

```bash
cd app
./tool/setup.sh          # android/, ios/ хавтас үүсгэж зөвшөөрлүүдийг нэмнэ (нэг удаа)
flutter test             # навигацийн тестүүд
flutter run              # Android эмулятор дээр
```

Жинхэнэ утсан дээр backend-ийн хаягийг заана:
`flutter run --dart-define=BACKEND_URL=http://<компьютерийн-IP>:8000`

Аппад газрын зураг дээр эхлэл, төгсгөлөө дарахад маршрут гарна. **Эхлүүлэх** товч GPS-ээр
навигаци хийнэ. Debug горимд **Туршилтаар явуулах** товч маршрутын дагуу машин явж буйг дуурайлгана.
Ингэснээр эмулятор дээр дуут зааврыг шалгах боломжтой.

## Түгжрэлийн өгөгдөл

Хэрэглэгч зөвшөөрвөл навигацийн үеийн GPS-ийг бичнэ. Аялал дуусахад эхлэл, төгсгөлийн 200 м-ийг
**утсан дээр** хасаад `POST /probes` руу илгээнэ. Backend нь Valhalla-гийн `trace_attributes`-ээр
мөрийг замын хэсгүүдэд тааруулж, хэсэг × гараг × 5 минут бүрийн хурдны тоолуурыг
(`data/probes.sqlite3`) нэмэгдүүлнэ. Түүхий цэг, аяллын мөр, хэрэглэгчийн мэдээлэл хадгалагдахгүй.

- `GET /traffic/summary` — хэдэн хэсэгт, хэдэн хэмжилт цугласан
- `GET /traffic/edges/{edge_id}` — нэг хэсгийн цаг бүрийн дундаж хурд

**Хамгийн хурдан замыг сонгох** (`app/traffic.py`): `/route` нь Valhalla-гаас 3 хүртэл маршрут авч,
маршрут бүрийн замын хэсгүүдэд тухайн гараг, цагийн (±5 мин, 3-аас доошгүй хэмжилт) хурдыг хэрэглэн
хугацааг тооцоод хамгийн хурданыг сонгоно. Хариунд `traffic_duration_min`, `traffic_coverage` орно.

## Газар хайх

`GET /search?q=Зайсан` — OpenStreetMap Nominatim. Нийтийн серверийн дүрмээр секундэд 1 хүсэлт,
кэштэй. Апп бичих бүрт биш, хайх товч дарахад хайна.

## Мэдэж байх зүйлс

- **Хугацаа нь түгжрэлгүй үеийнх.** Түгжрэлийн өгөгдөл цуглуулж, Valhalla-гийн traffic tile болгосны
  дараа бодит хугацаа гарна. Backend аль хэдийн `depart_at`-ийг Valhalla руу дамжуулдаг.
- **Монгол дуу хоолой.** Ихэнх Android утсанд mn-MN TTS байдаггүй. Тэр үед заавар зөвхөн дэлгэцэнд
  гарна. Дараагийн алхам нь хэллэгүүдийг бичүүлж аппад хадгалах (`app/lib/voice.dart`).
- **Google Routes API** ашиглаагүй. Түүний хариугаар өгөгдлийн сан бүрдүүлэх, OSM газрын зураг дээр
  харуулахыг нөхцөл нь хязгаарладаг.
- `tile.openstreetmap.org` зөвхөн туршилтад. Дэлгүүрт гаргахаас өмнө `--dart-define=TILE_URL=...`-ээр
  MapTiler эсвэл өөрийн tile сервер рүү шилжинэ.
