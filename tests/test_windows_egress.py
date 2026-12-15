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


def ipv6_control(*rows):
    return classify([event(10, source="::1", dest="::1"), *rows], 42)


def ipv6_denial(**kwargs):
    return event(11, source="::", dest="2001:db8::1", event_id=5157, **kwargs)


def test_ipv6_native_loopback_and_matching_denial():
    result = evaluate(control(), control6=ipv6_control(ipv6_denial()), socket_code=10013)
    assert result["ipv6_control"] is True
    assert result["ipv6_status"] == "VERIFIED"


@pytest.mark.parametrize("code", [10051, 10065])
def test_unreachable_is_not_firewall_evidence(code):
    result = evaluate(control(), control6=ipv6_control(), socket_code=code)
    assert result["ipv6_control"] is False
    assert result["ipv6_status"] == "UNREACHABLE_NOT_VERIFIED"


@pytest.mark.parametrize("rows,code", [
    ([], 10013),
    ([ipv6_denial()], 10051),
    ([ipv6_denial()], 0),
    ([ipv6_denial()], True),
    ([ipv6_denial(port="10")], 10013),
    ([ipv6_denial(direction="%%14592")], 10013),
    ([ipv6_denial(protocol="17")], 10013),
    ([event(11, source="::", dest="2001:db8::1")], 10051),
    ([event(11, dest="192.0.2.1", event_id=5157)], 10051),
])
def test_ipv6_inconsistent_or_contaminated_control(rows, code):
    with pytest.raises(ValueError):
        evaluate(control(), control6=ipv6_control(*rows), socket_code=code)


def test_ipv4_mapped_loopback_does_not_prove_native_ipv6():
    observed = classify([event(10, source="::ffff:127.0.0.1", dest="::ffff:127.0.0.1")], 42)
    with pytest.raises(ValueError):
        evaluate(control(), control6=observed, socket_code=10051)


def test_ipv6_incomplete_evidence():
    with pytest.raises(ValueError):
        evaluate(control(), control6=ipv6_control())


@pytest.mark.parametrize("raw", [b"", b"0", b"10013\n", b"100131", b"10060"])
def test_invalid_socket_result(tmp_path, raw):
    from tools.windows_egress import read_socket_code
    path = tmp_path / "result"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        read_socket_code(path)


@pytest.mark.parametrize("code", [10013, 10051, 10065])
def test_valid_socket_result(tmp_path, code):
    from tools.windows_egress import read_socket_code
    path = tmp_path / "result"
    path.write_bytes(str(code).encode("ascii"))
    assert read_socket_code(path) == code
