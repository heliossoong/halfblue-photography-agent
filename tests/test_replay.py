"""Exercise the offline replay only. No account, network or browser required."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "demo" / "native"
sys.path.insert(0, str(APP / "src"))

from photo_agent import chat_store as store, recording_history as history
from photo_agent.attachments import make_attachment
from photo_agent.gear_catalog import lookup_local
from photo_agent.models import ValidationError
from photo_agent.origin_places import search_local_origins
from photo_agent.planning_chat import restore_plan


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.rows = deepcopy(store._public_examples())

    def test_two_cases_with_fixed_plans(self):
        expected = {
            history.CAMPUS_ID: (7, "17:25", "17:55", "粉色云带", "下拉曝光"),
            history.PARK_ID: (8, "16:00", "17:30", "右下角", "侧逆光"),
        }
        self.assertEqual(self.rows.keys(), expected.keys())
        for key, (turns, start, end, *clues) in expected.items():
            thread = self.rows[key]["thread"]
            messages = thread["messages"]
            self.assertEqual([m["role"] for m in messages], ["user", "assistant"] * turns)
            self.assertEqual(sum(m.get("kind") == "plan" for m in messages), 1)
            self.assertEqual(len(thread["versions"]), 1)
            restored = restore_plan(thread["versions"][0]["snapshot"])
            self.assertEqual(restored["plan_settings"], ("Mock 演示", False))
            ctx = restored["context"]
            self.assertEqual(ctx.recommended_start.strftime("%H:%M"), start)
            self.assertEqual(ctx.recommended_end.strftime("%H:%M"), end)
            for clue in clues:
                self.assertIn(clue, "".join(m["text"] for m in messages))

    def test_reject_unlisted_place_and_live_mode(self):
        snapshot = self.rows[history.CAMPUS_ID]["thread"]["versions"][0]["snapshot"]
        for field in ("place", "mode"):
            bad = deepcopy(snapshot)
            if field == "place":
                bad["plan"]["recommended_candidate_id"] = "unknown"
            else:
                bad["plan_settings"][1] = True
            with self.assertRaises(ValidationError):
                restore_plan(bad)

    def test_every_image_is_used_and_decodes(self):
        assets = set()
        for photos in history.load_recordings()[1].values():
            for photo in photos:
                self.assertTrue(photo.alt)
                self.assertTrue(photo.caption)
                assets.update(filter(None, (photo.path, photo.thumbnail, *photo.preview_panels)))
        self.assertEqual(assets, set((history.PUBLIC_DIR / "images").iterdir()))
        for path in assets:
            if path.suffix == ".svg":
                self.assertTrue(ElementTree.parse(path).getroot().tag.endswith("}svg"))
            else:
                with Image.open(path) as image:
                    self.assertFalse(image.getexif())
                    self.assertNotIn("xmp", image.info)
                    image.load()

    def test_park_replay_uses_illustrations_in_the_correct_turns(self):
        thread = self.rows[history.PARK_ID]["thread"]
        expected = {
            0: ["under-tree.svg"],
            1: ["portrait.svg", "landscape.svg", "candid.svg"],
            7: ["park-light-map.svg"],
            8: ["shadow.svg"],
            10: ["shade.svg"],
            12: ["flowers.svg"],
            14: ["rim.svg"],
        }
        actual = {}
        for index, message in enumerate(thread["messages"]):
            photos = history.recorded_photos(history.PARK_ID, message)
            if photos:
                actual[index] = [photo.path.name for photo in photos]
            for photo in photos:
                with self.subTest(turn=index + 1, asset=photo.path.name):
                    label = "光位示意" if index == 7 else "构图示意"
                    self.assertTrue(photo.caption.startswith(label))
                    if index != 7:
                        self.assertTrue(photo.alt.startswith(label))
        self.assertEqual(actual, expected)

    def test_only_local_images(self):
        for path in ("../a.jpg", "/tmp/a.jpg", "images/../a.jpg", "https://example.org/a.jpg", "images/a.html"):
            with self.assertRaises(ValueError):
                history.media_path(path)

    def test_saved_state_cannot_replace_a_plan_or_a_message(self):
        row = self.rows[history.CAMPUS_ID]
        thread = row["thread"]
        thread["versions"] = []
        thread["messages"][1].update(rating="up", text="18:20", photos=[])
        restored = store._resolve_row(row)["thread"]
        self.assertEqual(len(restored["versions"]), 1)
        self.assertNotEqual(restored["messages"][1]["text"], "18:20")
        self.assertEqual(restored["messages"][1]["rating"], "up")
        self.assertTrue(restored["messages"][1]["photos"])

    def test_unreadable_storage_falls_back_to_both_cases(self):
        state = {}
        store._accept(state, {"readable": False})
        self.assertTrue(state["_chat_store_ready"])
        self.assertEqual(state["_chat_store_rows"].keys(), self.rows.keys())
        self.assertIsNone(state["_chat_store_route"])

    def test_missing_or_corrupt_records_recover(self):
        state = {}
        store._accept(state, {"readable": True, "route": "missing", "rows": [None, {"thread": {}}]})
        self.assertIsNone(state["_chat_store_route"])
        self.assertTrue(state["_chat_store_error"])
        self.assertEqual(state["_chat_store_rows"].keys(), self.rows.keys())

    def test_image_preview_rejects_mismatched_input(self):
        for data in (b"", b"invalid"):
            with self.assertRaises(ValidationError):
                make_attachment("test.jpg", data, "image/jpeg", "trial")
        data = history.media_path("images/A02.jpg").read_bytes()
        self.assertEqual(make_attachment("test.jpg", data, "image/jpeg", "trial")["kind"], "image")

    def test_local_catalogs(self):
        self.assertTrue(search_local_origins("地铁"))
        self.assertTrue(lookup_local("拍摄设备", "Nikon Z5II"))

    def test_invalid_port_stops_before_starting(self):
        result = subprocess.run([sys.executable, "-B", "demo/launch.py", "0"], cwd=ROOT,
                                capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("1024", result.stderr)


if __name__ == "__main__":
    unittest.main()
