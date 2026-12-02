"""Спільні функції mTLS, HMAC-SHA-256 та нумерації повідомлень."""

import base64
import hashlib
import hmac
import json
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
CERTS = ROOT / "platform" / "certs"
BROKER, PORT = "localhost", 8883


def connect(name, subscribe=None, on_message=None):
    """Підключає MQTT-клієнта з сертифікатом заданої ролі."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.tls_set(
        ca_certs=str(CERTS / "ca.crt"),
        certfile=str(CERTS / f"{name}.crt"),
        keyfile=str(CERTS / f"{name}.key"),
    )

    if subscribe:
        def on_connect(client, userdata, flags, reason_code, properties):
            if not reason_code.is_failure:
                client.subscribe(subscribe, qos=1)

        client.on_connect = on_connect
        client.on_message = on_message

    client.connect(BROKER, PORT)
    client.loop_start()
    return client


def load_key(name):
    """Зчитує 32-байтовий ключ HMAC із шістнадцяткового запису."""
    path = ROOT / "security" / "keys" / f"{name}.key"
    key = bytes.fromhex(path.read_text(encoding="ascii").strip())
    if len(key) != 32:
        raise ValueError(f"Ключ HMAC для {name} повинен містити 32 байти")
    return key


def tag(key, topic, msg):
    """Обчислює HMAC для топіка та всіх полів повідомлення, крім mac."""
    body = {field: value for field, value in msg.items() if field != "mac"}
    serialized = json.dumps(body, sort_keys=True, separators=(",", ":"))
    data = f"{topic}\n{serialized}".encode("utf-8")
    digest = hmac.new(key, data, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def sign(key, topic, msg):
    """Повертає копію повідомлення з тегом HMAC у Base64."""
    return {**msg, "mac": tag(key, topic, msg)}


def first_seq():
    """Резервує блок номерів для послідовних запусків емулятора."""
    path = ROOT / "emulator" / "seq.txt"
    start = int(path.read_text(encoding="ascii")) if path.exists() else 0
    temporary = path.with_suffix(".tmp")
    temporary.write_text(str(start + 1_000_000), encoding="ascii")
    temporary.replace(path)
    return start
