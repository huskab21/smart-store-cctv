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
MVP (Weeks 2–4): one small app on the store's existing cashier PC

Cameras ─▶ DVR ──(same router)──▶ Cashier PC (our app) ──(internet)──▶ Telegram
                                     └─ POS keeps running as before

Later (behaviour alerts): a separate mini PC with Frigate + tracking + pose
```

MVP: empty-shelf alerts only. The app takes a few snapshots, never continuous video. It only connects outbound and never touches POS data.

| Хэсэг | Хэрэгсэл | Лиценз |
|---|---|---|
| Video, recording, zones | [Frigate](https://github.com/blakeblackshear/frigate) | MIT |
| Tracking | [ByteTrack](https://github.com/ifzhang/ByteTrack) | MIT |
| Pose | [RTMPose / MMPose](https://github.com/open-mmlab/mmpose) | Apache-2.0 |
| Shelf model | YOLOX / RTMDet, trained on our own photos | Apache-2.0 |

Дэлгэрэнгүй: [docs/roadmap.md](docs/roadmap.md), [docs/licenses.md](docs/licenses.md).

## Туршилт (Demos)

Хоёр туршилт утасны хөтөч дээр шууд ажиллана. Зураг, бичлэг төхөөрөмжөөс гарахгүй.

| Хуудас | Юу хийдэг | Код |
|---|---|---|
| https://smart-store-cctv.vercel.app/demo/ | Бараа аваад халаас, өвөр, уутанд хийхийг биеийн цэгээр (MediaPipe pose) таньж, дүрэм ба оноогоор дохио өгнө. Бичлэг хийж JSON татаж болно. | `landing/demo/` |
| https://smart-store-cctv.vercel.app/shelf/ | Тавиурын давхар бүрийг дүүрэн үеийн зурагтай харьцуулж, хоосорсон эсэхийг тэмдэглэнэ. | `landing/shelf/` |

### Бараа авсны дараах хоёр үр дүн (Two outcomes after a pick)

Хүн тавиураас бараа авсны дараа систем зөвхөн хоёр зүйлийг ялгана:

| Үр дүн | Юу харагдах вэ | Төлөв |
|---|---|---|
| **Ил барьсан** (`carried`) | Бараа гарт, сагсанд, харагдаж байна. Хэрэглэгч касс руу явна. | Хэвийн, дохио өгөхгүй |
| **Нуусан** (`suspicious`) | Бараа шууд халаас, өвөр (хувцасны дотор) эсвэл цүнхэнд орж, харагдахаа больсон. | Сэжигтэй, ажилтан шалгана |

Барааг буцааж тавьсан (`put_back`) бол тусад нь тоологдоно. Демо дээр «Ил барьсан» ба «Нуусан» гэсэн хоёр тоологч гарна, `node tools/replay.mjs` мөн бичлэг бүрийн дүнг гаргана. Систем хэнийг ч хулгайч гэж нэрлэхгүй, «шалгаарай» гэж л хэлнэ.

Шалгах:

```sh
node --test landing/demo/*.test.js landing/shelf/*.test.js tools/*.test.mjs
node tools/replay.mjs recording-....json   # rule vs score recall, false alarms per hour
```

Бичлэгийн өдрийн заавар: [docs/pilot/recording-session.md](docs/pilot/recording-session.md).

## Баг ба үүрэг (Team and roles)

5 хүнтэй баг. Хүн бүр 1-р долоо хоногт нэг гаралт (deliverable) хариуцна, дараа нь нэг техник хэсгийг эзэмшинэ.
A team of 5. Each person owns one Week 1 deliverable, then one technical part. The 5th member joins soon; roles will be rebalanced then.

| # | Role | Week 1 (no product code) | Week 2+ | Owner |
|---|---|---|---|---|
| 1 | **Lead / PM** | Plan, class pitch, collect feedback; review and merge PRs | Frigate, cameras, deploy (`deploy/frigate`) | @huskab21 |
| 2 | **Research** | Compare open-source tools and licences; short legal note; recommend the stack ([docs/research](docs/research/open-source.md)) | Behaviour: tracking, pose, rules (`services/behaviour`) | @batturnarankhuu1-a11y |
| 3 | **Customer** | 2+ store-owner interviews ([guide](docs/interviews/guide.md)); find a pilot store and its camera details | Pilot store contact, data collection and labelling, in-store testing | @undrakhb |
| 4 | **Web** | Landing page with waitlist form, live | Alerts: Telegram bot and alert-review UI (`services/notifier`) | @Narbadrakh |
| 5 | **ML** | Test a pretrained detector on sample shelf photos (notebook only); plan the shelf dataset | Empty-shelf model (`services/shelf-monitor`) | @huskab21 |

## 1-р долоо хоног (Week 1 — Idea and feedback)

Product code хараахан бичихгүй: асуудал бодит гэдгийг батална.
No product code yet: prove the problem is real.

- [ ] 2 client interviews — Customer
- [ ] Pitch the idea in class, collect feedback — Lead
- [x] Repo, roles, README ready — Lead
- [ ] Landing page with waitlist form live — Web
- [ ] Open-source research and stack recommendation — Research
- [ ] Shelf-detector feasibility test — ML

Ажлыг [Issues](../../issues) дээр хуваарилна. Work is tracked in Issues.

## Хувь нэмэр оруулах (Contributing)

[CONTRIBUTING.md](CONTRIBUTING.md)-г уншина уу.

## Нууцлал (Privacy)

Камерын бичлэг, зураг, царайны өгөгдөл, нууц үг, токеныг **хэзээ ч** энэ repo-д commit хийхгүй.
Never commit camera footage, images, face data, passwords or tokens to this repo.

## License

[MIT](LICENSE)
