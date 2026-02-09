"""Tests for BlockBuilder convert phase."""

from paper_ocr_notion.targets.block_builder import convert


class TestConvertHeadings:
    def test_h1(self):
        blocks = convert("# Title")
        assert blocks[0]["type"] == "heading_1"
        assert blocks[0]["heading_1"]["rich_text"][0]["text"]["content"] == "Title"

    def test_h2(self):
        blocks = convert("## Section")
        assert blocks[0]["type"] == "heading_2"

    def test_h3(self):
        blocks = convert("### Subsection")
        assert blocks[0]["type"] == "heading_3"


class TestConvertParagraph:
    def test_plain_text(self):
        blocks = convert("Hello world")
        assert blocks[0]["type"] == "paragraph"
        assert blocks[0]["paragraph"]["rich_text"][0]["text"]["content"] == "Hello world"

    def test_empty_input(self):
        blocks = convert("")
        assert len(blocks) == 1
        assert blocks[0]["type"] == "paragraph"

    def test_long_text_split(self):
        long_text = "Word " * 500  # ~2500 chars
        blocks = convert(long_text.strip())
        assert len(blocks) >= 2
        for b in blocks:
            content = b["paragraph"]["rich_text"][0]["text"]["content"]
            assert len(content) <= 2000


class TestConvertLists:
    def test_bullet_list(self):
        blocks = convert("- Item one\n- Item two")
        assert len(blocks) == 2
        assert blocks[0]["type"] == "bulleted_list_item"
        assert blocks[1]["type"] == "bulleted_list_item"

    def test_numbered_list(self):
        blocks = convert("1. First\n2. Second")
        assert len(blocks) == 2
        assert blocks[0]["type"] == "numbered_list_item"
        assert blocks[1]["type"] == "numbered_list_item"


class TestConvertQuote:
    def test_blockquote(self):
        blocks = convert("> Some quote")
        assert blocks[0]["type"] == "quote"
        assert blocks[0]["quote"]["rich_text"][0]["text"]["content"] == "Some quote"


class TestConvertCode:
    def test_code_block(self):
        md = "```python\nprint('hello')\n```"
        blocks = convert(md)
        assert blocks[0]["type"] == "code"
        assert blocks[0]["code"]["language"] == "python"
        assert "print" in blocks[0]["code"]["rich_text"][0]["text"]["content"]

    def test_code_block_no_language(self):
        md = "```\nsome code\n```"
        blocks = convert(md)
        assert blocks[0]["type"] == "code"
        assert blocks[0]["code"]["language"] == "plain text"


class TestConvertImage:
    def test_image(self):
        md = "![Alt text](https://example.com/img.png)"
        blocks = convert(md)
        assert blocks[0]["type"] == "image"
        assert blocks[0]["image"]["external"]["url"] == "https://example.com/img.png"


class TestConvertDivider:
    def test_divider(self):
        blocks = convert("---")
        assert blocks[0]["type"] == "divider"

    def test_long_divider(self):
        blocks = convert("----------")
        assert blocks[0]["type"] == "divider"


class TestConvertTable:
    def test_simple_table(self):
        md = "| A | B |\n| --- | --- |\n| 1 | 2 |"
        blocks = convert(md)
        assert blocks[0]["type"] == "table"
        table = blocks[0]["table"]
        assert table["table_width"] == 2
        assert table["has_column_header"] is True
        assert len(table["children"]) == 2  # header + 1 data row


class TestConvertEquation:
    def test_inline_equation(self):
        md = "$$E=mc^2$$"
        blocks = convert(md)
        assert blocks[0]["type"] == "equation"
        assert blocks[0]["equation"]["expression"] == "E=mc^2"

    def test_block_equation(self):
        md = "$$\nE=mc^2\n$$"
        blocks = convert(md)
        assert blocks[0]["type"] == "equation"


class TestConvertMixed:
    def test_full_document(self):
        md = """# Title
Some paragraph text.

## Section 1
- Bullet 1
- Bullet 2

> A quote

```python
x = 1
```

---

![fig](https://img.com/a.png)"""
        blocks = convert(md)
        types = [b["type"] for b in blocks]
        assert "heading_1" in types
        assert "paragraph" in types
        assert "heading_2" in types
        assert "bulleted_list_item" in types
        assert "quote" in types
        assert "code" in types
        assert "divider" in types
        assert "image" in types

    def test_always_returns_valid_blocks(self):
        inputs = ["", "   ", "\n\n\n", "random text", "# H\n## HH"]
        for md in inputs:
            blocks = convert(md)
            assert isinstance(blocks, list)
            assert len(blocks) >= 1
            for b in blocks:
                assert "type" in b
