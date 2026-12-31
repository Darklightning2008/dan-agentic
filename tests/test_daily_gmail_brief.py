import unittest
from unittest.mock import Mock

from dan_email_intelligence import rank_daily_brief
from dan_ui import Dog


class DailyBriefTests(unittest.TestCase):
    def test_ranks_actionable_unique_threads_with_source(self):
        def row(identifier, body="Please reply urgently by tomorrow.", **fields):
            return {"id": identifier, "thread_id": identifier, "subject": "Customer enquiry",
                    "body": body, **fields}

        data = [
            row("newsletter", bulk_mail=True),
            row("promotion", labels=["CATEGORY_PROMOTIONS"]),
            row("self", is_from_account=True),
            row("answered", thread_answered=True),
            row("fyi", "Just sharing our update."),
            row("top"),
            {**row("duplicate"), "thread_id": "top"},
            row("next"),
            row("third"),
            row("fourth"),
        ]
        brief = rank_daily_brief(data)
        self.assertEqual([item["id"] for item in brief], ["top", "next", "third"])
        self.assertIn("deadline", brief[0]["brief_reason"].lower())
        self.assertTrue(brief[0]["summary"])

    def test_daily_brief_voice_entry(self):
        dog = Mock(chat=None, chat_log=[])
        Dog.submit(dog, "Dan, what needs me today?")
        dog.open_daily_gmail_brief.assert_called_once()

    def test_automated_service_failure_is_not_an_unanswered_customer(self):
        notice = {"id": "alert", "subject": "Instance failure detected on sample bot",
                  "from": "Render <no-reply@example.test>",
                  "body": "Our service stopped. Please review.", "unanswered": True}
        brief = rank_daily_brief([notice])
        self.assertEqual(brief[0]["category"], "Automated Notices")
        self.assertFalse(brief[0]["unanswered"])
        self.assertIn("no email reply needed", brief[0]["brief_reason"])

    def test_draft_reply_uses_selected_message_without_a_prompt(self):
        from unittest.mock import patch
        from dan_ui import EmailIntelligenceWindow

        window = Mock(busy=False, selected={"subject": "Need help", "from": "Person <person@example.test>"})
        with patch("dan_ui.QInputDialog.getText", side_effect=AssertionError("unexpected prompt")):
            EmailIntelligenceWindow._draft_reply(window)
            self.assertEqual(window._draft_ready.call_args.args[:3], ("ok", "person@example.test", "Re: Need help"))
            window.selected["subject"] = "Could you send pricing?"
            EmailIntelligenceWindow._draft_reply(window)
            window._draft_quote.assert_called_once()
            window._draft_ready.reset_mock()
            window.selected["from"] = "no-reply@example.test"
            EmailIntelligenceWindow._draft_reply(window)
            window._draft_ready.assert_not_called()

    def test_full_email_fetch_preserves_original_plain_mime_text(self):
        import base64
        from unittest.mock import patch
        import dan_gmail

        original = b"  First line\r\n\r\nSecond line  \r\n"
        raw = (b"From: Fixture <owner@example.test>\r\nSubject: Quote fixture\r\n"
               b"Content-Type: text/plain; charset=utf-8\r\n\r\n" + original)
        service = Mock()
        get = service.users().messages().get
        get.return_value.execute.return_value = {
            "id": "exact-42", "raw": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")}
        with patch.object(dan_gmail, "_service", return_value=service):
            result = dan_gmail.read_full_email("exact-42")
            get.assert_called_once_with(userId="me", id="exact-42", format="raw")
            self.assertEqual(result["body"].encode("utf-8"), original)
            self.assertFalse(result["html"])
            get.return_value.execute.return_value["id"] = "other"
            with self.assertRaisesRegex(RuntimeError, "selected message"):
                dan_gmail.read_full_email("exact-42")

    def test_every_brief_row_opens_its_exact_message(self):
        from unittest.mock import patch
        import dan_ui

        app = dan_ui.QApplication.instance() or dan_ui.QApplication([])
        with patch.object(dan_ui.dan_gmail, "is_configured", return_value=True):
            window = dan_ui.EmailIntelligenceWindow(Mock(), brief=True, load_on_open=False)
            window.messages = [{"id": str(i), "subject": f"Quote {i}", "brief_reason": "Needs review", "summary": "Fixture summary"}
                               for i in range(3)]
            with patch.object(window, "_read_full_email") as read:
                window._render_rows()
                for index in range(3):
                    row = window.email_list.itemWidget(window.email_list.item(index))
                    button = row.findChild(dan_ui.QPushButton)
                    self.assertEqual(button.text(), "Read full email")
                    button.click()
                self.assertEqual([call.args for call in read.call_args_list], [("0",), ("1",), ("2",)])
        app.processEvents()
