# Загвар сургалтын тэмдэглэл — 2026-12-15

Нарбадрах · багийн Drive (`data/` → `smart-store-data`) дээрх бүх шошготой бичлэгээр `train.py`-г (XGBoost, `actions.json`) анх удаа өөрийн Mac дээр ажиллуулсан.

## Товчхон

- Шинэ бичлэг `pocket-yt-02.mp4` шошголж нэмсэн (18–21 с халаас: архийг өмдний урд руу хийсэн, дээрээс харсан CCTV).
- `data/labels.csv`-ийн **127 мөр, 101 бичлэгээр** сургасан → `data/models/actions.json` (263 KB, 300 мод).
- **Загварын чанарыг хэмжиж чадаагүй**: normal бичлэг цөөн (11) тул `train.py` урьд үзээгүй бичлэг дээр шалгаагүй, дохионы босго 0.8 хэвээр (хэмжээгүй).
- Позыг зөвхөн `frame` (браузерийн арга) байдлаар уншсан. `boxes` (`detect.py`-ийн арга) уншаагүй, учир нь `models/rfdetr-nano.xml` энэ Mac дээр алга.

## 1. Сургалтад орсон өгөгдөл

| | Тоо |
|---|---|
| Шошготой бичлэг | 101 (`data/samples/`) |
| `labels.csv` мөр | 127: bag 67 · pocket 33 · normal 11 · chest 9 · unsure 6 (ашиглахгүй) |
| Поз | 19 600, 96% кадрт хүн олдсон |
| 1.5 с цонх | 6 962: normal 3 640 · bag 2 752 · pocket 528 · chest 42 |

- Шошгогүй тул орохгүй: `clip1.mp4`, `clip7.mp4`.
- `data/public/` (MNNIT) энэ Mac дээр татагдаагүй. Гэхдээ `data/samples/drive_N.mp4` нь MNNIT-ийн `theft-NNN.mp4`-тэй ижил файл тул хулгайн бичлэгүүд орсон, MNNIT-ийн 90 normal бичлэг ороогүй.
- `--publish` ашиглаагүй: тэр нь зөвхөн `data/public/`-аар сургадаг, демогийн `action-model.json` өөрчлөгдөөгүй.

## 2. Тохиолдсон алдаа ба засвар

1. **`No module named 'xgboost'`**: `.venv`-д сургалтын сангууд суугаагүй байсан.
   `.venv/bin/pip` байхгүй (uv-ээр үүсгэсэн venv) тул:
   ```bash
   cd services/vision
   uv pip install --python .venv/bin/python -r requirements-train.txt   # xgboost 3.4.1
   ```
2. **`libomp.dylib` олдсонгүй**: Mac дээр xgboost OpenMP шаарддаг. `brew install libomp` →
   `Permission denied` (Homebrew өөр хэрэглэгчийнх, админ эрхгүй). scikit-learn өөрийн `libomp`-ийг дагуулж ирдэг тул
   түүнийг заасан, системд юу ч өөрчлөөгүй:
   ```bash
   cd services/vision
   DYLD_LIBRARY_PATH=$PWD/.venv/lib/python3.12/site-packages/sklearn/.dylibs .venv/bin/python train.py
   ```
   Админ эрхтэй хүн нэг удаа `brew install libomp` хийвэл энэ мөр хэрэггүй.

Позын кэш `data/out/poses/`-д хадгалагдсан тул дахин ажиллуулахад хурдан. Лог: `data/out/train-2026-12-15.log`.

## 3. Үр дүн

```
101 clips read as frame, 6962 windows: {'normal': 3640, 'pocket': 528, 'bag': 2752, 'chest': 42}
Too few clips to test on unseen ones: the alert bar stays at 0.8, unmeasured.
saved data/models/actions.json (263 KB, 300 trees)
```

Энэ загвар өмнөхөөсөө (`actions.joblib`, RandomForest) сайн эсэх нь **тодорхойгүй**. Тоо гаргахын тулд доорх 1, 3-р алхам хэрэгтэй.

## 4. Дараагийн алхам

1. [ ] MNNIT-ийн normal бичлэгүүд татах (~300 MB, Drive руу) → урьд үзээгүй бичлэг дээр шалгах, босго хэмжих:
   ```bash
   .venv/bin/python fetch_public.py --only normal
   ```
2. [ ] `export_model.py`-оор `models/rfdetr-nano.xml` гаргах → `boxes` позыг нэмэх (200 бичлэгт ~20 мин). Үгүй бол
   загвар `detect.py` дээр сул (CLAUDE.md: «Train where you serve»).
3. [ ] Дахин `train.py` ажиллуулах (дээрх `DYLD_LIBRARY_PATH`-тай).
4. [ ] chest бичлэг нэмэх: ердөө 42 цонх, бараг сураагүй.
5. [ ] `clip1.mp4`, `clip7.mp4`-г шошголох эсвэл хасах.
