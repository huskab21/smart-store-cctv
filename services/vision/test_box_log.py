"""box_log: the boxes detect.py drew come back for the moment the monitor rewinds to.

    python test_box_log.py
"""

import tempfile
import unittest
from pathlib import Path

from box_log import BoxReader, BoxWriter


class BoxLog(unittest.TestCase):
    def test_write_read_and_forget(self):
        with tempfile.TemporaryDirectory() as d:
            writer, reader = BoxWriter(Path(d)), BoxReader(Path(d))
            writer.add(1000.0, [[0.1, 0.2, 0.3, 0.4]], [0], ["#1 Хэвийн · оноо 0"])
            writer.add(1000.2, [[0.5, 0.2, 0.7, 0.4]], [1], ["#1 Сэжигтэй · оноо 13"])
            self.assertEqual(reader.at(999.0), [])  # before anything was drawn
            self.assertEqual(reader.at(1000.1), [[0.1, 0.2, 0.3, 0.4, 0, "#1 Хэвийн · оноо 0"]])
            self.assertEqual(reader.at(1000.9)[0][4:], [1, "#1 Сэжигтэй · оноо 13"])  # the last one drawn stays a second
            self.assertEqual(reader.at(1002.0), [])  # nobody there any more
            writer.add(1001.9, [[0, 0, 1, 1]], [0], ["#2"])  # the reader sees lines added after it first read
            self.assertEqual(reader.at(1002.0)[0][5], "#2")
            writer.add(1000.0 + 3600, [[0, 0, 1, 1]], [0], ["#3"])  # an hour on: the old file is dropped
            self.assertEqual([p.name for p in Path(d).glob("*.jsonl")], ["4200.jsonl"])


if __name__ == "__main__":
    unittest.main()
