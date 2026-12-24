import unittest
from unittest.mock import Mock
from dan_gmail import find_invoice_threads


class InvoiceEmailTests(unittest.TestCase):
    def test_exact_address_and_reference_and_metadata_only(self):
        def message(thread, sender, subject):
            return {"threadId": thread, "payload": {"headers": [
                {"name": "From", "value": sender}, {"name": "Subject", "value": subject}]}}
        service = Mock()
        api = service.users.return_value.messages.return_value
        api.list.return_value.execute.return_value = {"messages": [{"id": str(i)} for i in range(4)]}
        api.get.return_value.execute.side_effect = [
            message("ok", "Customer <buyer@example.com>", "Re: Invoice ABC-12"),
            message("wrong-ref", "buyer@example.com", "Invoice ABC-123"),
            message("wrong-customer", "other@example.com", "Invoice ABC-12"),
            message("ok", "buyer@example.com", "Invoice ABC-12")]
        result = find_invoice_threads("buyer@example.com", "ABC-12", service=service)
        self.assertEqual([item[0] for item in result], ["ok"])
        self.assertTrue(all(call.kwargs["format"] == "metadata" for call in api.get.call_args_list))

    def test_verified_contact_prefills_and_denial_blocks_lookup(self):
        import dan_ui
        from unittest.mock import patch
        dog = Mock(dashboard=None, finance_customer_contact={"email": "buyer@example.com", "invoice_id": "ABC-12"})
        with patch.object(dan_ui.QInputDialog, "getText",
                          side_effect=[("buyer@example.com", True), ("ABC-12", True)]) as fields, \
                patch.object(dan_ui.QMessageBox, "question", return_value=dan_ui.QMessageBox.No), \
                patch("dan_gmail.find_invoice_threads") as lookup:
            dan_ui.Dog._find_finance_email(dog)
        self.assertEqual([item.kwargs["text"] for item in fields.call_args_list],
                         ["buyer@example.com", "ABC-12"])
        lookup.assert_not_called()

    def test_body_lookup_only_reads_matching_participant_and_returns_headers(self):
        from unittest.mock import patch

        service = Mock()
        api = service.users.return_value.messages.return_value
        api.list.return_value.execute.return_value = {"messages": [{"id": "foreign"}, {"id": "ok"}]}
        api.get.return_value.execute.side_effect = [
            {"threadId": "foreign", "payload": {"headers": [{"name": "From", "value": "other@example.com"}]}},
            {"threadId": "ok", "payload": {"headers": [{"name": "From", "value": "buyer@example.com"},
                                                       {"name": "Subject", "value": "Payment update"}]}},
            {"payload": {"body": {}}},
        ]
        with patch("dan_gmail._body_from_payload", return_value="Details for invoice ABC-12. Private content."):
            result = find_invoice_threads("buyer@example.com", "ABC-12", service=service, include_body=True)
        self.assertEqual(result, [("ok", "Payment update", "")])
        self.assertEqual([(c.kwargs["id"], c.kwargs["format"]) for c in api.get.call_args_list],
                         [("foreign", "metadata"), ("ok", "metadata"), ("ok", "full")])

    def test_reconnect_reuses_client_without_a_file_picker(self):
        from unittest.mock import patch
        import dan_gmail

        saved = Mock(client_id="desktop-app", client_secret="registration-value")
        flow_factory = Mock()
        build = Mock()
        build.return_value.users.return_value.getProfile.return_value.execute.return_value = {
            "emailAddress": "test@example.com"}
        with patch.object(dan_gmail, "_libraries", return_value=(None, Mock(), flow_factory, build)), \
                patch.object(dan_gmail, "_read_saved_credentials", return_value=saved), \
                patch.object(dan_gmail, "desktop_client_path", return_value=None), \
                patch.object(dan_gmail, "_save_credentials") as save:
            self.assertTrue(dan_gmail.can_sign_in_directly())
            self.assertEqual(dan_gmail.configure_account(), "test@example.com")
        flow_factory.from_client_config.assert_called_once()
        self.assertTrue(flow_factory.from_client_config.call_args.kwargs["autogenerate_code_verifier"])
        save.assert_called_once()
