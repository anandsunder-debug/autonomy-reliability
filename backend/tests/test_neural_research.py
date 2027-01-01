"""Unit tests for the optional neural telemetry adapter."""
from aros.neural_research import FEATURE_NAMES, episode_to_sample


def test_episode_adapter_preserves_mask_and_explicit_edge_direction():
    result = {
        "topology": {
            "nodes": [{"id": "a"}, {"id": "b"}],
            "edges": [[0, 1]],
        },
        "frames": [
            {"neural_telemetry": [[0.5, 100.0, 0.01, 9.0, 256.0], None]},
            {"neural_telemetry": [[0.6, 120.0, 0.02, 18.0, 300.0],
                                  [0.4, 80.0, 0.0, 2.0, 256.0]]},
        ],
    }
    sample = episode_to_sample(result)
    assert len(FEATURE_NAMES) == 6
    assert sample["adjacency"] == [[0.0, 1.0], [0.0, 0.0]]
    assert sample["mask"][0][0] == [True] * 6
    assert sample["mask"][0][1] == [False] * 6
    assert sample["telemetry"][0][0][0] == 0.5
    assert abs(sample["telemetry"][1][0][5] - 0.1) < 1e-6
