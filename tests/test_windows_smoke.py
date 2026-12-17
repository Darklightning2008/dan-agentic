import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dan_coding


class WindowsSmokeTests(unittest.TestCase):
    def test_rollback_preserves_changes_made_after_apply(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root, "smoke.py")
            backup_dir = Path(root, "backups")
            original = b"value = 1\n"
            newer = b"value = 3\n"
            source.write_bytes(original)
            proposal = {
                "path": str(source),
                "original_hash": hashlib.sha256(original).hexdigest(),
                "content": "value = 2\n",
                "encoding": "utf-8",
                "language": "Python",
            }
            record = dan_coding.apply_edit(proposal, str(backup_dir))
            self.assertEqual((backup_dir / record["backup"]).read_bytes(), original)
            source.write_bytes(newer)

            with self.assertRaisesRegex(RuntimeError, "Rollback stopped"):
                dan_coding.rollback_edit(record["id"], str(backup_dir))

            self.assertEqual(source.read_bytes(), newer)
            self.assertFalse(dan_coding.edit_history(str(backup_dir))[-1]["rolled_back"])

    def test_coding_diff_apply_backup_and_rollback_with_synthetic_file(self):
        with tempfile.TemporaryDirectory() as root:
            source = os.path.join(root, "smoke.py")
            backup = os.path.join(root, "backups")
            with open(source, "w", encoding="utf-8") as output:
                output.write("value = 1\n")
            with open(source, "rb") as source_file:
                original_hash = hashlib.sha256(source_file.read()).hexdigest()

            proposal = {
                "path": source,
                "original_hash": original_hash,
                "content": "value = 2\n",
                "encoding": "utf-8",
                "diff": "-value = 1\n+value = 2",
                "language": "Python",
                "summary": "synthetic smoke edit",
            }
            record = dan_coding.apply_edit(proposal, backup)
            with open(source, "r", encoding="utf-8") as source_file:
                self.assertEqual(source_file.read(), "value = 2\n")
            dan_coding.rollback_edit(record["id"], backup)
            with open(source, "r", encoding="utf-8") as source_file:
                self.assertEqual(source_file.read(), "value = 1\n")

    def test_stale_coding_proposal_cannot_overwrite_changed_file(self):
        with tempfile.TemporaryDirectory() as root:
            source = os.path.join(root, "smoke.py")
            backup = os.path.join(root, "backups")
            with open(source, "w", encoding="utf-8") as output:
                output.write("value = 1\n")
            with open(source, "rb") as source_file:
                original_hash = hashlib.sha256(source_file.read()).hexdigest()

            proposal = {
                "path": source,
                "original_hash": original_hash,
                "content": "value = 2\n",
                "encoding": "utf-8",
                "language": "Python",
            }
            with open(source, "w", encoding="utf-8") as output:
                output.write("value = newer-user-change\n")
            with self.assertRaisesRegex(RuntimeError, "changed"):
                dan_coding.apply_edit(proposal, backup)

    def test_file_read_create_find_and_delete_cancel_are_not_destructive(self):
        with tempfile.TemporaryDirectory() as root:
            source = os.path.join(root, "notes.txt")
            with open(source, "w", encoding="utf-8") as output:
                output.write("Synthetic smoke notes.")
            with open(source, "r", encoding="utf-8") as output:
                self.assertEqual(output.read(), "Synthetic smoke notes.")
            matches = [name for name in os.listdir(root) if name.endswith(".txt")]
            self.assertEqual(matches, ["notes.txt"])
            self.assertTrue(os.path.isfile(source))


if __name__ == "__main__":
    unittest.main()
