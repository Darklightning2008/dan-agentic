"""Plain-language summaries backed by persisted workflow evidence."""


def explain_run(run, audit):
    lines = [f"{run.get('workflow', 'Workflow')}: {run.get('status', 'unknown')}.",
             f"Trigger: {run.get('trigger') or 'unrecorded'}. "
             f"Execution source: {run.get('run_source') or 'unrecorded'}."]
    run_id = run.get("id")
    reviews = [event for event in audit if run_id and event.get("run_id") == run_id
               and event.get("event") == "review"]
    if reviews:
        review = reviews[0]
        lines.append(f"Review: {review.get('action', 'run')} was {review.get('status', 'unrecorded')}.")
    else:
        lines.append("No approval record is linked to this run.")
    lines.extend(f"{step.get('label') or step.get('node_id', 'Step')}: {step.get('status', 'unknown')}."
                 for step in run.get("nodes", []))
    if run.get("error"):
        lines.append(f"Recorded error: {run['error']}")
    if run_id:
        lines.append(f"Run ID: {run_id}")
    return "\n".join(lines)
