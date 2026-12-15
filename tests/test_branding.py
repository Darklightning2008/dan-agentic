import unittest

import dan_core
import dan_voice
import dan_workflows


class BrandingTests(unittest.TestCase):
    def test_application_uses_dan_brand_and_keeps_legacy_voice_commands(self):
        self.assertEqual(dan_core.NAME, "DAN")
        self.assertEqual(dan_core._clean_raw("Hey Jarvis, explain this error"), "explain this error")
        self.assertEqual(dan_core._clean_raw("Hey DAN, explain this error"), "explain this error")
        self.assertIsNotNone(dan_voice.WAKE_RE.match("DAN, what time is it"))
        self.assertIsNotNone(dan_voice.WAKE_RE.match("Jarvis, what time is it"))

    def test_workflow_draft_prompt_uses_dan_brand(self):
        self.assertIn("DAN workflow graph", dan_workflows.WORKFLOW_PROMPT)
        self.assertNotIn("Jarvis workflow graph", dan_workflows.WORKFLOW_PROMPT)


if __name__ == "__main__":
    unittest.main()
