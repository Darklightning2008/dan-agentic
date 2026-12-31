import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock

from operations.dan_media_intake import read_document_text, transcribe_voice_note


class MediaIntakeTests(unittest.TestCase):
    def test_real_text_pdf_and_stubbed_photo_ocr(self):
        import pymupdf

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pdf = root / "receipt.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((30, 50), "Receipt total AED 75.50")
                document.save(pdf)
                photo = root / "receipt.png"
                page.get_pixmap().save(photo)
            self.assertEqual(read_document_text(pdf), [
                {"page": 1, "ocr": False, "text": "Receipt total AED 75.50", "truncated": False}])
            with pymupdf.open(photo) as image:
                self.assertEqual(image[0].get_text(), "")
            with pymupdf.open(photo) as image:
                self.assertGreater(image[0].rect.width, 0)
            source = Mock()
            page = Mock()
            page.rect.width = 600
            page.rect.height = 800
            page.get_text.side_effect = ["", "Receipt total AED 75.50"]
            source.return_value.__enter__ = Mock(return_value=[page])
            source.return_value.__exit__ = Mock(return_value=False)
            result = read_document_text(photo, open_document=source)
            self.assertTrue(result[0]["ocr"])
            self.assertIn("75.50", result[0]["text"])
            page.get_textpage_ocr.assert_called_once()

    def test_voice_note_is_validated_and_given_to_local_transcriber(self):
        with tempfile.TemporaryDirectory() as folder:
            wav = Path(folder, "note.wav")
            with wave.open(str(wav), "wb") as recording:
                recording.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                recording.writeframes(bytes(32000))
            model = Mock(return_value="Call the customer tomorrow.")
            self.assertEqual(transcribe_voice_note(wav, model), "Call the customer tomorrow.")
            model.assert_called_once_with(str(wav))
            wav.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "readable PCM WAV"):
                transcribe_voice_note(wav, model)
            model.assert_called_once()

    def test_receipt_candidates_capture_source_and_keep_ambiguous_totals(self):
        from decimal import Decimal
        from operations.dan_media_intake import receipt_fields

        rows = receipt_fields([
            {"page": 1, "ocr": False, "text": "Subtotal AED 70.00\nVAT: AED 5.50\nTotal: AED 75.50"},
            {"page": 2, "ocr": True, "text": "Grand total 80.00 AED\nSubtotal AED 79.00 USD"},
        ])
        self.assertEqual(len(rows["subtotal"]), 1)
        self.assertEqual(rows["tax"][0]["amount"], Decimal("5.50"))
        self.assertEqual([(row["amount"], row["page"], row["line"], row["ocr"])
                          for row in rows["total"]],
                         [(Decimal("75.50"), 1, 3, False), (Decimal("80.00"), 2, 1, True)])
