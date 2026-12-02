import json
from pathlib import Path
import subprocess

import pytest

from secure import sign
from verifier import Checker, T_MAX_MS, WINDOW


ROOT = Path(__file__).resolve().parents[1]
KEY = b"k" * 32
TOPIC = "pzks/mannequin-01/telemetry"
VERIFIED = "pzks/mannequin-01/verified"
NOW = 1_800_000_000_000


def signed(telemetry, seq=100, ts=NOW):
    return sign(KEY, TOPIC, {**telemetry, "seq": seq, "ts": ts})


def test_genuine_message_accepted(telemetry):
    assert Checker(KEY).check(TOPIC, signed(telemetry), NOW) is None


@pytest.mark.parametrize(
    "change", [{"sh": 45.0}, {"seq": 101}, {"ts": NOW + 1}, {"mac": ""}]
)
def test_changed_field_rejected(telemetry, change):
    packet = {**signed(telemetry), **change}
    assert Checker(KEY).check(TOPIC, packet, NOW) == "тег"


def test_tag_is_bound_to_topic(telemetry):
    packet = signed(telemetry)
    other_topic = "pzks/mannequin-02/telemetry"
    assert Checker(KEY).check(other_topic, packet, NOW) == "тег"


def test_window_and_duplicates(telemetry):
    checker = Checker(KEY)

    assert checker.check(TOPIC, signed(telemetry, seq=100), NOW) is None
    assert checker.check(TOPIC, signed(telemetry, seq=100), NOW) == "дублікат"
    assert checker.check(TOPIC, signed(telemetry, seq=100 - WINDOW + 1), NOW) is None
    assert (
        checker.check(TOPIC, signed(telemetry, seq=100 - WINDOW), NOW)
        == "застарілий номер"
    )


@pytest.mark.parametrize("offset", [-T_MAX_MS - 1, T_MAX_MS + 1])
def test_time_outside_window_rejected(telemetry, offset):
    packet = signed(telemetry, ts=NOW + offset)
    assert Checker(KEY).check(TOPIC, packet, NOW) == "час"


@pytest.mark.parametrize("offset", [-T_MAX_MS, T_MAX_MS])
def test_time_boundary_accepted(telemetry, offset):
    packet = signed(telemetry, ts=NOW + offset)
    assert Checker(KEY).check(TOPIC, packet, NOW) is None


def map_payload(topic, payload):
    mapper = (ROOT / "platform" / "mapping.js").read_text(encoding="utf-8-sig")
    script = mapper + """
const fs = require("node:fs");
var Ditto = {
    buildDittoProtocolMsg: (...args) => ({
        namespace: args[0],
        thing: args[1],
        path: args[6],
        features: args[8]
    })
};
const input = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(mapToDittoProtocolMsg(
    {"mqtt.topic": input.topic}, JSON.stringify(input.payload)
)));
"""
    result = subprocess.run(
        ["node", "-e", script],
        input=json.dumps({"topic": topic, "payload": payload}),
        capture_output=True,
        encoding="utf-8",
        timeout=10,
    )
    return result


def test_mapping_to_twin_model(telemetry):
    result = map_payload(VERIFIED, {**telemetry, "seq": 7, "ts": NOW})
    assert result.returncode == 0, result.stderr
    mapped = json.loads(result.stdout)

    assert (mapped["namespace"], mapped["thing"], mapped["path"]) == (
        "org.pzks", "mannequin-01", "/features"
    )

    features = mapped["features"]
    expected = {
        "pose": (
            ("shoulderAngle", "sh"), ("elbowAngle", "el"),
            ("hipAngle", "hip"), ("kneeAngle", "kn"),
            ("headAngle", "hd"), ("torsoAngle", "tor"),
        ),
        "drive": (("current", "i"), ("temperature", "t")),
        "power": (("voltage", "v"),),
        "safety": (("limitSwitchActive", "lim"), ("emergencyStopActive", "est")),
    }
    for feature, fields in expected.items():
        for prop, field in fields:
            assert features[feature]["properties"][prop] == telemetry[field]
    assert features["sync"]["properties"] == {"seq": 7, "ts": NOW}


def test_mapper_ignores_unverified_topic(telemetry):
    result = map_payload(TOPIC, {**telemetry, "seq": 7, "ts": NOW})
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) is None


def test_mapper_rejects_missing_knee_angle(telemetry):
    payload = {**telemetry, "seq": 7, "ts": NOW}
    del payload["kn"]

    result = map_payload(VERIFIED, payload)
    assert result.returncode != 0
    assert "Відсутнє поле телеметрії: kn" in result.stderr