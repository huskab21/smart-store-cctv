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

### One evening hour a day (`daily_hour.py`, two-week pilot from 2026-12-17)

Every evening the shop PC cuts the busiest hour of 18:00-20:00 on camera 1 (most "enter" lines in
`logs/detect-ch1.log`; 18:30-19:30 when there are none) from the DVR's recording, in twelve 5-minute pieces, and
sends them to a second bucket. The hour is asked in the DVR's own time (read from the DVR,
`/cgi-bin/global.cgi?action=getCurrentTime`, same login as RTSP), so a DVR clock that is off does not matter; if the
DVR does not answer, the PC's time is used (then set the DVR to NTP: Setting → System → General → Date&Time). The team downloads them to `data/samples/shop/` and deletes them in Supabase, so the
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

## Theft-watch clips (video)

`detect.py` on a live camera also records a short clip around what it saw (`services/vision/clips.py`):
`theft-clips/<shop>/ch<N>/<YYYY-MM-DD>/<HHMMSS>-<kind>.mp4` + `.json` (what was seen, at which second of the clip).

| kind | When | At most a day, per camera |
|---|---|---|
| `theft` | score 10 or more | 10 |
| `suspicious` | a hiding movement under 10 points | 5 |
| `normal` | an item was taken, nothing followed; 2 h apart | 2 |

The kind is the program's guess. Before training a person watches the clip and writes the real label and seconds in
`labels.csv`: a missed theft can sit in a `normal` clip.

1. SQL Editor → New query → Run (once; safe to run again):

```sql
-- Private bucket: MP4 and JSON only, 20 MB a file.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('theft-clips', 'theft-clips', false, 20971520, array['video/mp4', 'application/json'])
on conflict (id) do nothing;

-- Shop PCs may only ADD files: no list, read, overwrite or delete.
drop policy if exists "shop PCs add theft clips" on storage.objects;
create policy "shop PCs add theft clips"
on storage.objects for insert to anon
with check (bucket_id = 'theft-clips');
```

2. Shop PC: put `supabase.txt` (same lines as above) next to the `detect.py` that runs the theft watch. Without it
   nothing is recorded. It is read when `detect.py` starts, so restart the theft watch.
3. Clips wait in `clips/ch<N>/` while there is no internet (500 MB a camera, the oldest go first). Upload problems are
   in `logs/detect-ch<N>.log`, lines starting with `clips:`.

A clip is ~2 MB. Nine cameras at the daily limits send ~300 MB a day, so the free 1 GB can fill in 3-4 days: download
and delete often, or move to Pro. The limits are `DAY_MAX` in `clips.py`.

## Size

A 800×448 DVR substream picture is ~60 KB: 144 checks a day ≈ 9 MB a day ≈ 270 MB a month per camera.
The free plan has 1 GB of storage: download and clear old days, or move to Pro, before ~3 months.

## Privacy

Pictures show customers and staff. Before turning this on: the owner's written consent and a sign at the door
(docs/pilot/consent.md); keep only what training needs and delete the rest.
