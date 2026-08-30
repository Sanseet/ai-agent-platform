from app.tools.metrics_tool import get_system_metrics


def test_metrics_shape_and_ranges():
    metrics = get_system_metrics()

    assert 0 <= metrics["cpu_percent"] <= 100
    assert 0 <= metrics["memory"]["percent"] <= 100
    assert 0 <= metrics["disk"]["percent"] <= 100
    assert metrics["memory"]["used_mb"] <= metrics["memory"]["total_mb"]
    assert metrics["disk"]["used_gb"] <= metrics["disk"]["total_gb"]
