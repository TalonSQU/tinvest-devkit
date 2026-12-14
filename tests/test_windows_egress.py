import pytest

from tools.windows_egress import classify, evaluate


def event(record, *, dest="127.0.0.1", source="127.0.0.1", event_id=5156, pid="42",
          direction="%%14593", port="9", protocol="6", app=r"\device\harddiskvolume1\python.exe"):
    return {"RecordID": record, "ProcessID": pid, "EventID": event_id,
            "Application": app, "Direction": direction, "SourceAddress": source,
            "DestAddress": dest, "DestPort": port, "Protocol": protocol}


def control():
    return classify([event(1), event(2, dest="192.0.2.1", event_id=5157)], 42)


def test_positive_controls_and_sdk():
    sdk = classify([event(3, source="::ffff:127.0.0.1", dest="::ffff:127.0.0.1", pid="0x2a")], 42)
    result = evaluate(control(), sdk)
    assert result["status"] == "PASS"
    assert result["ipv6_control"] is False
    assert result["child_process_coverage"] is False
    assert "application" not in result["sdk"]


@pytest.mark.parametrize("rows", [
    [], [event(1, pid="43")], [event(1), event(1)], [event(1, event_id=5158)],
    [event(1, direction="unknown")], [event(1, dest="not-an-ip")],
    [event(1, app=r"\other.exe")],
])
def test_bad_event_scope_rejected(rows):
    with pytest.raises(ValueError):
        classify(rows, 42)


@pytest.mark.parametrize("rows", [
    [event(1)], [event(1, dest="192.0.2.1", event_id=5157)],
    [event(1), event(2, dest="192.0.2.1", event_id=5157, port="10")],
    [event(1), event(2, dest="192.0.2.1", event_id=5157), event(3, dest="203.0.113.1")],
])
def test_missing_or_contaminated_control_rejected(rows):
    with pytest.raises(ValueError):
        evaluate(classify(rows, 42))


@pytest.mark.parametrize("row", [
    event(1, dest="192.0.2.1"),
    event(1, dest="2001:db8::1", event_id=5157),
    event(1, source="10.0.0.1", direction="%%14592"),
    event(1, event_id=5157),
    event(1, app=r"\device\harddiskvolume2\python.exe"),
])
def test_sdk_external_or_ambiguous_rejected(row):
    with pytest.raises(ValueError):
        evaluate(control(), classify([event(2), row], 42))
