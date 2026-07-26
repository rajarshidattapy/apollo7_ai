from app.core.script_parsers import normalize_script_text, parse_script_file


def test_normalize_keeps_paragraphs():
    raw = "Line one.\n\n\nLine two.\n"
    assert normalize_script_text(raw) == "Line one.\n\nLine two."


def test_parse_txt_bytes():
    content = b"FADE IN:\n\nINT. ROOM - NIGHT\n\nHello."
    text, mime = parse_script_file(filename="story.txt", content=content, mime_type="text/plain")
    assert "FADE IN" in text
    assert mime == "text/plain"


def test_parse_rejects_unsupported():
    try:
        parse_script_file(filename="story.csv", content=b"a,b", mime_type="text/csv")
        assert False, "expected error"
    except Exception as exc:
        assert getattr(exc, "code", None) == "UNSUPPORTED_SCRIPT_FILE"
