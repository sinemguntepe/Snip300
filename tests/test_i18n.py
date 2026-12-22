import pytest

from snip_i18n import LANGUAGES, STRINGS, fmt_decimal, get_language, set_language, t


def test_program_is_english_only():
    assert LANGUAGES == ("en",)
    assert list(STRINGS) == ["en"]
    assert get_language() == "en"
    assert t("btn.save") == "Save  (Ctrl+S)"


def test_turkish_is_rejected():
    with pytest.raises(ValueError):
        set_language("tr")


def test_t_fills_fields():
    assert t("status.saved", name="a.png") == "Saved: a.png"


@pytest.mark.parametrize("value, digits, expected", [(3.5426, 2, "3.54"), (9.0, 1, "9.0")])
def test_fmt_decimal_uses_point(value, digits, expected):
    assert fmt_decimal(value, digits) == expected


def test_app_title_is_snip300():
    assert t("app.title") == "Snip300"
