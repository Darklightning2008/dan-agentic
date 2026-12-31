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

    def test_forecast_uses_only_prior_observations_for_backtest(self):
        from operations.dan_business_insights import forecast_metrics

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "metrics.csv")
            path.write_text("date,metric,value\n" +
                            "".join(f"2025-01-{day:02},orders,{day * 10}\n" for day in range(1, 6)))
            forecasts, skipped = forecast_metrics(path)
            self.assertEqual(skipped, [])
            self.assertEqual(forecasts[0]["estimate"], 40)
            self.assertEqual(forecasts[0]["mae"], 20)
            self.assertEqual(forecasts[0]["date"], date(2025, 1, 6))
            self.assertEqual(forecasts[0]["rows"], [4, 5, 6])
            path.write_text(path.read_text().replace("2025-01-05", "2025-01-07"))
            self.assertEqual(forecast_metrics(path), ([], ["orders"]))

    def test_focus_plan_keeps_overdue_work_visible_when_it_does_not_fit(self):
        from operations.dan_business_insights import plan_focus_session

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "tasks.csv")
            path.write_text("task_id,task,due_date,minutes,status\n"
                            "large,Write report,2025-01-01,90,open\n"
                            "small,Read report,2025-01-03,20,open\n"
                            "finished,Collect data,2025-01-01,10,done\n")
            selected, deferred, unused = plan_focus_session(path, 30, date(2025, 1, 2))
            self.assertEqual([row["id"] for row in selected], ["small"])
            self.assertEqual([row["id"] for row in deferred], ["large"])
            self.assertTrue(deferred[0]["overdue"])
            self.assertEqual(unused, 10)

    def test_followup_alert_flags_open_due_dates_and_excludes_resolved(self):
        from operations.dan_business_insights import followup_alert

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "customers.csv")
            path.write_text("customer_id,event_date,status,follow_up_due\n"
                            "private-a,2025-01-01,open,2025-01-03\n"
                            "private-b,2025-01-02,open,2025-01-05\n"
                            "private-c,2025-01-02,resolved,2025-01-03\n"
                            "private-d,2025-01-02,escalated,2025-01-08\n")
            result = followup_alert(path, date(2025, 1, 5))
            self.assertIn("1 overdue, 1 due today, and 1 escalated", result)
            self.assertNotIn("private-", result)
            path.write_text("customer_id,event_date,status,follow_up_due\n"
                            "customer,2025-01-02,resolved,2025-01-03\n")
            self.assertEqual(followup_alert(path, date(2025, 1, 5)), "")

    def test_operations_brief_links_customer_and_metric_evidence(self):
        from operations.dan_business_insights import operations_brief

        with tempfile.TemporaryDirectory() as directory:
            customers = Path(directory, "customers.csv")
            metrics = Path(directory, "metrics.csv")
            customers.write_text("customer_id,event_date,status,follow_up_due\n"
                                 "A,2025-01-01,open,2025-01-03\n"
                                 "B,2025-01-01,resolved,2025-01-03\n")
            metrics.write_text("date,metric,value\n" +
                               "".join(f"2025-01-{day:02},returns,{10 if day < 5 else 20}\n"
                                       for day in range(1, 6)))
            priorities, insufficient = operations_brief(customers, metrics, date(2025, 1, 5))
            self.assertEqual(insufficient, [])
            self.assertEqual(len(priorities), 2)
            self.assertEqual(priorities[0]["evidence"], [("customers", 2)])
            self.assertEqual(priorities[1]["evidence"][0], ("metrics", 6))
            self.assertIn("confirm the cause", priorities[1]["basis"])
