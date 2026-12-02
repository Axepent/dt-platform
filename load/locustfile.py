"""Ступінчасте MQTT-навантаження на двійник манекена."""

import csv
import itertools
import json
import os
import sys
import time
from pathlib import Path

from locust import LoadTestShape, User, constant_throughput, events, task
from locust.exception import StopUser
from gevent import sleep
import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "emulator"))
from secure import connect, first_seq, load_key, sign

DEVICE = "mannequin-01"
TOPIC = f"pzks/{DEVICE}/telemetry"
RATE = 5
STEPS = tuple(int(value) for value in os.getenv("STEPS", "1,2,5,10,20,40,80").split(","))
if any(step < 1 for step in STEPS):
    raise ValueError("STEPS має містити додатні числа")
STEP_TIME = int(os.getenv("STEP_TIME", "60"))
if STEP_TIME <= 0:
    raise ValueError("STEP_TIME має бути додатним цілим числом")

SENT_PATH = Path(os.getenv("DT_SENT_PATH") or ROOT / "results" / "sent.csv")
TELEMETRY = {
    "sh": 25.0, "el": 40.0, "hip": 15.0, "kn": 30.0, "hd": 5.0, "tor": 10.0,
    "i": 0.8, "t": 28.0, "v": 11.9, "lim": False, "est": False,
}


@events.test_start.add_listener
def open_log(environment, **kwargs):
    environment.device_key = load_key(DEVICE)
    environment.sequence = itertools.count(first_seq() + 1)
    SENT_PATH.parent.mkdir(parents=True, exist_ok=True)
    environment.sent_file = SENT_PATH.open("w", encoding="utf-8", newline="")
    environment.sent_log = csv.writer(environment.sent_file)
    environment.sent_log.writerow(("seq", "ts", "rate"))


@events.test_stop.add_listener
def close_log(environment, **kwargs):
    if hasattr(environment, "sent_file"):
        environment.sent_file.close()


class Gateway(User):
    wait_time = constant_throughput(RATE)

    def on_start(self):
        self.client = None
        start = time.perf_counter()
        try:
            self.client = connect(DEVICE)
            deadline = time.monotonic() + 5
            while not self.client.is_connected():
                if time.monotonic() >= deadline:
                    raise TimeoutError("Немає CONNACK")
                sleep(0.05)
        except (OSError, RuntimeError) as error:
            self.environment.events.request.fire(
                request_type="MQTT", name="connect",
                response_time=(time.perf_counter() - start) * 1000,
                response_length=0, exception=error,
            )
            raise StopUser() from error

    def on_stop(self):
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()

    @task
    def publish(self):
        seq = next(self.environment.sequence)
        ts = time.time_ns() // 1_000_000
        rate = self.environment.shape_class.target_rate
        sample = {**TELEMETRY, "sh": 25.0 + 0.1 * (seq % 100)}
        message = sign(self.environment.device_key, TOPIC, {"seq": seq, "ts": ts, **sample})
        payload = json.dumps(message, separators=(",", ":")).encode("utf-8")
        start = time.perf_counter()
        error = None
        try:
            info = self.client.publish(TOPIC, payload, qos=1)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"Помилка MQTT publish: {info.rc}")
            info.wait_for_publish(timeout=5)
            if not info.is_published():
                raise TimeoutError("Немає PUBACK")
            self.environment.sent_log.writerow((seq, ts, rate))
            self.environment.sent_file.flush()
        except (OSError, RuntimeError, ValueError) as exc:
            error = exc
        self.environment.events.request.fire(
            request_type="MQTT", name="publish",
            response_time=(time.perf_counter() - start) * 1000,
            response_length=0, exception=error,
        )


class Steps(LoadTestShape):
    target_rate = STEPS[0] * RATE

    def tick(self):
        step = int(self.get_run_time() // STEP_TIME)
        if step >= len(STEPS):
            return None
        self.target_rate = STEPS[step] * RATE
        return STEPS[step], 100
