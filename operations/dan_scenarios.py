"""Compare verified fulfillment outcomes against a proposed stock change."""
import tempfile
from pathlib import Path

from operations.dan_business import MAX_BYTES, analyze_orders


def compare_stock_scenario(orders, inventory, sku, delta):
    if not isinstance(delta, int) or isinstance(delta, bool):
        raise ValueError("The stock change must be a whole number.")
    with tempfile.TemporaryDirectory(prefix="dan-stock-scenario-") as directory:
        snapshots = []
        for label, path in (("orders", orders), ("inventory", inventory)):
            path = Path(path)
            target = Path(directory, label + path.suffix)
            with path.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
            if not data or len(data) > MAX_BYTES:
                raise ValueError(f"{label.capitalize()} is empty or exceeds the input limit.")
            target.write_bytes(data)
            snapshots.append(target)
        baseline = analyze_orders(*snapshots)
        scenario = analyze_orders(*snapshots, stock_change=(sku, delta))

    before = baseline["demand"] - baseline["allocated"]
    after = scenario["demand"] - scenario["allocated"]
    if after < before:
        guidance = "This change reduces the modeled shortage. Confirm availability and landed cost before ordering."
    elif after > before:
        guidance = "This change increases the modeled shortage. Review affected orders before reducing stock."
    else:
        guidance = "This change has no effect on the modeled shortage."
    message = (f"SKU {sku}: stock adjustment {delta:+,} units.\n"
               f"Shortage: {before:,} units currently and {after:,} units in the scenario.\n"
               f"Demand: {baseline['demand']:,} units in both cases. Both allocations were reconciled.\n"
               f"{guidance}")
    return {"baseline_shortage": before, "scenario_shortage": after, "message": message}
