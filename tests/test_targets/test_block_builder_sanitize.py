"""Tests for BlockBuilder sanitize phase."""

from paper_ocr_notion.targets.block_builder import sanitize


class TestSanitize:
    def test_passthrough_normal_markdown(self):
        md = "# Hello\nParagraph text.\n- item\n"
        assert sanitize(md) == md

    def test_removes_control_chars(self):
        text = "Hello\x00World\x07Test\x1f"
        result = sanitize(text)
        assert "\x00" not in result
        assert "\x07" not in result
        assert "\x1f" not in result
        assert "HelloWorldTest" in result

    def test_preserves_newlines_tabs(self):
        text = "Line 1\nLine 2\tTabbed"
        assert sanitize(text) == text

    def test_fixes_double_spaces(self):
        text = "Too  many   spaces"
        assert sanitize(text) == "Too many spaces"

    def test_fixes_broken_headings(self):
        text = "#Hello\n##World\n###Test"
        result = sanitize(text)
        assert "# Hello" in result
        assert "## World" in result
        assert "### Test" in result

    def test_unicode_normalization(self):
        # NFD: e + combining accent vs NFC: single char
        nfd = "caf\u0065\u0301"  # e + combining acute
        result = sanitize(nfd)
        assert result == "caf\u00e9"  # NFC form

    def test_idempotent(self):
        inputs = [
            "# Hello\nWorld",
            "##Broken heading\x00 with\x07control",
            "  lots  of   spaces  ",
            "caf\u0065\u0301",
            "",
        ]
        for text in inputs:
            first = sanitize(text)
            second = sanitize(first)
            assert first == second, f"Not idempotent for: {text!r}"
