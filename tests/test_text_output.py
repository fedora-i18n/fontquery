# SPDX-License-Identifier: MIT

"""Text exports must not depend on the colour support of stdout."""

import json
import sys
from unittest.mock import patch

import pytest

from fontquery import diff, htmlformatter


@pytest.fixture(autouse=True)
def force_terminal_colors(monkeypatch):
    # Model a colour-capable terminal even when CI itself redirects stdout.
    def color(text, *args, **kwargs):
        return f'\x1b[31m{text}\x1b[0m'

    monkeypatch.setattr(htmlformatter, 'colored', color)


def fonts(family):
    return {
        'id': 'fedora', 'version_id': '43', 'pattern': 'minimal',
        'fonts': [
            {'lang_name': 'English', 'lang': 'en', 'alias': alias,
             'family': family, 'file': 'test.ttf'}
            for alias in htmlformatter.FONT_ALIASES
        ],
    }


def test_diff_to_file(tmp_path, monkeypatch):
    output = tmp_path / 'results.text'
    monkeypatch.setattr(sys, 'argv', ['fontquery-diff', '--loose-comparison',
                                      '43', '--output', str(output)])
    monkeypatch.setattr(diff, 'LOCAL_NOT_SUPPORTED', False)
    with patch.object(diff.shutil, 'which', return_value='podman'), \
            patch.object(diff, 'load_json', side_effect=[json.dumps(fonts('Before')),
                                                        json.dumps(fonts('After'))]), \
            pytest.raises(SystemExit) as status:
        diff.main()

    assert status.value.code == 1
    text = output.read_text()
    assert 'Before' in text and 'After' in text
    assert '\x1b' not in text


def test_plain_cell():
    with patch.object(htmlformatter, 'colored', side_effect=AssertionError):
        assert htmlformatter.ColoredText('plain').cstr() == 'plain'


def test_terminal_highlights():
    renderer = htmlformatter.TextRenderer()
    lines = htmlformatter.generate_diff(renderer, '', fonts('Before'),
                                        fonts('After'), True, False)
    assert '\x1b[' in next(lines)


def test_table_to_file(tmp_path, monkeypatch):
    source = tmp_path / 'fonts.json'
    source.write_text(json.dumps(fonts('Example')))
    output = tmp_path / 'results.text'
    monkeypatch.setattr(sys, 'argv', ['fq2html', '-R', 'text', '-o',
                                      str(output), str(source)])
    with pytest.raises(SystemExit) as status:
        htmlformatter.main()
    assert status.value.code == 0
    text = output.read_text()
    assert 'Example' in text
    assert '\x1b' not in text


@pytest.mark.parametrize('kind', ['text', 'html'])
@pytest.mark.parametrize('new_name, exit_code', [('After', 1), ('Before', 0)])
def test_file_comparison(tmp_path, monkeypatch, kind, new_name, exit_code):
    before, after = tmp_path / 'before.json', tmp_path / 'after.json'
    before.write_text(json.dumps(fonts('Before')))
    after.write_text(json.dumps(fonts(new_name)))
    output = tmp_path / f'changes.{kind}'
    monkeypatch.setattr(sys, 'argv', ['fq2html', '-R', kind, '-o', str(output),
                                      '--diff', str(after), str(before)])
    with pytest.raises(SystemExit) as status:
        htmlformatter.main()
    assert status.value.code == exit_code
    text = output.read_text()
    assert 'Before' in text and new_name in text
    assert '\x1b' not in text
    if kind == 'html':
        assert '<table>' in text and text.rstrip().endswith('</html>')
