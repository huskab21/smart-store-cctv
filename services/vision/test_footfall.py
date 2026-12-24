import base64
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np
import supervision as sv

from dashboard import make_handler
from footfall import EventLog, GenderVotes, Passers, crossings, make_tracker, parse_line, read_crossings, read_now, summarize, totals
from footfall_page import footfall_page, parse_span
from footfall_report import report_text
from gender import load_gender, prepare


def person(track: int, feet_y: float) -> sv.Detections:
    """One tracked person whose feet (bottom centre of the box) are at x=50, y=feet_y."""
    return sv.Detections(xyxy=np.array([[40, feet_y - 80, 60, feet_y]], dtype=np.float32),
                         confidence=np.array([0.9], dtype=np.float32), class_id=np.array([0]),
                         tracker_id=np.array([track]))


def walk(line: sv.LineZone, track: int, ys: list[float], swap: bool = False) -> list[str]:
    found = []
    for y in ys:
        found += [d for _, d in crossings(line, person(track, y), swap)]
    return found


class LineTest(unittest.TestCase):
    def setUp(self):
        self.line = parse_line("0,0.5,1,0.5", 100, 200)  # across the picture at y=100

    def test_one_walk_down_counts_once_and_up_is_the_other_way(self):
        down = walk(self.line, 1, [60, 70, 80, 120, 130, 140])
        up = walk(self.line, 2, [140, 130, 120, 80, 70, 60])
        self.assertEqual(len(down), 1)
        self.assertEqual(len(up), 1)
        self.assertNotEqual(down, up)

    def test_swap_flips_the_direction(self):
        plain = walk(parse_line("0,0.5,1,0.5", 100, 200), 1, [60, 70, 120, 130, 140])
        swapped = walk(parse_line("0,0.5,1,0.5", 100, 200), 1, [60, 70, 120, 130, 140], swap=True)
        self.assertEqual({plain[0], swapped[0]}, {"in", "out"})

    def test_one_frame_over_the_line_is_not_a_crossing(self):
        self.assertEqual(walk(self.line, 3, [60, 70, 80, 110, 80, 70]), [])

    def test_staying_on_one_side_never_counts(self):
        self.assertEqual(walk(self.line, 4, [10, 20, 30, 40, 50, 60]), [])
        self.assertEqual(crossings(self.line, sv.Detections.empty()), [])

    def test_a_low_score_walker_is_tracked_and_counted(self):
        # Real top-down people score ~0.6; the tracker's own default (0.7) never tracked them, so they never counted.
        tracker, found = make_tracker(5, 0.4), []
        for y in [60, 70, 80, 90, 110, 120, 130, 140]:
            seen = sv.Detections(xyxy=np.array([[40, y - 80, 60, y]], dtype=np.float32),
                                 confidence=np.array([0.5], dtype=np.float32), class_id=np.array([0]))
            people = tracker.update(seen)
            found += [d for _, d in crossings(self.line, people[people.tracker_id >= 0])]
        self.assertEqual(len(found), 1)

    def test_bad_lines_are_refused(self):
        for text in ("0,0.5,1", "0,0.5,1,1.5", "0.2,0.2,0.2,0.2", "a,b,c,d"):
            with self.assertRaises(ValueError):
                parse_line(text, 100, 100)


class GenderVotesTest(unittest.TestCase):
    def test_answer_needs_two_reads_and_a_clear_mean(self):
        votes = GenderVotes()
        votes.add(1, 0.9)
        self.assertEqual(votes.answer(1), "unknown")  # one read
        votes.add(1, 0.8)
        self.assertEqual(votes.answer(1), "male")
        votes.add(2, 0.1)
        votes.add(2, 0.2)
        self.assertEqual(votes.answer(2), "female")
        votes.add(3, 0.6)
        votes.add(3, 0.5)
        self.assertEqual(votes.answer(3), "unknown")  # too close to 0.5
        self.assertEqual(votes.answer(99), "unknown")  # no face ever read

    def test_forget_drops_lost_tracks(self):
        votes = GenderVotes()
        votes.add(1, 0.9)
        votes.add(2, 0.1)
        votes.forget({2})
        self.assertEqual(set(votes.reads), {2})


class PassersTest(unittest.TestCase):
    def test_each_person_is_handed_back_once_after_leaving(self):
        passers = Passers()
        for second in range(5):
            passers.see([1, 2] if second < 4 else [1], float(second))  # 2 leaves after second 3
        passers.see([3], 4.0)  # 3 flickers once
        self.assertEqual(passers.gone(5.0), [])
        self.assertEqual(passers.gone(6.0), [2])  # unseen 3 s
        self.assertEqual(passers.gone(6.5), [])  # never twice
        self.assertEqual(passers.gone(7.0), [1])  # 3 seen in 1 frame only: dropped
        self.assertEqual(passers.last, {})


class LogAndSummaryTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        door = EventLog(self.folder, "door", "entrance")
        floor = EventLog(self.folder, "floor3", "floor")
        door.crossing(datetime(2026, 12, 23, 10, 5), "in", "male")
        door.crossing(datetime(2026, 12, 23, 10, 40), "in", "female")
        door.crossing(datetime(2026, 12, 23, 11, 15), "in", "unknown")
        door.crossing(datetime(2026, 12, 23, 11, 20), "out", "unknown")
        door.crossing(datetime(2026, 12, 31, 23, 59), "in", "bogus")  # stored as unknown
        door.crossing(datetime(2027, 1, 1, 0, 1), "in", "female")  # next month's file
        floor.crossing(datetime(2026, 12, 23, 10, 30), "in", "male")
        floor.crossing(datetime(2026, 12, 23, 10, 31), "out", "unknown")
        floor.crossing(datetime(2026, 12, 23, 10, 32), "passed", "male")
        floor.crossing(datetime(2026, 12, 23, 10, 33), "passed", "male")
        floor.crossing(datetime(2026, 12, 23, 11, 0), "passed", "female")
        door.crossing(datetime(2026, 12, 23, 11, 1), "passed", "unknown")
        with (self.folder / "footfall-2026-12.jsonl").open("a", encoding="utf-8") as out:
            out.write("not json\n")

    def test_rows_keep_no_picture_or_track(self):
        line = (self.folder / "footfall-2026-12.jsonl").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(set(json.loads(line)), {"at", "cam", "role", "dir", "gender"})

    def test_span_is_start_inclusive_end_exclusive_across_months(self):
        rows = read_crossings(self.folder, datetime(2026, 12, 23, 10), datetime(2026, 12, 23, 11))
        self.assertEqual(len(rows), 6)  # 4 crossings + 2 passed
        self.assertEqual(len(read_crossings(self.folder, datetime(2026, 12, 31), datetime(2027, 1, 2))), 2)

    def test_entries_are_apart_from_floor_crossings(self):
        rows = read_crossings(self.folder, datetime(2026, 12, 1), datetime(2027, 2, 1))
        self.assertEqual(totals(rows), {"entered": 5, "floor_crossings": 2, "male": 1, "female": 2, "unknown": 2,
                                       "passed": 4, "passed_male": 2, "passed_female": 1, "passed_unknown": 1})

    def test_summary_by_hour_day_and_month(self):
        rows = read_crossings(self.folder, datetime(2026, 12, 23), datetime(2026, 12, 24))
        hours = {(c["bucket"], c["cam"]): c for c in summarize(rows, "hour")}
        self.assertEqual(hours[("2026-12-23 10:00", "door")]["in"], 2)
        self.assertEqual(hours[("2026-12-23 11:00", "door")]["out"], 1)
        self.assertEqual(hours[("2026-12-23 10:00", "floor3")]["out"], 1)
        self.assertEqual((hours[("2026-12-23 10:00", "floor3")]["passed"], hours[("2026-12-23 10:00", "floor3")]["male"]),
                         (2, 2))  # gender columns count people passed, not crossings
        months = summarize(read_crossings(self.folder, datetime(2026, 12, 1), datetime(2027, 2, 1)), "month")
        self.assertEqual([(c["bucket"], c["cam"], c["in"]) for c in months],
                         [("2026-12", "door", 4), ("2026-12", "floor3", 1), ("2027-01", "door", 1)])
        with self.assertRaises(ValueError):
            summarize(rows, "week")

    def test_bad_camera_or_role_is_refused(self):
        with self.assertRaises(ValueError):
            EventLog(self.folder, "../x", "entrance")
        with self.assertRaises(ValueError):
            EventLog(self.folder, "door", "exit")

    def test_now_shows_each_camera_and_marks_stale_ones(self):
        EventLog(self.folder, "door", "entrance").now(datetime(2026, 12, 23, 12, 0, 0), ["male", "female", "unknown"])
        EventLog(self.folder, "floor3", "floor").now(datetime(2026, 12, 23, 11, 0, 0), ["male"] * 7)
        now = read_now(self.folder, now=datetime(2026, 12, 23, 12, 0, 10))
        self.assertEqual([(c["cam"], c["visible"], c["fresh"]) for c in now], [("door", 3, True), ("floor3", 7, False)])
        self.assertEqual((now[0]["male"], now[0]["female"], now[0]["unknown"]), (1, 1, 1))

    def test_page_and_report_show_the_three_numbers_apart(self):
        EventLog(self.folder, "door", "entrance").now(datetime(2026, 12, 23, 12, 0, 0), ["male", "female", "unknown"])
        start, end = datetime(2026, 12, 23), datetime(2026, 12, 24)
        page = footfall_page(self.folder, start, end, "hour", now=datetime(2026, 12, 23, 12, 0, 5))
        self.assertIn("<b>3</b>", page)  # visible now
        self.assertIn("<b>3</b> удаа орсон", page)  # entries on the 23rd
        self.assertIn("<b>2</b> (орох + гарах)", page)  # floor crossings
        self.assertIn("<b>4</b> хүн.\nэрэгтэй 2 (67%), эмэгтэй 1 (33%), тодорхойгүй 1", page)  # passed
        self.assertIn("<b>3</b> (эрэгтэй 1 (50%), эмэгтэй 1 (50%), тодорхойгүй 1)", page)  # visible now
        text = report_text(read_crossings(self.folder, start, end), "day", [])
        self.assertIn("Дэлгүүрт орсон (үүдний камер): 3", text)
        self.assertIn("Давхрын шугам давсан (орох + гарах): 2", text)
        self.assertIn("Камерын доогуур өнгөрсөн: 4  (эрэгтэй 2 (67%)", text)

    def test_page_escapes_camera_names(self):
        EventLog(self.folder, "a<b>", "entrance").now(datetime(2026, 12, 23, 12), ["male"])
        page = footfall_page(self.folder, datetime(2026, 12, 23), datetime(2026, 12, 24), "hour",
                             now=datetime(2026, 12, 23, 12))
        self.assertNotIn("a<b>", page)


class DashboardRouteTest(unittest.TestCase):
    def test_footfall_page_needs_the_password(self):
        folder = Path(tempfile.mkdtemp())
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(folder, "correct-horse-battery"))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/footfall?by=day"
        try:
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(url)
            self.assertEqual(caught.exception.code, 401)
            auth = base64.b64encode(b"owner:correct-horse-battery").decode()
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})) as reply:
                self.assertIn("Хүний урсгал", reply.read().decode())
        finally:
            server.shutdown()
            server.server_close()


class SpanTest(unittest.TestCase):
    def test_bad_query_falls_back_to_today_by_hour(self):
        today = datetime(2026, 12, 23, 15, 30)
        self.assertEqual(parse_span({}, today), (datetime(2026, 12, 23), datetime(2026, 12, 24), "hour"))
        self.assertEqual(parse_span({"from": ["x"], "to": ["2026-12-20"], "by": ["year"]}, today),
                         (datetime(2026, 12, 23), datetime(2026, 12, 24), "hour"))
        self.assertEqual(parse_span({"from": ["2026-12-01T09:00"], "to": ["2026-12-01T18:00"], "by": ["day"]}, today),
                         (datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 18), "day"))


class GenderModelTest(unittest.TestCase):
    def test_missing_model_means_gender_off(self):
        self.assertIsNone(load_gender(Path(tempfile.mkdtemp()) / "age-gender-recognition-retail-0013.xml"))

    def test_face_is_resized_to_the_model_input(self):
        tensor = prepare(np.full((120, 90, 3), 200, np.uint8))
        self.assertEqual(tensor.shape, (1, 3, 62, 62))
        self.assertEqual(float(tensor.max()), 200.0)  # 0..255, no scaling


if __name__ == "__main__":
    unittest.main()
