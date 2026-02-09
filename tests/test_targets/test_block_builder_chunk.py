"""Tests for BlockBuilder chunk function."""

from paper_ocr_notion.targets.block_builder import chunk_blocks


def _block(i: int) -> dict:
    return {"type": "paragraph", "paragraph": {"rich_text": [{"text": {"content": str(i)}}]}}


class TestChunkBlocks:
    def test_empty_list(self):
        result = chunk_blocks([])
        assert result == [[]]

    def test_under_max(self):
        blocks = [_block(i) for i in range(50)]
        result = chunk_blocks(blocks)
        assert len(result) == 1
        assert len(result[0]) == 50

    def test_exactly_100(self):
        blocks = [_block(i) for i in range(100)]
        result = chunk_blocks(blocks)
        assert len(result) == 1
        assert len(result[0]) == 100

    def test_150_splits_to_two(self):
        blocks = [_block(i) for i in range(150)]
        result = chunk_blocks(blocks, max_size=100)
        assert len(result) == 2
        assert len(result[0]) == 100
        assert len(result[1]) == 50

    def test_order_preserved(self):
        blocks = [_block(i) for i in range(250)]
        result = chunk_blocks(blocks, max_size=100)
        flat = [b for chunk in result for b in chunk]
        assert flat == blocks

    def test_custom_max_size(self):
        blocks = [_block(i) for i in range(10)]
        result = chunk_blocks(blocks, max_size=3)
        assert len(result) == 4  # 3, 3, 3, 1
        assert len(result[0]) == 3
        assert len(result[-1]) == 1

    def test_single_block(self):
        blocks = [_block(0)]
        result = chunk_blocks(blocks)
        assert len(result) == 1
        assert len(result[0]) == 1
