"""The dashboard's /footfall page: people visible now, shop entries and floor crossings for a chosen span."""

import html
from datetime import datetime, timedelta
from pathlib import Path

from footfall import BUCKETS, read_crossings, read_now, summarize, totals

BY_TEXT = {"hour": "Цагаар", "day": "Өдрөөр", "month": "Сараар"}
ROLE_TEXT = {"entrance": "Үүд", "floor": "Давхар"}


def parse_span(query: dict, today: datetime) -> tuple[datetime, datetime, str]:
    """from / to / by from the URL; bad or missing values fall back to today, by hour."""
    def read(name: str, default: datetime) -> datetime:
        try:
            return datetime.fromisoformat(query.get(name, [""])[0])
        except ValueError:
            return default

    day = today.replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = read("from", day), read("to", day + timedelta(days=1))
    by = query.get("by", ["hour"])[0]
    if end <= start:
        start, end = day, day + timedelta(days=1)
    return start, end, by if by in BUCKETS else "hour"


def footfall_page(folder: Path, start: datetime, end: datetime, by: str, now: datetime | None = None) -> str:
    rows = read_crossings(folder, start, end)
    head = totals(rows)
    cameras = "".join(
        f"<li>{html.escape(str(c.get('cam', '')))} ({ROLE_TEXT.get(c.get('role'), '')}): "
        f"<b>{int(c.get('visible', 0)) if c['fresh'] else '—'}</b></li>" for c in read_now(folder, now=now))
    shown = (head["male"] + head["female"]) or 1
    table = "".join(
        f"<tr><td>{html.escape(c['bucket'])}</td><td>{html.escape(c['cam'])}</td><td>{ROLE_TEXT.get(c['role'], '')}</td>"
        f"<td>{c['in']}</td><td>{c['out']}</td><td>{c['male']}</td><td>{c['female']}</td><td>{c['unknown']}</td></tr>"
        for c in summarize(rows, by))
    options = "".join(f'<option value="{k}"{" selected" if k == by else ""}>{v}</option>' for k, v in BY_TEXT.items())
    return f"""<!DOCTYPE html><html lang="mn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Хүний урсгал</title>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:0 auto;padding:16px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:6px;text-align:right}}
td:first-child,th:first-child,td:nth-child(2),th:nth-child(2),td:nth-child(3),th:nth-child(3){{text-align:left}}
section{{border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0}}input,select,button{{font-size:16px;padding:6px}}</style></head>
<body><h1>Хүний урсгал</h1><p><a href="/">← Сэжигтэй үйлдлүүд</a></p>
<form method="get" action="/footfall">
<label>Эхлэх <input type="datetime-local" name="from" value="{start:%Y-%m-%dT%H:%M}"></label>
<label>Дуусах <input type="datetime-local" name="to" value="{end:%Y-%m-%dT%H:%M}"></label>
<select name="by" aria-label="Бүлэглэх">{options}</select> <button>Харах</button></form>
<section><h2>Яг одоо камерт харагдаж буй хүн</h2><ul>{cameras or "<li>Тоологч ажиллаагүй байна.</li>"}</ul></section>
<section><h2>Дэлгүүрт орсон (үүдний камер)</h2><p><b>{head["entered"]}</b> удаа орсон.
Харагдсан хүйсээр: эрэгтэй {head["male"]} ({head["male"] / shown:.0%}), эмэгтэй {head["female"]}
({head["female"] / shown:.0%}), тодорхойгүй {head["unknown"]}.</p>
<p><small>Хүйс бол камерын зургаас гаргасан таамаг, баталгаатай биш. Нэг хүн хоёр орвол хоёр тоологдоно.</small></p></section>
<section><h2>Давхрын шугам давсан</h2><p><b>{head["floor_crossings"]}</b> (орох + гарах). Дэлгүүрт орсон тоонд нэмэгдэхгүй.</p></section>
<table><tr><th>Хугацаа</th><th>Камер</th><th>Төрөл</th><th>Орсон</th><th>Гарсан</th><th>Эрэгтэй</th><th>Эмэгтэй</th><th>Тодорхойгүй</th></tr>
{table or '<tr><td colspan="8">Энэ хугацаанд бүртгэл алга.</td></tr>'}</table></body></html>"""
