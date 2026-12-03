# smart-store-cctv

Дэлгүүрийн одоо байгаа CCTV камерыг илүү ухаалаг болгох open-source төсөл.
An open-source project that makes a store's existing CCTV cameras smarter.

## Зорилго (Goals)

1. **Хоосон тавиур** — бараа дуусахад мэдэгдэх (empty / out-of-stock shelf alerts).
2. **Сэжигтэй үйлдэл** — тавиураас бараа аваад кассаар ороогүй гарц руу явбал ажилтанд "шалгаарай" гэж мэдэгдэх (suspicious-behaviour alerts for staff review).
3. **Мэдэгдэл, бичлэг** — утсанд мэдэгдэл, үйл явдлын бичлэг (notifications and event clips).

Систем хэнийг ч автоматаар буруутгахгүй: сүүлийн шийдвэрийг үргэлж хүн гаргана.
The system never accuses anyone automatically; a person always makes the final call.

## Бүтэц (Architecture)

```
Camera (RTSP) ─▶ Frigate (record, detect, zones) ─▶ our services
                                                    ├─ shelf-monitor   (empty shelf model)
                                                    ├─ behaviour       (tracking + pose + rules)
                                                    └─ notifier        (Telegram / app alerts)
```

| Хэсэг | Хэрэгсэл | Лиценз |
|---|---|---|
| Video, recording, zones | [Frigate](https://github.com/blakeblackshear/frigate) | MIT |
| Tracking | [ByteTrack](https://github.com/ifzhang/ByteTrack) | MIT |
| Pose | [RTMPose / MMPose](https://github.com/open-mmlab/mmpose) | Apache-2.0 |
| Shelf model | YOLOX / RTMDet, trained on our own photos | Apache-2.0 |

Дэлгэрэнгүй: [docs/roadmap.md](docs/roadmap.md), [docs/licenses.md](docs/licenses.md).

## Хувь нэмэр оруулах (Contributing)

[CONTRIBUTING.md](CONTRIBUTING.md)-г уншина уу.

## Нууцлал (Privacy)

Камерын бичлэг, зураг, царайны өгөгдөл, нууц үг, токеныг **хэзээ ч** энэ repo-д commit хийхгүй.
Never commit camera footage, images, face data, passwords or tokens to this repo.

## License

[MIT](LICENSE)
