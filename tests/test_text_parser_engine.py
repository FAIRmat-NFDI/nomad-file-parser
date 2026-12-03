import re

import pytest

from nomad_file_parser.text_parser import Quantity, TextParser


class TrackingPattern:
    def __init__(self, pattern, calls):
        self._pattern = pattern
        self._calls = calls

    def __getattr__(self, name):
        return getattr(self._pattern, name)

    def search(self, text):
        self._calls.append('search')
        return self._pattern.search(text)

    def match(self, text):
        self._calls.append('match')
        return self._pattern.match(text)

    def finditer(self, text):
        self._calls.append('finditer')
        return self._pattern.finditer(text)

    def findall(self, text):
        self._calls.append('findall')
        return self._pattern.findall(text)


class TrackingEngine:
    def __init__(self):
        self.calls = []

    def compile(self, pattern, flags=0):
        self.calls.append('compile')
        return TrackingPattern(re.compile(pattern, flags), self.calls)


@pytest.mark.parametrize(
    ('options', 'expected_call'),
    [
        ({}, 'finditer'),
        ({'findall': True}, 'findall'),
        ({'line_parsing': True}, 'search'),
    ],
)
def test_parser_engine_used_in_every_matching_mode(tmp_path, options, expected_call):
    mainfile = tmp_path / 'values.txt'
    mainfile.write_bytes(b'value=1\nvalue=2\n')
    engine = TrackingEngine()
    quantity = Quantity('value', r'value=(\d+)', repeats=True)
    parser = TextParser(str(mainfile), [quantity], re_module=engine, **options)

    assert parser.get('value') == [1, 2]
    assert expected_call in engine.calls
    assert parser.re_module is engine
    assert parser.quantities[0].re_module is engine
    assert quantity.re_module is re
    assert parser.copy().get('value') == [1, 2]


def test_parser_engine_and_precompiled_pattern(tmp_path):
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7\n')
    engine = TrackingEngine()
    quantity = Quantity('value', re.compile(r'value=(\d+)'))
    parser = TextParser(str(mainfile), [quantity], re_module=engine)

    assert parser.get('value') == 7
    assert 'search' in engine.calls
    assert quantity.re_pattern.pattern == b'value=(\\d+)'


def test_parser_engine_overrides_precompiled_pattern(tmp_path):
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7\n')
    engine = TrackingEngine()
    quantity = Quantity('value', re.compile(rb'value=(\d+)'))
    parser = TextParser(str(mainfile), [quantity], re_module=engine)

    assert parser.get('value') == 7
    assert 'search' in engine.calls
    assert parser.quantities[0].re_module is engine
    assert quantity.re_module is re


def test_quantity_receives_engine():
    engine = TrackingEngine()
    quantity = Quantity('value', r'value=(\d+)', re_module=engine)

    assert quantity.re_module is engine
    assert quantity.re_pattern.pattern == rb'value=(\d+)'
    assert engine.calls == ['compile']


def test_quantity_can_be_reused_with_different_parser_engines(tmp_path):
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7\n')
    quantity = Quantity('value', r'value=(\d+)')
    engine = TrackingEngine()

    assert TextParser(str(mainfile), [quantity], re_module=engine).get('value') == 7
    assert TextParser(str(mainfile), [quantity]).get('value') == 7
    assert quantity.re_pattern.pattern == rb'value=(\d+)'


def test_default_parser_reconfigures_quantity_from_another_engine(tmp_path):
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7')
    engine = TrackingEngine()
    selected = TextParser(
        str(mainfile), [Quantity('value', r'value=(\d+)')], re_module=engine
    )

    default = TextParser(str(mainfile), selected.quantities)

    assert isinstance(default.quantities[0].re_pattern, re.Pattern)
    assert isinstance(selected.quantities[0].re_pattern, TrackingPattern)
    assert default.get('value') == 7


@pytest.mark.parametrize('options', [{}, {'line_parsing': True}])
def test_replacing_pattern_keeps_parser_engine_and_updates_line_pattern(
    tmp_path, options
):
    re2 = pytest.importorskip('re2')
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7')
    original = Quantity('value', r'other=(\d+)')
    parser = TextParser(str(mainfile), [original], re_module=re2, **options)
    quantity = parser.quantities[0]

    quantity.re_pattern = r'value=(\d+)\z'

    assert quantity.re_pattern.pattern == rb'value=(\d+)\z'
    assert quantity.re_patterns[0].pattern == rb'value=(\d+)\z'
    assert parser.get('value') == 7
    assert original.re_pattern.pattern == rb'other=(\d+)'


def test_findall_uses_parser_engine_for_all_quantities(tmp_path):
    mainfile = tmp_path / 'values.txt'
    mainfile.write_bytes(b'first=1\nsecond=2\n')
    engine = TrackingEngine()
    parser = TextParser(
        str(mainfile),
        [
            Quantity('first', r'first=(\d+)'),
            Quantity('second', r'second=(\d+)'),
        ],
        re_module=engine,
        findall=True,
    )

    assert parser.get('first') == 1
    assert parser.get('second') == 2
    assert 'findall' in engine.calls


def test_google_re2_end_anchor_and_nested_parser(tmp_path):
    re2 = pytest.importorskip('re2')
    mainfile = tmp_path / 'values.txt'
    mainfile.write_bytes(b'BEGIN value=7 END')
    child = TextParser(quantities=[Quantity('value', r'value=(\d+)\s*\Z')])
    quantity = Quantity('block', r'BEGIN\s*([\s\S]+?)\s*END', sub_parser=child)
    parser = TextParser(str(mainfile), [quantity], re_module=re2)

    assert parser.quantities[0].sub_parser.re_module is re2
    assert parser.quantities[0].sub_parser.quantities[0].re_module is re2
    assert child.re_module is None
    assert parser.to_dict()['block']['value'] == 7


def test_google_re2_preserves_literal_escaped_anchor(tmp_path):
    re2 = pytest.importorskip('re2')
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'\\Z')
    parser = TextParser(str(mainfile), [Quantity('value', r'(\\Z)')], re_module=re2)

    assert parser.get('value') == '\\Z'


def test_quantity_defers_engine_specific_compilation(tmp_path):
    re2 = pytest.importorskip('re2')
    mainfile = tmp_path / 'value.txt'
    mainfile.write_bytes(b'value=7')
    quantity = Quantity('value', r'value=(\d+)\z')

    assert TextParser(str(mainfile), [quantity], re_module=re2).get('value') == 7


@pytest.mark.parametrize('options', [{}, {'findall': True}, {'line_parsing': True}])
def test_google_re2_named_unit_in_each_matching_mode(tmp_path, options):
    re2 = pytest.importorskip('re2')
    mainfile = tmp_path / 'energy.txt'
    mainfile.write_bytes(b'energy=7 eV\n')
    parser = TextParser(
        str(mainfile),
        [Quantity('energy', r'energy=(\d+)\s*(?P<__unit>\w+)')],
        re_module=re2,
        **options,
    )

    assert parser.get('energy').to('eV').magnitude == 7


@pytest.mark.parametrize(
    'pattern',
    [
        r'\n\s*angle_coeff\s+(?!.*\$\{)([${}\w. /#\-]+)',
        r'MOLECULAR ORBITALS\s*\-+([\s\S]+?)(?=\n\s*\*{10})',
        r'(BLOCK\s+\d+\s+WEIGHT=\s*[-+]?\d*\.?\d+\s*[\s\S]+?)'
        r'(?=(?:BLOCK|\Z))',
        r'(\ſ+)',
    ],
)
def test_google_re2_does_not_convert_unsupported_patterns(pattern):
    re2 = pytest.importorskip('re2')
    quantity = Quantity('value', pattern, re_module=re2)

    with pytest.raises(re2.error):
        _ = quantity.re_pattern
