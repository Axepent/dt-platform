import pytest


@pytest.fixture
def telemetry():
    """Штатний знімок усіх 11 сигналів манекена."""
    return {
        "sh": 12.5,
        "el": 30.0,
        "hip": -5.0,
        "kn": 20.0,
        "hd": 3.0,
        "tor": -2.0,
        "i": 0.9,
        "t": 38.0,
        "v": 12.0,
        "lim": False,
        "est": False,
    }