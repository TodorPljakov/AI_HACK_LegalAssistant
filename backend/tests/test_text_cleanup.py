from app.text_cleanup import (
    has_language_noise,
    is_cleanup_safe,
    latin_noise_tokens,
    repair_text,
)


def test_repairs_latin_transliterations():
    text = "Имате право на najmalku 20 rabotni dena godisen odmor."
    fixed = repair_text(text)
    assert "najmalku" not in fixed
    assert "најмалку" in fixed
    assert "работни" in fixed
    assert "дена" in fixed
    assert "годишен" in fixed


def test_repairs_misspelled_latin_variant():
    assert repair_text("najmanku 20 dena") == "најмалку 20 дена"


def test_replaces_english_leakage():
    fixed = repair_text(
        "Побарајте помош од Ministry of Interior, alternatively contact the concept."
    )
    assert "Ministry" not in fixed
    assert "alternatively" not in fixed
    assert "concept" not in fixed
    assert "Министерството за внатрешни работи" in fixed
    assert "алтернативно" in fixed


def test_generic_transliteration_for_unlisted_word():
    assert repair_text("bezbednost") == "безбедност"


def test_noise_detection_ignores_allowed_acronyms():
    assert latin_noise_tokens("Според EU и CELEX, GDPR важи.") == []
    assert not has_language_noise("Ова е чист македонски текст [1].")


def test_noise_detection_flags_latin_and_english():
    noise = latin_noise_tokens("najmalku alternatively concept")
    assert "najmalku" in noise
    assert "alternatively" in noise
    assert "concept" in noise


def test_cleanup_guard_rejects_dropped_citation():
    original = "Имате право на 20 дена [1]."
    cleaned = "Имате право на 20 дена."
    assert not is_cleanup_safe(original, cleaned)


def test_cleanup_guard_rejects_dropped_number():
    original = "Имате право на 20 дена [1]."
    cleaned = "Имате право на дваесет дена [1]."
    assert not is_cleanup_safe(original, cleaned)


def test_cleanup_guard_accepts_language_only_rewrite():
    original = "Имате право na najmalku 20 dena [1]."
    cleaned = "Имате право на најмалку 20 дена [1]."
    assert is_cleanup_safe(original, cleaned)


def test_normalization_removes_zero_width_characters():
    fixed = repair_text("Закон\u200b за\u200b работните односи")
    assert "\u200b" not in fixed
    assert fixed == "Закон за работните односи"


def test_repairs_recurring_cyrillic_slips():
    assert repair_text("подзаконска акта и регулава") == "подзаконски акт и регулатива"
    assert repair_text("вашниот работен стаж") == "вашиот работен стаж"
    assert repair_text("Ако вработивте годинава") == "Ако сте вработени годинава"
    assert repair_text("заштита на домашниот претвор") == "заштита на домот"
    assert repair_text("управлявате возило") == "управувате возило"
    assert repair_text("Исключоците се наведени") == "Исклучоците се наведени"
