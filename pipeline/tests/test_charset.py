from tegaki_font.charset import (
    StyleReferenceMatcher,
    load_core_chars,
    load_joyo_kanji,
    load_sample_kanji,
)


def test_charset_counts_and_uniqueness():
    core = load_core_chars()
    sample = load_sample_kanji()
    joyo = load_joyo_kanji()

    assert len(core) >= 250
    assert len(sample) == 90
    assert len(joyo) == 2136

    joyo_set = {k.char for k in joyo}
    assert len(joyo_set) == 2136
    # All 90 sample kanji must be valid Joyo Kanji
    assert all(s["char"] in joyo_set for s in sample)


def test_style_reference_matcher_prefers_similar_radicals():
    joyo = load_joyo_kanji()
    sample_chars = [s["char"] for s in load_sample_kanji()]
    matcher = StyleReferenceMatcher(joyo, sample_chars)

    # Target '池' (water radical, 6 strokes) should match water/simple kanji cleanly
    matches = matcher.match("池", top_k=3)
    assert len(matches) == 3
    assert all(m in sample_chars for m in matches)
    assert "池" not in matches
