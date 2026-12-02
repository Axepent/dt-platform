"""Перевіряє HMAC, номери та час телеметрії манекена."""

import csv
import hmac
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "emulator"))
from secure import connect, load_key, tag

WINDOW = 64
T_MAX_MS = 5_000
SOURCE = "pzks/+/telemetry"
TOPIC = re.compile(r"pzks/([A-Za-z0-9_-]+)/telemetry")
INVALID = "формат або невідомий пристрій"


class Checker:
    """Окреме вікно прийнятих номерів для кожного пристрою."""

    def __init__(self, key):
        self.key = key
        self.n_max = 0
        self.seen = set()

    def check(self, topic, msg, now_ms):
        if not isinstance(msg, dict):
            return INVALID

        seq, ts, mac = msg.get("seq"), msg.get("ts"), msg.get("mac")
        if type(seq) is not int or seq < 1 or type(ts) is not int:
            return INVALID
        if not isinstance(mac, str) or not mac.isascii():
            return "тег"
        if not hmac.compare_digest(mac, tag(self.key, topic, msg)):
            return "тег"
        if seq <= self.n_max - WINDOW:
            return "застарілий номер"
        if seq in self.seen:
            return "дублікат"
        if abs(now_ms - ts) > T_MAX_MS:
            return "час"

        self.n_max = max(self.n_max, seq)
        self.seen.add(seq)
        self.seen = {n for n in self.seen if n > self.n_max - WINDOW}
        return None


def main():
    checkers = {}
    counts = {"прийнято": 0, "відхилено": 0}
    path = ROOT / "results" / "rejected.csv"
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("a", newline="", encoding="utf-8") as log_file:
        log = csv.writer(log_file)

        def on_message(client, userdata, incoming):
            now_ms = time.time_ns() // 1_000_000
            match = TOPIC.fullmatch(incoming.topic)
            seq = None
            reason = INVALID

            if match:
                name = match[1]
                try:
                    msg = json.loads(incoming.payload)
                    if isinstance(msg, dict) and type(msg.get("seq")) is int:
                        seq = msg["seq"]
                    if name not in checkers:
                        checkers[name] = Checker(load_key(name))
                    reason = checkers[name].check(incoming.topic, msg, now_ms)
                except (OSError, ValueError):
                    reason = INVALID

            if reason is None:
                info = client.publish(f"pzks/{name}/verified", incoming.payload, qos=1)
                if info.rc == 0:
                    counts["прийнято"] += 1
                    return
                reason = f"помилка публікації (MQTT rc={info.rc})"

            counts["відхилено"] += 1
            log.writerow((now_ms, incoming.topic, seq, reason))
            log_file.flush()
            print(f"ВІДХИЛЕНО {incoming.topic} seq={seq}: {reason}", flush=True)

        client = connect("verifier", SOURCE, on_message)
        print("Перевіряльник запущено. Ctrl+C — зупинка.", flush=True)
        try:
            while True:
                time.sleep(10)
                print(counts, flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            client.disconnect()
            client.loop_stop()
            print(counts, flush=True)


if __name__ == "__main__":
    main()
