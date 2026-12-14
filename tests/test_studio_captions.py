"""Retirement contract for the removed Content Studio generation feature.

The old caption-generation tests were specific to the retired editor.
Keep checking that generation is absent while published media remains accessible.
"""
import ast
import unittest
from pathlib import Path

source = Path(__file__).resolve().parents[1] / 'app.py'
tree = ast.parse(source.read_text(encoding='utf-8'))

class RetiredContentStudio(unittest.TestCase):
    def test_retired_caption_generation_is_absent(self):
        functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        retired = {'studio_caption_options', 'studio_caption_groups',
                   'studio_subtitle_cues', 'studio_caption_files',
                   'studio_validate_editor_cues', 'studio_editor_caption_files',
                   'studio_recognize_captions', 'studio_translate_captions',
                   'studio_apply_caption_editor', 'content_studio_video'}
        self.assertFalse(functions & retired)

    def test_existing_media_and_normal_publishing_remain(self):
        functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue({'studio_board_video', 'studio_content_video',
                         'regular_store_video', 'regular_social_publish'} <= functions)

if __name__ == '__main__':
    unittest.main()
