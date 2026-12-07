import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect, init_db
from app.extractors import OcrExtractor

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
TODAY = dt.date(2026, 12, 7)          # frozen so "future" is deterministic


@pytest.fixture
def conn(tmp_path):
    c = connect(str(tmp_path / "t.db"))
    init_db(c)
    yield c
    c.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INVOICE_DB", str(tmp_path / "api.db"))
    main.app.dependency_overrides[main.get_today] = lambda: TODAY
    main.app.dependency_overrides[main.get_extractor] = lambda: OcrExtractor()
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()
