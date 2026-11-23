import pandas as pd
import pytest

from olist_project.evaluate import fourfold_metrics, verify_fourfold


def test_fourfold_with_nondefault_index_and_conjunction():
    frame = pd.DataFrame({"x": ["A", "A", "A", "B"], "y": ["X", "X", "Y", "X"],
                          "target": ["ano", "ne", "ano", "ne"]}, index=[8, 2, 7, 5])
    result = fourfold_metrics(frame, {"x": "A", "y": "X"}, "target", "ano")
    assert result["fourfold"] == [1, 1, 1, 1]
    assert result["confidence"] == 0.5 and result["lift"] == 1


def test_undefined_metrics_are_null_not_infinity_or_zero():
    frame = pd.DataFrame({"x": ["A"], "target": ["ne"]})
    result = fourfold_metrics(frame, {"x": "B"}, "target", "ano")
    assert result["fourfold"] == [0, 0, 0, 1]
    assert result["reference"] == 0
    assert result["confidence"] is result["lift"] is result["aad"] is None
    empty = fourfold_metrics(frame.iloc[:0], {"x": "A"}, "target", "ano")
    assert empty["support"] is empty["reference"] is None


def test_missing_target_cannot_be_counted_as_negative():
    frame = pd.DataFrame({"x": ["A"], "target": [None]})
    with pytest.raises(ValueError, match="známé"):
        fourfold_metrics(frame, {"x": "A"}, "target", "ano")


@pytest.mark.parametrize("fault", ["fourfold", "base", "rel_base", "conf", "aad", "nonfinite", "threshold"])
def test_mismatched_library_result_or_threshold_is_rejected(fault):
    frame = pd.DataFrame({"x": ["A", "A", "B", "B"], "target": ["ano", "ano", "ne", "ne"]})
    metrics = fourfold_metrics(frame, {"x": "A"}, "target", "ano")
    cells = [2, 0, 0, 2]
    library = {"base": 2, "rel_base": 0.5, "conf": 1.0, "aad": 1.0}
    thresholds = {"Base": 1, "conf": 0.25, "aad": 0.5}
    if fault == "fourfold":
        cells = [2, 0, 1, 1]
    elif fault == "threshold":
        thresholds["Base"] = 3
    elif fault == "nonfinite":
        library["conf"] = float("nan")
    else:
        library[fault] += 0.01
    with pytest.raises(ValueError):
        verify_fourfold(metrics, cells, library, thresholds, 1e-12)
