import pytest
from os_healer.simulation.scenario import ScenarioRunner


def test_microservice_deadlock_scenario():
    runner = ScenarioRunner()
    res = runner.run_scenario("microservice_deadlock")

    assert len(res["anomalies_detected"]) >= 1
    assert res["anomalies_detected"][0]["anomaly_type"] == "DEADLOCK"
    
    # Verify post healing
    assert res["post_healing"]["resolved"] is True
    assert res["post_healing"]["remaining_cycles"] == 0

    # Verify that the Inventory Batch Worker (PID 8003) was chosen, preserving API gateway (8001)
    plan = res["remediation_plans"][0]
    assert plan["selected_target"]["pid"] == 8003
    assert plan["baseline_comparison"]["prs_remediation"]["selected_pid"] == 8003


def test_dining_philosophers_deadlock():
    runner = ScenarioRunner()
    res = runner.run_scenario("dining_philosophers")

    assert len(res["anomalies_detected"]) >= 1
    assert res["post_healing"]["resolved"] is True
    assert res["post_healing"]["remaining_cycles"] == 0


def test_priority_inversion_scenario():
    runner = ScenarioRunner()
    res = runner.run_scenario("priority_inversion")

    assert any(a["anomaly_type"] == "PRIORITY_INVERSION" for a in res["anomalies_detected"])
    inversion_plan = next(p for p in res["remediation_plans"] if p["anomaly_type"] == "PRIORITY_INVERSION")
    assert inversion_plan["resolved"] is True


def test_rogue_cpu_scenario():
    runner = ScenarioRunner()
    res = runner.run_scenario("rogue_cpu_spinner")

    assert any(a["anomaly_type"] == "ROGUE_PROCESS" for a in res["anomalies_detected"])
    plan = next(p for p in res["remediation_plans"] if p["anomaly_type"] == "ROGUE_PROCESS")
    assert plan["resolved"] is True
