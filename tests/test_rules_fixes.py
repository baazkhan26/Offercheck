import pytest

import extract
import rules


@pytest.mark.parametrize("text,flag", [
    ("Do not delay, pay Rs 1500 today.", True),
    ("Pay Rs 999 today.Do not miss this.", True),
    ("We will not share the offer until you pay Rs 3000.", True),
    ("We will never ask you, at any stage, to pay a registration fee.", False),
    ("Do not pay a registration fee to anyone.", False),
])
def test_money(text, flag):
    assert ("money" in rules.scan(text)) is flag


def test_known_false_readings():
    assert "no_interview" not in rules.scan("There is no interview fee.")
    assert extract.find_contacts("Reply today.In case of doubt, call.")[1] == []
