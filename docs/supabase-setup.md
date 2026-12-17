# Supabase: shelf pictures for training

Each shelf check (every 10 min by default) sends the picture and a JSON of every shelf's reading to a private
Supabase Storage bucket: `shelf-snapshots/<shop>/<YYYY-MM-DD>/<HHMMSS>.jpg` + `.json`. The JSON's `"label": null`
is for the team to fill in (full / half / empty) before training. Code: `services/vision/cloud_upload.py`.

## 1. Project (once, team side)

1. https://supabase.com → Sign in → **New project** (region: Singapore or Tokyo, nearest to Mongolia).
2. **Project Settings → API** (or **Connect**):
   - **Project URL**: `https://<ref>.supabase.co`
   - **Publishable key** (`sb_publishable_...`), or on older projects the **anon public** key.
   Never put the **secret** / **service_role** key on a shop PC: it can read and delete everything.

## 2. Bucket and policy (SQL Editor → New query → Run)

```sql
-- Private bucket: JPEG and JSON only, 2 MB a file.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('shelf-snapshots', 'shelf-snapshots', false, 2097152, array['image/jpeg', 'application/json'])
on conflict (id) do nothing;

-- Shop PCs (publishable/anon key) may only ADD files to this bucket: no list, read, overwrite or delete.
create policy "shop PCs add shelf snapshots"
on storage.objects for insert to anon
with check (bucket_id = 'shelf-snapshots');
```

### Suspicious-moment clips (`event_clips.py`)

`detect.py` (and so `multi_cam.py`) cuts 20 s around each moment that reaches 7 points (a hiding move or the
action model; 10 is theft) from the DVR's own recording and sends it to a second bucket, with the same key:
`event-clips/<shop>/<YYYY-MM-DD>/ch<N>-<HHMMSS>-<track>.mp4` + `.json` (`"label": null`, to fill in). Needs ffmpeg on
the shop PC (`winget install ffmpeg`) and a Dahua live URL in `camera.txt`; at most one clip per person a minute and
100 a day per camera.

```sql
-- Private bucket: MP4 and JSON only, 10 MB a file (a 20 s substream clip is ~1-2 MB).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('event-clips', 'event-clips', false, 10485760, array['video/mp4', 'application/json'])
on conflict (id) do nothing;

create policy "shop PCs add event clips"
on storage.objects for insert to anon
with check (bucket_id = 'event-clips');
```

Clock: the DVR's clock often differs from the PC's. The clip is asked for in the DVR's time, read from the DVR
(`/cgi-bin/global.cgi?action=getCurrentTime`, same login as RTSP) once an hour; the log says
`DVR clock is +200 s from this PC's`, and each clip's JSON keeps `dvr_offset_s`. If the DVR does not answer, the PC's
time is used and clips may miss: then set the DVR to NTP (Main menu → Setting → System → General → Date&Time).

### One evening hour a day (`daily_hour.py`, two-week pilot from 2026-12-17)

Every evening the shop PC cuts the busiest hour of 18:00-20:00 on camera 1 (most "enter" lines in
`logs/detect-ch1.log`; 18:30-19:30 when there are none) from the DVR's recording, in twelve 5-minute pieces, and
sends them to a third bucket. The team downloads them to `data/samples/shop/` and deletes them in Supabase, so the
bucket holds about one day (~115-230 MB on the substream).

```sql
-- Private bucket: MP4 and JSON only, 50 MB a file (the free plan's limit; a 5-minute substream piece is ~10-20 MB).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('daily-hours', 'daily-hours', false, 52428800, array['video/mp4', 'application/json'])
on conflict (id) do nothing;

create policy "shop PCs add daily hours"
on storage.objects for insert to anon
with check (bucket_id = 'daily-hours');
```

Shop PC, once (Command Prompt in `services\vision`; the theft watch's own copy, next to its `camera.txt`; copy
`supabase.txt` there if it is only in `%LOCALAPPDATA%\SmartStore\Vision`):

```bat
schtasks /create /tn "Smart Store hour" /sc daily /st 20:40 /tr "\"%CD%\windows\daily-hour.bat\""
schtasks /create /tn "Smart Store hour login" /sc onlogon /delay 0005:00 /tr "\"%CD%\windows\daily-hour.bat\""
schtasks /run /tn "Smart Store hour"
```

The last line sends yesterday's evening at once; `logs\daily_hour.log` shows each piece. After the pilot:
`schtasks /delete /tn "Smart Store hour" /f` and the same for "Smart Store hour login".

Team Mac: the secret key in `services/vision/.env.local` (git-ignored; `SUPABASE_URL=...`, `SUPABASE_SECRET_KEY=...`),
then `.venv/bin/python fetch_hours.py` once a day. A piece is deleted in Supabase only after it is on disk at full size.
The free plan lets about 5 GB a month be downloaded: one hour a day for two weeks is 2-3 GB.

The team reads the pictures in the dashboard (Storage → shelf-snapshots) or with the secret key from the
training machine, never from the shop PC.

## 3. Shop PC

Write `supabase.txt` next to `shelf.py` (installed app: `%LOCALAPPDATA%\SmartStore\Vision\supabase.txt`):

```
https://<ref>.supabase.co
sb_publishable_...
shop-name-in-latin       (optional, folder name; default: the PC's name)
```

Check it: `python\python.exe cloud_upload.py` → `upload OK`. shelf.py reads the file at every check, so no restart
is needed. No internet: pairs wait in `upload_queue\` (newest 300 kept) and go with a later check.

## Size

A 800×448 DVR substream picture is ~60 KB: 144 checks a day ≈ 9 MB a day ≈ 270 MB a month per camera.
The free plan has 1 GB of storage: download and clear old days, or move to Pro, before ~3 months.

Clips: ~1.5 MB each; 30 a day ≈ 1.4 GB a month, more than the free plan holds. Download and delete, or Pro.

## Privacy

Pictures show customers and staff. Before turning this on: the owner's written consent and a sign at the door
(docs/pilot/consent.md); keep only what training needs and delete the rest.
