"""Порівняння HTTP polling та SSE на локальному стенді манекена."""
import argparse
import csv
from http.client import HTTPConnection
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
THING = "org.pzks:mannequin-01"
API = "/api/2/things"
RUNS = 8
SEED = 2026
POLL_S = 0.2
WARMUP = 5
MEASURE = 30
GRACE = 1
RATE = 5
FIELDS = ("run", "variant", "n", "sent", "shown_pct", "median_ms", "p95_ms", "poll_phase_ms")


def now_ms():
    return time.time_ns() / 1_000_000


def wait_until(deadline):
    time.sleep(max(0, deadline - time.monotonic()))


def checked_get(connection, path, headers=None):
    connection.request("GET", path, headers=headers or {})
    response = connection.getresponse()
    if response.status != 200:
        response.close()
        raise RuntimeError(f"GET {path}: HTTP {response.status}")
    return response


def record(samples, fields, received_ms):
    seq, ts = fields.get("seq"), fields.get("ts")
    if type(seq) is int and type(ts) is int and seq > 0 and ts > 0:
        samples.setdefault((seq, ts), received_ms)


def polling(stop, phase):
    samples = {}
    conn = HTTPConnection("127.0.0.1", 8090, timeout=5)
    path = f"{API}/{THING}/features/sync"
    try:
        tick = time.monotonic() + phase
        while tick < stop:
            wait_until(tick)
            with checked_get(conn, path) as response:
                raw = response.read()
                received_ms = now_ms()
            record(samples, json.loads(raw)["properties"], received_ms)
            tick += POLL_S
            while tick <= time.monotonic():
                tick += POLL_S
    finally:
        conn.close()
    return samples


def push(stop):
    samples = {}
    conn = HTTPConnection("127.0.0.1", 8090, timeout=5)
    path = API + "?" + urlencode({"ids": THING, "fields": "thingId,features/sync"})
    try:
        with checked_get(conn, path, {"Accept": "text/event-stream"}) as response:
            if not response.getheader("Content-Type", "").startswith("text/event-stream"):
                raise RuntimeError("Очікувався потік text/event-stream з Ditto.")
            data = []
            skipped = 0
            while time.monotonic() < stop:
                line = response.readline()
                received_ms = now_ms()
                if not line:
                    raise RuntimeError("Ditto закрив потік SSE до завершення вимірювання.")
                if line.startswith(b"data:"):
                    data.append(line[5:].strip())
                elif not line.strip() and data:
                    payload = b"\n".join(data).strip()
                    data.clear()
                    if not payload:
                        continue
                    try:
                        event = json.loads(payload)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        skipped += 1
                        continue
                    if not isinstance(event, dict) or event.get("thingId") != THING:
                        continue
                    fields = event
                    for key in ("features", "sync", "properties"):
                        fields = fields.get(key) if isinstance(fields, dict) else None
                    if isinstance(fields, dict):
                        record(samples, fields, received_ms)
            if skipped:
                print(f"SSE: пропущено блоків без коректного JSON: {skipped}", flush=True)
    finally:
        conn.close()
    return samples


def pack_metrics(sent, samples, start_ms, end_ms):
    expected = {(seq, ts) for seq, ts in sent if start_ms <= ts < end_ms}
    # Короткий хвіст однаковий для обох варіантів. Знаменник — відліки джерела, а не розмах seq.
    ages = sorted(samples[key] - key[1] for key in expected & samples.keys()
                  if samples[key] <= end_ms + GRACE * 1000)
    if not ages:
        raise RuntimeError("Немає спільних відліків між журналом PUBACK і спостерігачем.")
    if ages[0] < 0:
        raise RuntimeError("Виявлено від’ємну затримку. Перевірте системний годинник.")
    return len(ages), len(expected), 100 * len(ages) / len(expected), statistics.median(ages), ages[math.ceil(.95 * len(ages)) - 1]


def load_first_ack(process, path):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and process.poll() is None:
        if path.exists():
            with path.open(encoding="utf-8", newline="") as stream:
                if next(csv.DictReader(stream), None):
                    return
        time.sleep(0.1)
    raise RuntimeError("Locust не підтвердив першу публікацію за 15 с.")


def run_one(variant, phase, warmup, duration, logs, number):
    sent = logs / f"sent-{number:02}.csv"
    logfile = logs / f"locust-{number:02}-{variant}.log"
    step_time = warmup + duration + 8
    env = dict(os.environ, STEPS="1", STEP_TIME=str(step_time), DT_SENT_PATH=str(sent))
    command = [sys.executable, "-m", "locust", "-f", "load/locustfile.py",
               "--headless", "--only-summary", "--exit-code-on-error", "1"]
    with logfile.open("wb") as log:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            load_first_ack(process, sent)
            start_ms = now_ms() + warmup * 1000
            stop = time.monotonic() + warmup + duration + GRACE
            samples = polling(stop, phase) if variant == "A" else push(stop)
            if process.wait(timeout=step_time + 10):
                raise RuntimeError("Locust завершив прогін із помилкою.")
        except (OSError, TimeoutError, ValueError, RuntimeError, subprocess.TimeoutExpired, KeyError) as exc:
            raise RuntimeError(f"Прогін {number} ({variant}): {exc}\nЖурнал: {logfile}") from exc
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    with sent.open(encoding="utf-8", newline="") as stream:
        source = [(int(row["seq"]), int(row["ts"])) for row in csv.DictReader(stream)]
    metrics = pack_metrics(source, samples, start_ms, start_ms + duration * 1000)
    if not 0.9 * RATE * duration <= metrics[1] <= 1.1 * RATE * duration:
        raise RuntimeError(f"Прогін {number}: фактична частота поза допуском ±10 %. Журнал: {logfile}")
    return (number, variant, *metrics, "" if variant == "B" else round(phase * 1000, 3))


def environment(path, order, historian):
    commands = [
        ("Python", [sys.executable, "--version"], ROOT),
        ("Залежності", [sys.executable, "-m", "pip", "freeze"], ROOT),
        ("Образи Docker", ["docker", "compose", "images"], ROOT / "platform"),
        ("Ревізія Git", ["git", "rev-parse", "--short", "HEAD"], ROOT),
        ("Стан Git", ["git", "status", "--short", "--untracked-files=no"], ROOT),
    ]
    cpu = os.getenv("PROCESSOR_IDENTIFIER", platform.processor())
    if os.name == "nt":
        try:
            cpu = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
                text=True, timeout=10,
            ).strip() or cpu
        except (OSError, subprocess.SubprocessError):
            pass
    lines = [f"ОС: {platform.platform()}", f"Процесор: {cpu}", f"Історик: {historian}",
             f"Seed: {SEED}", "Порядок: " + " ".join(order)]
    for label, command, cwd in commands:
        try:
            result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                    errors="replace", timeout=15)
            lines += ["", label, result.stdout.strip() or result.stderr.strip()]
        except (OSError, subprocess.TimeoutExpired) as exc:
            lines += ["", label, str(exc)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="один короткий прогін для кожного варіанта")
    parser.add_argument("--historian", choices=("on", "off"), default="off",
                        help="записує стан історика в метадані")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    logs = Path(tempfile.mkdtemp(prefix="step7-smoke-" if args.smoke else "step7-", dir=RESULTS))
    rng = random.Random(SEED)
    order = ["A", "B"] if args.smoke else ["A"] * RUNS + ["B"] * RUNS
    if not args.smoke:
        rng.shuffle(order)
    print(f"Порядок: {' '.join(order)}. Журнали: {logs}", flush=True)
    environment(logs / "environment.txt", order, args.historian)
    output = logs / "experiment.csv"
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        for number, variant in enumerate(order, 1):
            phase = rng.uniform(0, POLL_S) if variant == "A" else 0
            row = run_one(variant, phase, 2 if args.smoke else WARMUP,
                          5 if args.smoke else MEASURE, logs, number)
            writer.writerow(row)
            stream.flush()
            print(f"Прогін {number:02}/{len(order)} {variant}: {row[2]}/{row[3]}, "
                  f"медіана {row[5]:.2f} мс, p95 {row[6]:.2f} мс", flush=True)
    stem = "experiment-smoke" if args.smoke else "experiment"
    (RESULTS / f"{stem}.csv").write_bytes(output.read_bytes())
    if not args.smoke:
        (RESULTS / "experiment-environment.txt").write_bytes((logs / "environment.txt").read_bytes())


if __name__ == "__main__":
    main()
