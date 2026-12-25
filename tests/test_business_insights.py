import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from dan_builder import create_project
from operations.dan_business_insights import customer_review, detect_anomalies
from operations.dan_project_checks import check_project


class BusinessInsightsTests(unittest.TestCase):
    def test_customer_review_prioritizes_escalation_and_overdue(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "customers.csv")
            path.write_text("customer_id,event_date,status,follow_up_due\n"
                            "A,2025-01-01,open,2025-01-03\n"
                            "B,2025-01-02,escalated,2025-01-08\n"
                            "A,2025-01-02,resolved,2025-01-03\n")
            first, second = customer_review(path, date(2025, 1, 5))
            self.assertEqual((first["customer"], first["escalated"], first["evidence"]), ("B", 1, [3]))
            self.assertEqual((second["customer"], second["overdue"], second["open"]), ("A", 1, 1))

    def test_anomaly_reports_latest_and_baseline_source_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "metrics.csv")
            data = "date,metric,value\n"
            data += "".join(f"2025-01-{i:02},returns,{20 if i == 5 else 10}\n" for i in range(1, 6))
            path.write_text(data + "2025-01-01,orders,20\n")
            alerts, insufficient = detect_anomalies(path)
            self.assertEqual((alerts[0]["row"], alerts[0]["baseline_rows"]), (6, [2, 3, 4, 5]))
            self.assertEqual(insufficient, ["orders"])

    def test_project_builder_repairs_syntax_before_saving(self):
        def response(source):
            return json.dumps({"name": "fixture", "files": [{"path": "main.py", "content": source}]})

        with tempfile.TemporaryDirectory() as directory, \
                patch("dan_ai.llm_cfg", return_value={"ollama_enabled": True}), \
                patch("dan_ai.ai_complete", side_effect=[response("def broken("), response("print('ok')")]) as model:
            project = create_project("Build a program", "", "python", directory)
            self.assertIn("failed Python compilation", model.call_args.args[1][0]["content"])
            self.assertEqual(Path(project["folder"], "main.py").read_text(), "print('ok')")
            self.assertEqual(project["checks"], ["main.py: Python compilation passed"])
        with self.assertRaisesRegex(ValueError, "missing local asset"):
            check_project([("index.html", '<script src="missing.js"></script>')])
