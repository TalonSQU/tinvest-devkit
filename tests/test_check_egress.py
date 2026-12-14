from tools.check_egress import classify_trace


def test_trace_recognizes_loopback_mapped_ipv6_and_external():
    trace = """
1 connect(3, {sa_family=AF_INET, sin_port=htons(9), sin_addr=inet_addr("127.0.0.1")}, 16) = 0
2 connect(4, {sa_family=AF_INET6, sin6_port=htons(9), inet_pton(AF_INET6, "::ffff:127.0.0.1", &sin6_addr)}, 28) = 0
3 sendto(4, ""..., 2, 0, {sa_family=AF_INET, sin_addr=inet_addr("192.0.2.1")}, 16) = -1 ENETUNREACH
4 connect(5, {sa_family=AF_UNIX, sun_path="socket"}, 10) = 0
"""
    assert classify_trace(trace) == {"loopback_destinations": 2, "non_loopback_destinations": 1,
                                    "undecoded_inet_lines": 0}


def test_trace_cannot_pass_on_unknown_inet_destination():
    assert classify_trace("connect(2, {sa_family=AF_INET, ...}, 16)")["undecoded_inet_lines"] == 1
