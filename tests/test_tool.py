import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from typing import List, Optional, Tuple

from context_claim_check.claims import extract_claims, inline_claims
from context_claim_check.cli import main
from context_claim_check.match import found_with_alternate, is_found
from context_claim_check.repo import RepoIndex, build_index, decode_lines
from context_claim_check.rules import parse_gitignore, skip_reason

CLEAN = 'samples/clean'
DRIFT = 'samples/drift'
INDEX = RepoIndex({'src/main.py', 'app/routes/api.py', 'docs/found.md', 'top'}, {'src', 'app', 'app/routes', 'docs', 'custom'})
IGNORE = parse_gitignore(['ignored/'])


def run_cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(args, out, err)
    return status, out.getvalue(), err.getvalue()


def claims(lines: List[str]) -> List[Tuple[int, str, Optional[str]]]:
    return extract_claims(lines, INDEX)


class CliTests(unittest.TestCase):
    def test_clean(self) -> None:
        self.assertEqual(run_cli([CLEAN]), (0, 'all 2 claims found\n', ''))

    def test_drift(self) -> None:
        self.assertEqual(run_cli([DRIFT]), (1, 'AGENTS.md:1: missing: docs/missing.md\nAGENTS.md:4: missing: docs/absent.md\ndocs/CLAUDE.md:1: missing: docs/other.md\nmissing claims: 3 of 8 checked\n', ''))

    def assert_error(self, args: List[str]) -> None:
        status, out, err = run_cli(args)
        self.assertEqual((status, out), (2, ''))
        self.assertTrue(err.startswith('error: '))
        self.assertEqual(err.count('\n'), 1)

    def test_no_arguments(self) -> None:
        self.assert_error([])

    def test_two_arguments(self) -> None:
        self.assert_error([CLEAN, DRIFT])

    def test_option(self) -> None:
        self.assert_error(['-x'])

    def test_missing_root(self) -> None:
        self.assert_error(['samples/nonexistent'])

    def test_file_root(self) -> None:
        self.assert_error([CLEAN + '/AGENTS.md'])

    def test_root_symlink_component(self) -> None:
        for path in (CLEAN, 'samples'):
            with self.subTest(path=path):
                def is_link(candidate: str) -> bool:
                    return candidate.endswith('/' + path)

                with patch('context_claim_check.cli.os.path.islink', side_effect=is_link):
                    with patch('context_claim_check.cli.os.walk') as walk:
                        self.assert_error([CLEAN + '/'])
                        walk.assert_not_called()

    def test_no_context(self) -> None:
        self.assertEqual(run_cli([CLEAN + '/src']), (0, 'no context files found\n', ''))

    def test_read_error_empty_stdout(self) -> None:
        with patch('context_claim_check.cli.read_lines', side_effect=OSError('bad')):
            self.assert_error([CLEAN])

    def test_escaped_control(self) -> None:
        with patch('context_claim_check.cli.read_lines', return_value=['`src/\x1b.py`']):
            self.assertEqual(run_cli([CLEAN]), (1, 'AGENTS.md:1: missing: src/\\x1b.py\nmissing claims: 1 of 1 checked\n', ''))

    def test_skipped_files_cannot_satisfy_suffix_claims(self) -> None:
        for excluded in ('build', 'ignored'):
            with self.subTest(excluded=excluded), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'AGENTS.md').write_text('See `src/missing.py`.\n', encoding='utf-8')
                (root / '.gitignore').write_text('ignored/\n', encoding='utf-8')
                (root / excluded / 'src').mkdir(parents=True)
                (root / excluded / 'src' / 'missing.py').write_text('', encoding='utf-8')
                status, out, err = run_cli([directory])
                self.assertEqual((status, err), (1, ''))
                self.assertIn('missing: src/missing.py', out)
                (root / 'real' / 'src').mkdir(parents=True)
                (root / 'real' / 'src' / 'missing.py').write_text('', encoding='utf-8')
                self.assertEqual(run_cli([directory]), (0, 'all 1 claims found\n', ''))

    def test_anchored_ignored_file_cannot_satisfy_suffix_claim(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'AGENTS.md').write_text('See `src/missing.py`.\n', encoding='utf-8')
            (root / '.gitignore').write_text('copies/src/missing.py\n', encoding='utf-8')
            (root / 'copies' / 'src').mkdir(parents=True)
            (root / 'copies' / 'src' / 'missing.py').write_text('', encoding='utf-8')
            self.assertEqual(run_cli([directory]), (1, 'AGENTS.md:1: missing: src/missing.py\nmissing claims: 1 of 1 checked\n', ''))

    def test_skipped_folders_cannot_satisfy_suffix_claims(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'AGENTS.md').write_text('See `src/missing/`.\n', encoding='utf-8')
            (root / '.gitignore').write_text('ignored/\n', encoding='utf-8')
            for excluded in ('build', 'ignored'):
                (root / excluded / 'src' / 'missing').mkdir(parents=True)
            self.assertEqual(run_cli([directory]), (1, 'AGENTS.md:1: missing: src/missing/\nmissing claims: 1 of 1 checked\n', ''))
            (root / 'real' / 'src' / 'missing').mkdir(parents=True)
            self.assertEqual(run_cli([directory]), (0, 'all 1 claims found\n', ''))


class IndexReadingTests(unittest.TestCase):
    def test_git_pruned(self) -> None:
        dirs = ['.git', 'src']
        index = build_index([('/repo', dirs, [])], '/repo', IGNORE)
        self.assertEqual(dirs, ['src'])
        self.assertNotIn('.git', index.folders)

    def test_relative_paths(self) -> None:
        index = build_index([('/repo/a', ['b'], ['c'])], '/repo', IGNORE)
        self.assertEqual((index.folders, index.files), ({'a/b'}, {'a/c'}))

    def test_real_walk_prunes_ignored_subtrees_and_keeps_siblings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for sub in ('ignored/nested', 'ignored/live', 'build/src', 'real/src'):
                (root / sub).mkdir(parents=True)
                (root / sub / 'file.py').write_text('', encoding='utf-8')
            ignore = parse_gitignore(['ignored/nested/', '!ignored/nested/'])
            index = build_index(os.walk(directory, followlinks=False), directory, ignore)
            self.assertNotIn('ignored/nested', index.folders)
            self.assertNotIn('ignored/nested/file.py', index.files)
            self.assertNotIn('build/src/file.py', index.files)
            self.assertIn('ignored/live/file.py', index.files)
            self.assertIn('real/src/file.py', index.files)

    def test_directory_symlinks_are_not_traversed(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            (Path(outside) / 'file.py').write_text('', encoding='utf-8')
            (root / 'link').symlink_to(outside, target_is_directory=True)
            index = build_index(os.walk(directory, followlinks=False), directory, IGNORE)
            self.assertNotIn('link/file.py', index.files)

    def test_crlf(self) -> None:
        self.assertEqual(decode_lines(b'a\r\nb\r\n'), ['a', 'b'])

    def test_bom(self) -> None:
        self.assertEqual(decode_lines(b'\xef\xbb\xbfa'), ['a'])

    def test_unicode_line_separator(self) -> None:
        self.assertEqual(decode_lines('a\u2028b\nc'.encode()), ['a\u2028b', 'c'])

    def test_invalid_utf8(self) -> None:
        with self.assertRaises(UnicodeDecodeError):
            decode_lines(b'\xff')


class FenceInlineTests(unittest.TestCase):
    def test_backtick_fence(self) -> None:
        self.assertEqual(claims(['```', '`src/a.py`', '```']), [])

    def test_tilde_fence(self) -> None:
        self.assertEqual(claims(['~~~', '`src/a.py`', '~~~']), [])

    def test_short_close(self) -> None:
        self.assertEqual(claims(['````', '```', '`src/a.py`', '````']), [])

    def test_unclosed(self) -> None:
        self.assertEqual(claims(['```', '`src/a.py`']), [])

    def test_diagram_in_fence(self) -> None:
        self.assertEqual(claims(['```', '└── file.py', '```']), [(2, 'file.py', None)])

    def test_found(self) -> None:
        self.assertTrue(is_found(inline_claims('`src/main.py`', INDEX)[0], INDEX))

    def test_missing(self) -> None:
        self.assertFalse(is_found(inline_claims('`src/missing.py`', INDEX)[0], INDEX))

    def test_line_suffix(self) -> None:
        self.assertEqual(inline_claims('`src/main.py:12:3`', INDEX), ['src/main.py'])

    def test_single_number_line_suffix(self) -> None:
        self.assertEqual(inline_claims('`src/main.py:12`', INDEX), ['src/main.py'])

    def test_dot_slash(self) -> None:
        self.assertEqual(inline_claims('`././src/main.py`', INDEX), ['src/main.py'])

    def test_folder_candidate(self) -> None:
        self.assertEqual(inline_claims('`foo/bar/`', INDEX), ['foo/bar/'])

    def test_extension_candidate(self) -> None:
        self.assertEqual(inline_claims('`foo/bar.PY`', INDEX), ['foo/bar.PY'])

    def test_prefix_candidate(self) -> None:
        self.assertEqual(inline_claims('`tests/item`', INDEX), ['tests/item'])

    def test_index_candidate(self) -> None:
        self.assertEqual(inline_claims('`custom/item`', INDEX), ['custom/item'])

    def test_space(self) -> None:
        self.assertEqual(inline_claims('`src/a b.py`', INDEX), [])

    def test_double_backtick(self) -> None:
        self.assertEqual(inline_claims('``src/a.py``', INDEX), [])

    def test_escaped_backtick_delimiters(self) -> None:
        self.assertEqual(inline_claims(r'\`docs/missing.md\`', INDEX), [])
        self.assertEqual(inline_claims(r'\`docs/missing.md\` `src/main.py`', INDEX), ['src/main.py'])
        self.assertEqual(inline_claims(r'\\`src/main.py`', INDEX), ['src/main.py'])
        self.assertEqual(inline_claims(r'\\\`docs/missing.md\`', INDEX), [])
        self.assertEqual(inline_claims(r'`src/a\`', INDEX), ['src/a\\'])
        self.assertEqual(inline_claims(r'\``src/main.py` `docs/missing.md`', INDEX), ['src/main.py', 'docs/missing.md'])
        self.assertEqual(inline_claims('``text `docs/missing.md` text``', INDEX), [])

    def test_no_slash(self) -> None:
        self.assertEqual(inline_claims('`main.py`', INDEX), [])

    def test_duplicate(self) -> None:
        self.assertEqual(inline_claims('`src/a.py` `src/a.py`', INDEX), ['src/a.py'])


class DiagramTests(unittest.TestCase):
    def test_found_and_missing(self) -> None:
        values = claims(['├── docs/', '│   ├── found.md', '│   └── missing.md'])
        self.assertTrue(is_found(values[1][1], INDEX))
        self.assertFalse(is_found(values[2][1], INDEX))

    def test_depth(self) -> None:
        self.assertEqual(claims(['  └── app/', '      └── routes/', '          └── api.py'])[-1][1], 'app/routes/api.py')

    def test_root_alternate(self) -> None:
        value = claims(['label/', '└── docs/', '    └── found.md'])[-1]
        self.assertEqual(value, (3, 'label/docs/found.md', 'docs/found.md'))
        self.assertTrue(found_with_alternate(value[1], value[2], INDEX))
        self.assertFalse(found_with_alternate('label/docs/missing.md', 'docs/missing.md', INDEX))

    def test_missing_root_label_reported_by_cli(self) -> None:
        with patch('context_claim_check.cli.read_lines', return_value=['label/', '└── absent.md']):
            self.assertEqual(run_cli([CLEAN]), (1, 'AGENTS.md:2: missing: label/absent.md\nmissing claims: 1 of 1 checked\n', ''))

    def test_excluded_tree_root_label_does_not_hide_alternate(self) -> None:
        for root in ('build/', 'node_modules/'):
            with self.subTest(root=root), patch('context_claim_check.cli.read_lines',
                                               return_value=[root, '└── src/', '    └── missing.py']):
                code, out, err = run_cli([CLEAN])
                self.assertEqual((code, err), (1, ''))
                self.assertIn('missing: src/missing.py', out)
                self.assertNotIn('missing: ' + root + 'src/missing.py', out)
                self.assertNotIn('all 0 claims found', out)

    def test_invalid_tree_root_does_not_use_relative_alternate(self) -> None:
        for root in ('/opt/', 'https://example.invalid/', '<project>/', 'foo*/'):
            with self.subTest(root=root), patch('context_claim_check.cli.read_lines',
                                               return_value=[root, '└── missing.py']):
                self.assertEqual(run_cli([CLEAN]), (0, 'all 0 claims found\n', ''))

    def test_tree_paths_excluded_in_all_forms_are_skipped(self) -> None:
        with patch('context_claim_check.cli.read_lines',
                   return_value=['label/', '└── build/', '    └── missing.py']):
            self.assertEqual(run_cli([CLEAN]), (0, 'all 0 claims found\n', ''))

    def test_repeated_trailing_slashes_skipped(self) -> None:
        value = claims(['└── a//'])[0][1]
        self.assertEqual(value, 'a//')
        self.assertEqual(skip_reason(value, IGNORE), 'not-a-path')
        with patch('context_claim_check.cli.read_lines', return_value=['└── a//']):
            self.assertEqual(run_cli([CLEAN]), (0, 'all 0 claims found\n', ''))

    def test_comments(self) -> None:
        self.assertEqual([c[1] for c in claims(['├── one # comment', '└── two  description'])], ['one', 'two'])

    def test_backticks(self) -> None:
        self.assertEqual(claims(['└── `name.py`'])[0][1], 'name.py')

    def test_nbsp(self) -> None:
        self.assertEqual(claims(['└──\u00a0docs/', '\u00a0\u00a0\u00a0\u00a0└──\u00a0found.md'])[-1][1], 'docs/found.md')

    def test_invalid_indentation(self) -> None:
        self.assertEqual(len(claims(['└── a/', '  └── invalid'])), 1)

    def test_too_deep(self) -> None:
        self.assertEqual(len(claims(['└── a/', '        └── invalid'])), 1)


class RulesTests(unittest.TestCase):
    def test_url(self) -> None:
        self.assertEqual(skip_reason('https://x/a.py', IGNORE), 'url')

    def test_absolute(self) -> None:
        self.assertEqual(skip_reason('/x/a.py', IGNORE), 'absolute')

    def test_wildcard(self) -> None:
        self.assertEqual(skip_reason('x/*.py', IGNORE), 'wildcard')

    def test_placeholder(self) -> None:
        self.assertEqual(skip_reason('x/{a}.py', IGNORE), 'placeholder')

    def test_not_a_path(self) -> None:
        self.assertEqual(skip_reason('x//a.py', IGNORE), 'not-a-path')

    def test_build(self) -> None:
        self.assertEqual(skip_reason('x/build/a.py', IGNORE), 'build')

    def test_ignored(self) -> None:
        self.assertEqual(skip_reason('ignored/a.py', IGNORE), 'ignored')

    def test_first_match(self) -> None:
        self.assertEqual(skip_reason('https://x/*.py', IGNORE), 'url')

    def test_comments_blank_negations(self) -> None:
        self.assertEqual(parse_gitignore(['', '# hi', '!foo']).names, [])

    def test_trailing_slash(self) -> None:
        self.assertTrue(parse_gitignore(['foo/']).matches('foo/a'))

    def test_anchored(self) -> None:
        rules = parse_gitignore(['/foo/bar'])
        self.assertTrue(rules.matches('foo/bar/a'))
        self.assertFalse(rules.matches('x/foo/bar'))

    def test_anchored_wildcards_respect_segments(self) -> None:
        rules = parse_gitignore(['foo/*/bar'])
        self.assertTrue(rules.matches('foo/a/bar/x.py'))
        self.assertFalse(rules.matches('foo/a/b/bar/x.py'))
        self.assertFalse(rules.matches('foo/bar/x.py'))
        self.assertTrue(parse_gitignore(['foo/?/bar']).matches('foo/a/bar/x.py'))
        self.assertFalse(parse_gitignore(['foo/?/bar']).matches('foo/ab/bar/x.py'))

    def test_anchored_single_star_does_not_hide_deeper_claim(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.gitignore').write_text('foo/*/bar\n', encoding='utf-8')
            (root / 'AGENTS.md').write_text('See `foo/a/b/bar/missing.py`.\n', encoding='utf-8')
            code, out, err = run_cli([directory])
            self.assertEqual((code, err), (1, ''))
            self.assertIn('missing: foo/a/b/bar/missing.py', out)

    def test_anchored_globstar_matches_recursive_segments(self) -> None:
        rules = parse_gitignore(['foo/**/bar'])
        for path in ('foo/bar/x.py', 'foo/a/bar/x.py', 'foo/a/b/bar/x.py'):
            with self.subTest(path=path):
                self.assertTrue(rules.matches(path))
        tail = parse_gitignore(['foo/**'])
        self.assertFalse(tail.matches('foo'))
        self.assertTrue(tail.matches('foo/a'))
        self.assertTrue(tail.matches('foo/a/b'))

    def test_name_pattern(self) -> None:
        self.assertTrue(parse_gitignore(['*.tmp']).matches('x/a.tmp/z'))

    def test_ignored_context_not_read(self) -> None:
        with patch('context_claim_check.cli.read_lines', return_value=['AGENTS.md', 'CLAUDE.md']):
            self.assertEqual(run_cli([DRIFT]), (0, 'no context files found\n', ''))

    def test_build_context_not_read(self) -> None:
        with patch('context_claim_check.cli.build_index', return_value=RepoIndex({'build/AGENTS.md'}, {'build'})):
            self.assertEqual(run_cli([CLEAN]), (0, 'no context files found\n', ''))


class MatchingTests(unittest.TestCase):
    def test_indexed_matching_preserves_suffix_rules(self) -> None:
        files = {f'root/{i}/file.py' for i in range(200)} | {'other/prefixfile.py', 'root/a//odd.py'}
        folders = {f'root/{i}/folder' for i in range(200)} | {'root/a//sub'}
        index = RepoIndex(files, folders)
        claims = ['file.py', 'prefixfile.py', 'file.py/', 'folder/', 'folder', 'missing', '', '/', '/odd.py', 'a//odd.py']
        claims += [f'{i}/file.py' for i in range(210)] + [f'{i}/folder/' for i in range(210)]
        for claim in claims:
            with self.subTest(claim=claim):
                path = claim[:-1] if claim.endswith('/') else claim
                candidates = folders if claim.endswith('/') else files | folders
                expected = any(item == path or item.endswith('/' + path) for item in candidates)
                self.assertEqual(is_found(claim, index), expected)

    def test_index_is_a_consistent_snapshot(self) -> None:
        files, folders = {'a/x.py'}, {'a'}
        index = RepoIndex(files, folders)
        files.add('new.py')
        folders.add('new')
        self.assertFalse(is_found('new.py', index))
        self.assertFalse(is_found('new/', index))
    def test_exact(self) -> None:
        self.assertTrue(is_found('src/main.py', INDEX))

    def test_suffix(self) -> None:
        self.assertTrue(is_found('routes/api.py', INDEX))

    def test_folder_not_file(self) -> None:
        self.assertFalse(is_found('src/main.py/', INDEX))

    def test_case(self) -> None:
        self.assertFalse(is_found('src/Main.py', INDEX))

    def test_alternate(self) -> None:
        self.assertTrue(found_with_alternate('label/src/main.py', 'src/main.py', INDEX))
