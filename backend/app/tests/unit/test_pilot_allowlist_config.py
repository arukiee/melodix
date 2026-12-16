from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.config import Settings

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"


def test_pilot_allowlist_is_empty_by_default(monkeypatch):
    monkeypatch.delenv("COURSE_PILOT_STUDENT_IDS", raising=False)
    assert Settings(_env_file=None).COURSE_PILOT_STUDENT_IDS == frozenset()


@pytest.mark.parametrize("raw", ["", " ", ",", " , "])
def test_blank_pilot_allowlist_means_nobody(monkeypatch, raw):
    monkeypatch.setenv("COURSE_PILOT_STUDENT_IDS", raw)
    assert Settings(_env_file=None).COURSE_PILOT_STUDENT_IDS == frozenset()


def test_pilot_allowlist_reads_comma_separated_ids(monkeypatch):
    monkeypatch.setenv("COURSE_PILOT_STUDENT_IDS", f" {A} ,{B},,{A}")
    assert Settings(_env_file=None).COURSE_PILOT_STUDENT_IDS == {UUID(A), UUID(B)}


def test_invalid_pilot_id_fails_at_startup(monkeypatch):
    monkeypatch.setenv("COURSE_PILOT_STUDENT_IDS", f"{A},not-a-uuid")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
