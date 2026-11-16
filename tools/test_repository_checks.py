"""Small offline regressions for repository policy and Markdown path resolution."""
import tempfile
import unittest
from pathlib import Path
from check_links import problems
from security import forbidden


class RepositoryChecks(unittest.TestCase):
    def test_forbidden_paths_and_safe_examples(self):
        for path in ['Gateway/.local/runtime/server.key', 'Server/.env.production',
                     'Server/secrets/token', 'Node/inbox.sqlite3-wal', 'Gateway/.venv/bin/python']:
            self.assertTrue(forbidden(path), path)
        for path in ['Server/.env.example', 'Gateway/config/common.toml', 'Node/README.md']:
            self.assertFalse(forbidden(path), path)

    def test_links_resolve_from_document_not_repository_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);(root/'docs').mkdir();(root/'Gateway').mkdir()
            (root/'Gateway/code.py').write_text('')
            (root/'docs/test.md').write_text('[ok](../Gateway/code.py#anchor)\n[broken](code.py)\n[external](https://example.invalid/x)\n```md\n[example](missing)\n```\n')
            checked, errors = problems(root, ['docs/test.md', 'Gateway/code.py'])
            self.assertEqual(checked, 2)
            self.assertEqual(errors, [('docs/test.md',2,'code.py')])

    def test_untracked_runtime_cannot_mask_broken_versioned_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'hidden.log').write_text('')
            (root/'README.md').write_text('[runtime](hidden.log)\n[escape](../outside.md)\n')
            _, errors=problems(root,['README.md'])
            self.assertEqual(len(errors),2)


if __name__ == '__main__':
    unittest.main()
