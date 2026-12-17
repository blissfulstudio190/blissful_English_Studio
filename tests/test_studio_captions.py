"""Retirement contract for the removed Content Studio generation feature.

The old caption-generation tests were specific to the retired editor.
Keep checking that generation is absent while published media remains accessible.
"""
import ast
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]

def function_names(paths):
    return {node.name for path in paths for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.FunctionDef)}

class RetiredContentStudio(unittest.TestCase):
    def test_retired_caption_generation_is_absent(self):
        functions = function_names([root / 'app.py', *root.glob('studio_*.py')])
        retired = {'studio_caption_options', 'studio_caption_groups',
                   'studio_subtitle_cues', 'studio_caption_files',
                   'studio_validate_editor_cues', 'studio_editor_caption_files',
                   'studio_recognize_captions', 'studio_translate_captions',
                   'studio_apply_caption_editor', 'content_studio_video'}
        self.assertFalse(functions & retired)

    def test_existing_media_and_normal_publishing_remain(self):
        functions = function_names([root / 'studio_social_media.py', root / 'studio_social_publishing.py'])
        self.assertTrue({'studio_board_video', 'studio_content_video',
                         'regular_store_video', 'regular_social_publish'} <= functions)

if __name__ == '__main__':
    unittest.main()
