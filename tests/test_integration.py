import itertools
import json
import os
import time

import pytest
import requests
from influxdb_client import InfluxDBClient

from secure import connect, first_seq, load_key, sign


pytestmark = pytest.mark.integration

DEVICE = "mannequin-01"
TOPIC = f"pzks/{DEVICE}/telemetry"
THING = f"http://localhost:8080/api/2/things/org.pzks:{DEVICE}"
N = 300
RATE = 10
TARGET_MS = 250
K_MAX = N * 5 // 100

HISTORY_QUERY = """
from(bucket: "twin")
  |> range(start: -5m)
  |> filter(fn: (r) => r._measurement == "twin_state")
  |> filter(fn: (r) => r._field == "seq" or r._field == "sync_ms")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
"""


def wait_for(read, ready, timeout=10, interval=0.2):
    deadline = time.monotonic() + timeout
    while True:
        value = read()
        if ready(value):
            return value
        if time.monotonic() >= deadline:
            pytest.fail("Не отримано очікуваний стан до завершення тайм-ауту.")
        time.sleep(interval)


@pytest.fixture(scope="module")
def stand():
    password = os.getenv("DT_TEST_DITTO_PASSWORD")
    token = os.getenv("DT_TEST_INFLUX_TOKEN")
    if not password or not token:
        pytest.fail("Задайте DT_TEST_DITTO_PASSWORD і DT_TEST_INFLUX_TOKEN.")

    user = os.getenv("DT_TEST_DITTO_USER", "ditto")
    with requests.Session() as api, InfluxDBClient(
        url="http://localhost:8086", token=token, org="pzks", timeout=5000
    ) as influx:
        api.auth = (user, password)
        yield api, influx.query_api()


@pytest.fixture(scope="module")
def device():
    key = load_key(DEVICE)
    client = connect(DEVICE)
    try:
        wait_for(client.is_connected, bool, timeout=5)
        yield client, key, itertools.count(first_seq() + 1)
    finally:
        client.disconnect()
        client.loop_stop()


def read_twin(api):
    response = api.get(THING, timeout=5)
    response.raise_for_status()
    return int(response.headers["entity-revision"]), response.json()["features"]


def read_history(query_api, wanted):
    delays = {}
    for table in query_api.query(HISTORY_QUERY):
        for record in table.records:
            seq = record.values.get("seq")
            delay = record.values.get("sync_ms")
            if seq is not None and delay is not None and int(seq) in wanted:
                delays[int(seq)] = float(delay)
    return delays


def publish(device, telemetry):
    client, key, numbers = device
    seq = next(numbers)
    ts = time.time_ns() // 1_000_000
    packet = sign(key, TOPIC, {**telemetry, "seq": seq, "ts": ts})
    receipt = client.publish(TOPIC, json.dumps(packet, separators=(",", ":")), qos=1)
    assert receipt.rc == 0, f"MQTT publish rc={receipt.rc}"
    return seq, ts, receipt


def test_genuine_message_reaches_twin_and_history(stand, device, telemetry):
    api, query_api = stand
    before, _ = read_twin(api)
    seq, ts, receipt = publish(device, telemetry)
    receipt.wait_for_publish(timeout=5)
    assert receipt.is_published(), f"Немає PUBACK для seq={seq}"

    revision, features = wait_for(
        lambda: read_twin(api),
        lambda state: state[1].get("sync", {}).get("properties", {}).get("seq") == seq,
    )
    assert revision == before + 1
    assert features["sync"]["properties"]["ts"] == ts
    assert features["pose"]["properties"]["shoulderAngle"] == telemetry["sh"]

    wait_for(lambda: read_history(query_api, {seq}), lambda delays: seq in delays)


def test_sync_latency_nfr01(stand, device, telemetry):
    _, query_api = stand
    sent = {}
    started = time.monotonic()

    for index in range(N):
        deadline = started + index / RATE
        time.sleep(max(0.0, deadline - time.monotonic()))
        seq, _, receipt = publish(device, telemetry)
        sent[seq] = receipt

    for seq, receipt in sent.items():
        receipt.wait_for_publish(timeout=5)
        assert receipt.is_published(), f"Немає PUBACK для seq={seq}"

    wanted = set(sent)
    deadline = time.monotonic() + 15
    delays = read_history(query_api, wanted)
    while wanted - delays.keys() and time.monotonic() < deadline:
        time.sleep(0.5)
        delays = read_history(query_api, wanted)

    lost = wanted - delays.keys()
    over = sum(delay > TARGET_MS for delay in delays.values())
    print(
        f"n={N}, частота={RATE} повід./с, втрачено={len(lost)}, "
        f"понад {TARGET_MS} мс: {over}, допустимо: {K_MAX}"
    )
    assert not lost, f"У сховищі відсутні seq: {sorted(lost)[:10]}"
    assert over <= K_MAX