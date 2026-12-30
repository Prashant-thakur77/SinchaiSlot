import os
import tempfile

import pytest

_TMP = tempfile.mkdtemp(prefix="sinchai-test-")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP}/test.db")
os.environ.setdefault("LLM_PROVIDER", "rules")
os.environ["LIVE_SKY"] = "false"  # no test talks to the outside world
os.environ["SPEECH_PROVIDER"], os.environ["SARVAM_API_KEY"] = "text", ""  # nor spends the credits of the key in .env
os.environ["BENCH"], os.environ["BENCH_USB"] = "false", ""  # nor does one reach a real pump
os.environ["KEEP_DAY"] = "false"  # every test app begins the day at 06:00; tests/test_resume.py switches it on


@pytest.fixture(scope="session")
def seeded():
    from datetime import date

    from sinchai_api import db, seed, state

    db.reset_engine()
    seed.seed(ledger_from=date(2023, 11, 1), verbose=False)
    state.reset_state()
    return True
