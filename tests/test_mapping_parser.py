import logging
from copy import deepcopy
from typing import Any
from unittest.mock import Mock

import numpy as np
import pytest
from nomad.datamodel import ArchiveSection
from nomad.datamodel.metainfo.annotations import Mapper as MapperAnnotation
from nomad.metainfo import Quantity, SubSection
from nomad.metainfo.data_type import JSON

from nomad_file_parser.logging import StructuredLoggerAdapter
from nomad_file_parser.mapping_parser import (
    MAPPING_ANNOTATION_KEY,
    BaseMapper,
    Data,
    HDF5Parser,
    Mapper,
    MappingParser,
    MetainfoParser,
    Path,
    PathParser,
    TextParser,
    Transformer,
    XMLParser,
)
from nomad_file_parser.text_parser import Quantity as TextQuantity
from nomad_file_parser.text_parser import TextParser as TextFileParser


class BSection(ArchiveSection):
    v = Quantity(type=np.float64, shape=[2, 2])
    v.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='.v'),
        hdf5=MapperAnnotation(mapper=('get_v', ['.v[0].d'])),
    )

    v2 = Quantity(type=str)
    v2.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='.c[0].d[1]'),
        hdf5=MapperAnnotation(mapper='g.v[-2]'),
        text=MapperAnnotation(mapper='version'),
    )

    v3 = Quantity(type=float)
    v3.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        text=MapperAnnotation(mapper='.energy')
    )


class CSection(ArchiveSection):
    i = Quantity(type=int)
    i.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='.d'),
        hdf5=MapperAnnotation(mapper='.i | [1]'),
    )

    e = Quantity(type=str)
    e.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='a.b2.c.e[?"@name"==\'item2\'].k[1] | [0]'),
        hdf5=MapperAnnotation(mapper=('to_string', ['.f[?"@index">=`1`].__value'])),
    )

    g = Quantity(type=np.float64, shape=[2, 5])
    g.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper=('slice', ['a.b2.c.f.g.i'])),
        hdf5=MapperAnnotation(mapper='g.g.c1.d[:2].e[-5:]'),
    )


class B2Section(ArchiveSection):
    c = SubSection(sub_section=CSection)
    c.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='.c'),
        hdf5=MapperAnnotation(mapper='g.g.c1'),
    )

    b = SubSection(sub_section=BSection)
    b.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='a.b'),
        hdf5=MapperAnnotation(mapper='.c'),
    )


class ExampleSection(ArchiveSection):
    b = SubSection(sub_section=BSection, repeats=True)
    b.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='a.b1'),
        hdf5=MapperAnnotation(mapper='.g1'),
        text=MapperAnnotation(mapper='calculation'),
    )
    b2 = SubSection(sub_section=B2Section)
    b2.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
        xml=MapperAnnotation(mapper='a.b2'),
        hdf5=MapperAnnotation(mapper='g.g'),
    )


ExampleSection.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
    xml=MapperAnnotation(mapper='a'),
    hdf5=MapperAnnotation(mapper='g'),
    text=MapperAnnotation(),
)


class ExampleXMLParser(XMLParser):
    @staticmethod
    def get_eigenvalues_energies(value, n_spin, n_kpoints):
        array = np.transpose(value)[0].T
        return np.reshape(array, (n_spin, n_kpoints, len(array[0])))

    @staticmethod
    def get_version(version, sub_version, platform):
        return ' '.join([' '.join(s.split()) for s in [version, sub_version, platform]])

    @staticmethod
    def slice(value):
        return np.array(value)[2:]


class ExampleHDF5Parser(HDF5Parser):
    @staticmethod
    def get_v(value):
        return np.array(value)[1:, :2]

    @staticmethod
    def to_string(value):
        return '-'.join([str(n) for n in value])


class ExampleParser(MappingParser):
    def from_dict(self, dct: dict[str, Any]):
        return super().from_dict(dct)  # type: ignore

    def load_file(self) -> Any:
        return super().load_file()

    def to_dict(self, **kwargs) -> dict[str | int, Any]:
        return super().to_dict(**kwargs)

    def slice(self, value):
        return value[1]


@pytest.fixture(scope='module')
def text_parser() -> TextParser:
    outcar_parser = TextFileParser(
        quantities=[
            TextQuantity('version', r'vasp\.([\S]+)'),
            TextQuantity(
                'calculation',
                r'(FREE ENERGIE OF THE ION\-ELECTRON SYSTEM[\s\S]+?entropy.+)',
                repeats=True,
                sub_parser=TextFileParser(
                    quantities=[
                        TextQuantity(
                            'energy',
                            r'free\s*energy\s*TOTEN\s*=\s*([\-\d\.]+)',
                            dtype=float,
                        )
                    ]
                ),
            ),
        ]
    )
    return TextParser(
        text_parser=outcar_parser, filepath='tests/data/parsers/vasp_outcar/OUTCAR'
    )


@pytest.fixture(scope='module')
def xml_parser() -> ExampleXMLParser:
    return ExampleXMLParser(filepath='tests/data/parsing/file_parser/test.xml')


@pytest.fixture(scope='module')
def hdf5_parser() -> ExampleHDF5Parser:
    return ExampleHDF5Parser(filepath='tests/data/parsing/file_parser/test.h5')


@pytest.fixture(scope='module')
def archive_parser() -> MetainfoParser:
    return MetainfoParser()


@pytest.fixture(scope='module')
def data():
    return {
        'a': {
            'b': [
                {'c': {'d': 1, 'e': 'x'}, 'f': [1.0, 2.0]},
                {'c': 2, 'd': [{'e': 'y', 'f': np.eye(2)}]},
            ],
            'c': [
                {'n': 'x', 'v': 1},
                {'n': 'y', 'v': 2},
            ],
        },
        'b': [
            {
                'c': [
                    {'d': 3, 'e': [[1, 2], [3, 4]]},
                    {'d': 4, 'e': [[1, 0], [2, 0]]},
                ]
            },
            {'c': {'d': 1, 'e': 'z'}},
        ],
        'c': [
            {'n': 1, 'v': 'a'},
            {'n': 2, 'v': 'b'},
        ],
    }


def assert_equal(v1, v2):
    if isinstance(v1, dict):
        for key, val in v1.items():
            assert key in v2
            assert_equal(val, v2[key])
    elif isinstance(v1, list):
        assert isinstance(v2, list)
        for n, v in enumerate(v1):
            assert_equal(v, v2[n])
    else:
        equal = v1 == v2
        assert equal.all() if isinstance(equal, np.ndarray) else equal


class TestPath:
    @pytest.mark.parametrize(
        'path, result',
        [
            pytest.param('a.b[1].c', 2),
            pytest.param('b[0].c[0:2].d', [3, 4]),
            pytest.param('b[0].c[0:2].e', [[[1, 2], [3, 4]], [[1, 0], [2, 0]]]),
            pytest.param('a.b[1].d[0].f', np.eye(2)),
            pytest.param('b[1].c.e', 'z'),
            pytest.param('a[1].b.c.d', None),
            pytest.param("a.c[?n=='x'].v | [0]", 1),
            pytest.param('c[?n>=`1`].v | [1]', 'b'),
        ],
    )
    def test_get_data(self, path, result, data):
        path = Path(path=path)
        value = path.get_data(data)
        assert_equal(value, result)

    @pytest.mark.parametrize(
        'path, data, target, result',
        [
            pytest.param('a.b', 'x', {}, 'x'),
            pytest.param('a[1:3].b.c[0].d[0:3]', 'y', {}, [['y'] * 3] * 2),
            pytest.param('a.b[0:3].c[1:2]', [[1], [2], [3]], {}, [[1], [2], [3]]),
            pytest.param('a[1:4].b', ['a', 'b', 'c'], {}, ['a', 'b', 'c']),
            pytest.param('a[0:2].b.c', [1, 2, 3], {}, [[1, 2, 3]] * 2),
            pytest.param(
                'a[0].b[0:2].c[0]',
                [['x'], ['y']],
                {'a': [{'b': [{'c': ['a']}, {'c': ['b']}]}]},
                ['x', 'y'],
            ),
            pytest.param(
                'a[0].b[0:2]',
                [['x'], ['y']],
                {'a': [{'b': ['a', 'b']}]},
                [['x'], ['y']],
            ),
        ],
    )
    def test_set_data(self, path, data, target, result):
        path = Path(path=path)
        path.set_data(data, target)
        value = path.get_data(target)
        assert_equal(value, result)

    def test_set_data_nested_update_mode_overrides_parent(self):
        path = Path(path='items')
        target = {
            'items': [
                {
                    'entries': [
                        {
                            'kind': 'existing',
                            'value': 1,
                        }
                    ]
                }
            ]
        }
        data = [
            {
                '.entries': [
                    {
                        '.kind': 'incoming',
                        '.label': 'x',
                    }
                ]
            }
        ]

        path.set_data(
            data,
            target,
            update_mode={
                '__update_mode': 'merge',
                '.entries': {'__update_mode': 'append'},
            },
        )

        item_data = target['items'][0]
        entries = item_data.get('entries', item_data.get('.entries', []))
        assert len(entries) == 2
        assert any('label' in section or '.label' in section for section in entries)
        assert any('value' in section or '.value' in section for section in entries)
        assert {
            section.get('kind', section.get('.kind'))
            for section in entries
            if 'kind' in section or '.kind' in section
        } == {
            'existing',
            'incoming',
        }

    def test_set_data_merge_last_scalar_list(self):
        path = Path(path='a.b')
        target = {'a': {'b': [10, 20]}}

        path.set_data([1, 2, 3, 4, 5], target, update_mode='merge@last')

        assert target['a']['b'] == [1, 2, 3, 10, 20]

    def test_set_data_merge_last_scalar_list_current_longer(self):
        path = Path(path='a.b')
        target = {'a': {'b': [10, 20, 30, 40, 50]}}

        path.set_data([1, 2], target, update_mode='merge@last')

        assert target['a']['b'] == [10, 20, 30, 40, 50]

    def test_set_data_merge_invalid_index_raises(self):
        path = Path(path='a.b')
        target = {'a': {'b': [10, 20]}}

        with pytest.raises(ValueError, match='merge index must be an integer'):
            path.set_data([1, 2, 3], target, update_mode='merge@foo')


class TestMapper:
    def test_from_dict_propagates_logger_to_nested_mappers(self):
        logger = Mock()

        BaseMapper.from_dict(
            {'mapper': [{'mapper': {'invalid': 'mapper'}}]}, logger=logger
        )

        logger.error.assert_called_once_with('Unknown mapper type.')

    def test_structured_logger_adapter_merges_bound_context(self):
        logger = StructuredLoggerAdapter(
            logging.getLogger(__name__), {'parser_name': 'example'}
        )

        _, kwargs = logger.process(
            'message', {'extra': {'entry_id': 'entry'}, 'line_number': 42}
        )

        assert kwargs['extra'] == {
            'parser_name': 'example',
            'entry_id': 'entry',
            'line_number': 42,
        }

    def test_mapping_parser_wraps_stdlib_logger_adapter(self):
        logger = logging.LoggerAdapter(
            logging.getLogger(__name__), {'parser_name': 'example'}
        )
        parser = ExampleParser(logger=logger)

        assert isinstance(parser.logger, StructuredLoggerAdapter)
        _, kwargs = parser.logger.process('message', {'function_name': 'transform'})
        assert kwargs['extra'] == {
            'parser_name': 'example',
            'function_name': 'transform',
        }

    def test_transformer_logs_evaluation_error(self):
        logger = Mock()
        transformer = Transformer(function_name='missing_function')
        parser = ExampleParser(data={}, logger=logger)

        assert transformer.get_data({}, parser) is None
        logger.exception.assert_called_once_with(
            'Error evaluating mapping function.',
            function_name='missing_function',
        )

    @pytest.mark.parametrize(
        'dct, expected',
        [
            pytest.param(
                dict(source='a', target='b', mapper='v'),
                Transformer(
                    source=Data(path=Path(path='a')),
                    target=Data(path=Path(path='b')),
                    function_args=[Path(path='v')],
                ),
            ),
            pytest.param(
                dict(source='a', path='.v', path_parser='jsonpath_ng'),
                Transformer(
                    source=Data(
                        path=Path(
                            path='a', parser=PathParser(parser_name='jsonpath_ng')
                        ),
                        path_parser=PathParser(parser_name='jsonpath_ng'),
                    ),
                    function_args=[
                        Path(
                            parser=PathParser(parser_name='jsonpath_ng'),
                            path='.v',
                            parent=Path(
                                path='a', parser=PathParser(parser_name='jsonpath_ng')
                            ),
                        )
                    ],
                ),
            ),
            pytest.param(
                dict(target='b', source='a', mapper=('eval', ['.a', 'b'])),
                Transformer(
                    source=Data(path=Path(path='a')),
                    target=Data(path=Path(path='b')),
                    function_name='eval',
                    function_args=[
                        Path(path='.a', parent=Path(path='a')),
                        Path(path='b'),
                    ],
                ),
            ),
            pytest.param(
                dict(
                    source=Data(
                        transformer=Transformer(function_args=[Path(path='a')])
                    ),
                    function_name='eval',
                    function_args=[Path(path='.b')],
                ),
                Transformer(
                    source=Data(
                        transformer=Transformer(function_args=[Path(path='a')])
                    ),
                    function_name='eval',
                    function_args=[Path(path='.b', parent=Path(path='a'))],
                ),
            ),
            pytest.param(
                dict(
                    source='a',
                    remove=True,
                    mapper=[
                        dict(path='.c', source='.b'),
                        dict(
                            path_parser='jsonpath_ng',
                            mapper=['eval', ['.x']],
                            remove=False,
                        ),
                        dict(
                            path_parser='jsonpath_ng',
                            mapper=[dict(mapper='.d', remove=True)],
                            source='.b',
                            remove=False,
                        ),
                    ],
                ),
                Mapper(
                    source=Data(path=Path(path='a')),
                    remove=True,
                    mappers=[
                        Transformer(
                            function_args=[
                                Path(
                                    path='.c',
                                    parent=Path(path='.b', parent=Path(path='a')),
                                )
                            ],
                            source=Data(
                                path=Path(path='.b', parent=Path(path='a')),
                                parent=Path(path='a'),
                            ),
                            remove=True,
                        ),
                        Transformer(
                            function_name='eval',
                            function_args=[
                                Path(
                                    path='.x',
                                    parser=PathParser(parser_name='jsonpath_ng'),
                                    parent=Path(path='a'),
                                )
                            ],
                            remove=False,
                        ),
                        Mapper(
                            mappers=[
                                Transformer(
                                    function_args=[
                                        Path(
                                            path='.d',
                                            parent=Path(
                                                path='.b',
                                                parser=PathParser(
                                                    parser_name='jsonpath_ng'
                                                ),
                                                parent=Path(path='a'),
                                            ),
                                        )
                                    ],
                                    remove=True,
                                )
                            ],
                            source=Data(
                                path=Path(
                                    path='.b',
                                    parser=PathParser(parser_name='jsonpath_ng'),
                                    parent=Path(path='a'),
                                ),
                                path_parser=PathParser(parser_name='jsonpath_ng'),
                                parent=Path(path='a'),
                            ),
                            remove=False,
                        ),
                    ],
                ),
            ),
        ],
    )
    def test_from_dict(self, dct, expected):
        def assert_mappers_equal(m1, m2):
            assert isinstance(m1, type(m2))
            assert m1.source == m2.source
            assert m1.target == m2.target
            assert m1.remove == m2.remove
            assert m1.indices == m2.indices
            if isinstance(m1, Mapper):
                for n, sm1 in enumerate(m1.mappers):
                    assert_mappers_equal(sm1, m2.mappers[n])
            elif isinstance(m1, Transformer):
                assert m1.function_name == m2.function_name
                for n, arg in enumerate(m1.function_args):
                    assert arg == m2.function_args[n]

        mapper = Mapper.from_dict(dct)
        assert_mappers_equal(mapper, expected)

    @pytest.mark.parametrize('remove', [True, False])
    @pytest.mark.parametrize(
        'mapper, expected',
        [
            pytest.param(
                Mapper(
                    mappers=[
                        Transformer(
                            source=Data(
                                path=Path(
                                    path='a.b',
                                    parser=PathParser(parser_name='jsonpath_ng'),
                                )
                            ),
                            function_args=[
                                Path(
                                    path='.f',
                                    parser=PathParser(parser_name='jsonpath_ng'),
                                )
                            ],
                            target=Data(path=Path(path='x')),
                        )
                    ]
                ),
                dict(x=[1.0, 2.0]),
            ),
            pytest.param(
                Mapper(
                    mappers=[
                        Transformer(
                            source=Data(
                                transformer=Transformer(
                                    function_args=[Path(path='a.b')]
                                )
                            ),
                            function_args=[Path(path='.f')],
                            target=Data(path=Path(path='x')),
                        )
                    ],
                ),
                dict(x=[1.0, 2.0]),
            ),
            pytest.param(
                Mapper(
                    mappers=[
                        Transformer(
                            source=Data(
                                transformer=Transformer(
                                    function_args=[Path(path='b[0].c')]
                                )
                            ),
                            function_args=[Path(path='.e')],
                            function_name='slice',
                            target=Data(path=Path(path='x')),
                        )
                    ]
                ),
                dict(x=[3.0, 4.0]),
            ),
            pytest.param(
                Mapper(
                    mappers=[
                        Mapper(
                            source=Data(path=Path(path='a')),
                            mappers=[
                                Mapper(
                                    mappers=[
                                        Transformer(
                                            function_args=[Path(path='.d[0].e')],
                                            target=Data(path=Path(path='z')),
                                        )
                                    ],
                                    source=Data(path=Path(path='.b')),
                                    indices=None,
                                    target=Data(path=Path(path='y')),
                                )
                            ],
                            target=Data(path=Path(path='x')),
                        ),
                        Transformer(
                            function_args=[Path(path='c[?n==`2`].v | [0]')],
                            target=Data(path=Path(path='x2')),
                        ),
                    ]
                ),
                dict(x=dict(y=dict(z='y')), x2='b'),
            ),
        ],
    )
    def test_get_data(self, data, remove, mapper, expected):
        source = deepcopy(data)
        parser = ExampleParser(data=source)
        mapper.remove = remove
        result = mapper.get_data(source, parser)
        assert_equal(expected, result)
        if remove:
            assert not mapper.get_data(source, parser)


class TestMappingParser:
    @pytest.mark.parametrize(
        'override, remaining',
        [
            ({}, {'b', 'shared'}),
            ({'remove': False}, {'a', 'b', 'shared'}),
            ({'remove': True}, {'shared'}),
            ({'remove': {'group': {'.second': True}}}, {'shared'}),
            ({'remove': {'.group': False}}, {'a', 'b', 'shared'}),
        ],
    )
    def test_field_remove(self, override, remaining):
        mapper = BaseMapper.from_dict(
            {
                'mapper': [
                    {
                        'target': 'group',
                        'remove': True,
                        'mapper': [
                            {'target': '.first', 'mapper': 'a'},
                            {'target': '.second', 'mapper': 'b', 'remove': False},
                            {'target': '.third', 'mapper': 'shared'},
                            {'target': '.fourth', 'mapper': 'shared'},
                        ],
                    }
                ],
            }
        )
        source = ExampleParser(data={'a': 1, 'b': 2, 'shared': 3})
        target = ExampleParser(data={})
        source.convert(target, mapper, **override)
        assert set(source.data) == remaining
        assert target.data == {
            'group': {'first': 1, 'second': 2, 'third': 3, 'fourth': 3}
        }

    @pytest.mark.parametrize(
        'setting, override, raises',
        [
            (True, {}, True),
            (True, {'debug': False}, False),
            (True, {'debug': {'result': False}}, False),
            (False, {'debug': True}, True),
            (False, {'debug': {'.result': True}}, True),
        ],
    )
    def test_field_debug_annotation(self, setting, override, raises):
        class Result(ArchiveSection):
            result = Quantity(type=int)
            result.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
                mapping=MapperAnnotation(mapper=('slice', ['items']), debug=setting)
            )

        Result.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
            mapping=MapperAnnotation(mapper='@')
        )
        target = MetainfoParser(data_object=Result())
        source = ExampleParser(data={'items': []})
        if raises:
            with pytest.raises(RuntimeError, match='Error evaluating slice'):
                source.convert(target, **override)
        else:
            source.convert(target, **override)
            assert target.data_object.result is None

    @pytest.mark.parametrize(
        'file_inputs',
        [
            {'filepath': 'mainfile', 'data_object': object()},
            {'data_object': object(), 'filepath': 'mainfile'},
        ],
    )
    def test_constructor_applies_attributes_without_overwriting_them(self, file_inputs):
        logger = object()
        mapper = Mapper()
        data = {'value': 1}
        required_paths = ['value']
        open_file = Mock()

        parser = ExampleParser(
            open=open_file,
            data=data,
            mapper=mapper,
            required_paths=required_paths,
            logger=logger,
            parse_only_required=True,
            **file_inputs,
        )

        assert parser._open is open_file
        assert parser._data is data
        assert parser.filepath == 'mainfile'
        assert parser._data_object is file_inputs['data_object']
        assert parser.mapper is mapper
        assert parser._required_paths is required_paths
        assert parser.logger is logger
        assert parser.parse_only_required is True

    def test_logger_propagates_to_loaded_file_parser(self, monkeypatch):
        logger = object()
        child_parser = TextFileParser()
        parser = ExampleParser(logger=logger)
        monkeypatch.setattr(parser, 'load_file', lambda: child_parser)

        assert parser.logger is logger
        assert parser.data_object is child_parser
        assert child_parser.logger is logger

        replacement_logger = object()
        parser.logger = replacement_logger
        assert child_parser.logger is replacement_logger

    def test_set_data_nested_update_mode_per_key(self, monkeypatch):
        parser = ExampleParser(data={})
        update_modes: list[tuple[str, dict]] = []

        def fake_set_data(self, data, target, **kwargs):
            update_modes.append((self.path, kwargs['mapper_spec']))
            return data

        monkeypatch.setattr(Path, 'set_data', fake_set_data)
        parser.set_data(
            {'a': {'b': 1, 'c': 2}},
            {},
            update_mode={
                '__update_mode': 'merge',
                'a': {
                    '__update_mode': 'merge',
                    '.b': {'__update_mode': 'replace'},
                    '.c': {'__update_mode': 'append'},
                },
            },
        )

        mode_map = {path: mode for path, mode in update_modes}
        assert mode_map['a']['__update_mode'] == 'merge'
        assert mode_map['b']['__update_mode'] == 'replace'
        assert mode_map['c']['__update_mode'] == 'append'

    def test_mapper_spec_merges_field_aliases_once(self):
        mapper = BaseMapper.from_dict(
            {
                'mapper': [
                    {'mapper': '.input', 'target': '.details', 'literal': True},
                    {'mapper': '.label', 'target': '.label', 'update_mode': 'append'},
                ]
            }
        )
        overrides = {
            '__update_mode': 'merge',
            'details': 'append',
            '.details': 'replace',
            'extra': 'append',
        }
        original = deepcopy(overrides)

        assert mapper.build_mapper_spec(overrides) == {
            '__update_mode': 'merge',
            '.details': {'__update_mode': 'replace', '__literal': True},
            '.label': {'__update_mode': 'merge'},
            '.extra': {'__update_mode': 'append'},
        }
        assert overrides == original
        assert mapper.build_mapper_spec()['.label']['__update_mode'] == 'append'

    @pytest.mark.parametrize(
        'mode', [None, 'merge', {'steps': {'__update_mode': 'merge'}}]
    )
    def test_assign_json_quantity_as_is(self, mode):
        class Step(ArchiveSection):
            label = Quantity(type=str)
            label.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
                mapping=MapperAnnotation(mapper='.label')
            )
            details = Quantity(type=JSON)
            details.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
                mapping=MapperAnnotation(mapper='.details')
            )

        class Run(ArchiveSection):
            steps = SubSection(sub_section=Step, repeats=True)
            steps.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
                mapping=MapperAnnotation(mapper='steps')
            )

        Run.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
            mapping=MapperAnnotation(mapper='@')
        )
        target = MetainfoParser(data_object=Run())
        for payload in (
            {'n_scf_steps': 9, 'n_scf_steps_max': 50},
            {},
            {'__index': 7, '__literal': False, '.literal': [{'a.b': 1}]},
        ):
            expected = deepcopy(payload)
            source = ExampleParser(data={'steps': [{'details': payload}]})
            mapped = target.mapper.get_data(source.data, source)
            assert mapped['steps'][0]['.details'] == expected
            source.convert(target, update_mode=mode)
            assert target.data == {'steps': [{'details': expected}]}
            assert target.data_object.steps[0].details == expected
            assert payload == expected

        ExampleParser(data={'steps': [{'label': 'SCF'}]}).convert(target)
        assert target.data == {'steps': [{'label': 'SCF', 'details': expected}]}
        assert target.data_object.steps[0].details == expected

    def test_empty_subsection_with_private_cache(self):
        class Step(ArchiveSection):
            details = Quantity(type=JSON)

        class Run(ArchiveSection):
            steps = SubSection(sub_section=Step, repeats=True)

        cached_step = Step()
        cached_step._cache = {}
        archive = Run(steps=[cached_step])
        MetainfoParser(data_object=archive).from_dict({'steps': [{}, {'details': {}}]})

        assert archive.m_to_dict()['steps'] == [{'details': {}}]

    def test_convert_xml_to_archive(self, xml_parser, archive_parser):
        archive_parser.annotation_key = 'xml'
        archive_parser.data_object = ExampleSection(b=[BSection(v=np.eye(2))])

        xml_parser.convert(archive_parser, update_mode='append')
        archive = archive_parser.data_object
        assert len(archive.b) == 3
        assert archive.b[0].v[0][0] == 1.0
        assert archive.b[1].v[1][0] == 3.0
        assert archive.b[2].v[1][1] == 8.0
        assert archive.b[2].v2 == 'b'
        assert archive.b2.c.i == 1
        assert archive.b2.c.e == 'f4'
        assert archive.b2.c.g[1][2] == 8
        xml_parser.close()

    def test_convert_archive_to_xml(self, xml_parser, archive_parser):
        archive_parser.data_object = ExampleSection(b=[BSection(v=np.eye(2))])
        xml_parser.mapper = Mapper(
            mappers=[
                Mapper(
                    target=Data(path=Path(path='a')),
                    mappers=[
                        Mapper(
                            target=Data(path=Path(path='.b1')),
                            mappers=[
                                Transformer(
                                    function_args=[Path(path='.v')],
                                    target=Data(path=Path(path='.v')),
                                )
                            ],
                            source=Data(path=Path(path='b')),
                        )
                    ],
                )
            ],
        )
        xml_parser.filepath = None
        archive_parser.convert(xml_parser)
        assert xml_parser.data_object.findall('b1')[0].findall('v')[1].text == '0.0 1.0'
        xml_parser.close()

    def test_convert_hdf5_to_archive(self, hdf5_parser, archive_parser):
        archive_parser.annotation_key = 'hdf5'
        archive_parser.data_object = ExampleSection(b=[BSection(v=np.eye(2))])
        hdf5_parser.convert(archive_parser, update_mode='merge')
        archive = archive_parser.data_object
        assert archive.b[0].v[1][1] == 1.0
        assert archive.b[0].v2 == 'y'
        assert archive.b2.c.i == 6
        assert archive.b2.c.e == '2-1'
        assert archive.b2.c.g[1][3] == 9
        assert archive.b2.b.v[0][1] == 1
        hdf5_parser.close()

    def test_convert_text_to_archive(self, text_parser, archive_parser):
        archive_parser.annotation_key = 'text'
        archive_parser.data_object = ExampleSection(b=[BSection(v=np.eye(2))])
        text_parser.convert(archive_parser, update_mode='replace')
        archive = archive_parser.data_object
        assert len(archive.b) == 3
        assert archive.b[0].v2 == '5.3.2'
        assert archive.b[2].v3 == -7.14173545
        text_parser.close()

    def test_from_dict_polymorphic_subsections(self):
        """Test that from_dict resolves types per-item for polymorphic subsections."""
        from nomad.metainfo import MSection, Quantity, SubSection

        # Define base section and two concrete types
        class BaseItem(MSection):
            name = Quantity(type=str)

        class ItemTypeA(BaseItem):
            property_a = Quantity(type=str)

        class ItemTypeB(BaseItem):
            property_b = Quantity(type=str)

        class Container(MSection):
            items = SubSection(sub_section=BaseItem, repeats=True)

        # Create parser with Container
        parser = MetainfoParser()
        parser.data_object = Container()

        # Get qualified names from the section definitions
        type_a_qname = ItemTypeA.m_def.qualified_name()
        type_b_qname = ItemTypeB.m_def.qualified_name()

        # Test dict with heterogeneous list: both type A and type B items
        data = {
            'items': [
                {
                    'm_def': type_a_qname,
                    'name': 'first',
                    'property_a': 'value_a',
                },
                {'m_def': type_b_qname, 'name': 'second', 'property_b': 'value_b'},
            ]
        }

        # Call from_dict
        parser.from_dict(data)

        # Verify both items were created with correct types
        assert len(parser.data_object.items) == 2
        assert isinstance(parser.data_object.items[0], ItemTypeA)
        assert parser.data_object.items[0].name == 'first'
        assert parser.data_object.items[0].property_a == 'value_a'

        assert isinstance(parser.data_object.items[1], ItemTypeB)
        assert parser.data_object.items[1].name == 'second'
        assert parser.data_object.items[1].property_b == 'value_b'

        first, second = parser.data_object.items
        parser.from_dict(
            {
                'items': [
                    {'m_def': type_b_qname, 'property_b': 'replacement'},
                    {'property_b': 'updated'},
                ]
            }
        )
        replacement, updated = parser.data_object.items
        assert type(replacement) is ItemTypeB
        assert replacement.m_to_dict()['property_b'] == 'replacement'
        assert first.m_parent is None
        assert updated is second
        assert updated.m_def is ItemTypeB.m_def
        assert updated.property_b == 'updated'

    def test_polymorphic_mappers_sort_by_explicit_index(self):
        class Item(ArchiveSection):
            label = Quantity(type=str)

        class AtomicItem(Item):
            details = Quantity(type=JSON)

        class BeadItem(Item):
            pass

        class Container(ArchiveSection):
            items = SubSection(sub_section=Item, repeats=True)

        key = 'ordered_items'
        Container.m_def.m_annotations.setdefault(MAPPING_ANNOTATION_KEY, {})[key] = (
            MapperAnnotation(mapper='@')
        )
        Item.label.m_annotations.setdefault(MAPPING_ANNOTATION_KEY, {})[key] = (
            MapperAnnotation(mapper='.label')
        )
        AtomicItem.details.m_annotations.setdefault(MAPPING_ANNOTATION_KEY, {})[key] = (
            MapperAnnotation(mapper='.details')
        )
        AtomicItem.m_def.m_annotations.setdefault(MAPPING_ANNOTATION_KEY, {})[key] = (
            MapperAnnotation(mapper='atomic_items')
        )
        BeadItem.m_def.m_annotations.setdefault(MAPPING_ANNOTATION_KEY, {})[key] = (
            MapperAnnotation(mapper='bead_items')
        )

        target = MetainfoParser(data_object=Container(), annotation_key=key)
        source = ExampleParser(
            data={
                'atomic_items': [
                    {'__index': 1, 'label': 'atom1', 'details': {'.raw': 1}},
                    {'__index': 2, 'label': 'atom2'},
                ],
                'bead_items': [
                    {'__index': 0, 'label': 'bead'},
                    {'label': 'unindexed bead'},
                ],
            }
        )
        source.convert(target)

        assert [type(item) for item in target.data_object.items] == [
            BeadItem,
            AtomicItem,
            AtomicItem,
            BeadItem,
        ]
        assert [item.label for item in target.data_object.items] == [
            'bead',
            'atom1',
            'atom2',
            'unindexed bead',
        ]
        assert target.data_object.items[1].details == {'.raw': 1}
        assert all('__index' not in item for item in target.data['items'])
        assert source.data['bead_items'][0]['__index'] == 0
        assert source.data['atomic_items'][0]['__index'] == 1


class PolySettings(ArchiveSection):
    name = Quantity(type=str)


class PolyA(PolySettings):
    alpha = Quantity(type=float)


class PolyB(PolySettings):
    beta = Quantity(type=float)


class PolyC(PolySettings):
    gamma = Quantity(type=float)


class PolyRoot(ArchiveSection):
    settings = SubSection(sub_section=PolySettings, repeats=True)


PolyRoot.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = dict(
    k1=MapperAnnotation(mapper='@'), k2=MapperAnnotation(mapper='@')
)

POLY_SUBCLASSES = {'A': PolyA, 'B': PolyB, 'C': PolyC}
POLY_FIELD = {'A': 'alpha', 'B': 'beta', 'C': 'gamma'}
POLY_KEYS = ('k1', 'k2')
POLY_SOURCE = {'alpha': 1.0, 'beta': 2.0, 'gamma': 3.0}


class TestPolymorphicSubsectionResolution:
    """Regression tests for polymorphic sub-section resolution after the
    removal of the ``mapper_m_def`` slot read (the cross-parser poisoning:
    a slot stamped on the shared definition by one plugin redirected and
    was consumed by whichever parser built its mappers first).

    Properties under test, checked exhaustively over the small input space:
        ∀ layout, slot, order:  Isolated(k1) ∧ Isolated(k2) ∧ Unmutated(defs)
    """

    @staticmethod
    def apply_layout(layout: set) -> None:
        """(Re)write the fixture's annotations: entry (X, k) fully annotates
        subclass X (section + its quantity) under key k; all else bare."""
        for cls_name, cls in POLY_SUBCLASSES.items():
            cls.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = {
                k: MapperAnnotation(mapper='.@') for x, k in layout if x == cls_name
            }
            quantity = getattr(cls, POLY_FIELD[cls_name])
            quantity.m_annotations[MAPPING_ANNOTATION_KEY] = {
                k: MapperAnnotation(mapper=f'.{POLY_FIELD[cls_name]}')
                for x, k in layout
                if x == cls_name
            }

    @staticmethod
    def assert_key_resolution(key: str, layout: set) -> None:
        target = MetainfoParser(annotation_key=key, data_object=PolyRoot())
        ExampleParser(data=deepcopy(POLY_SOURCE)).convert(target)
        built = list(target.data_object.settings or [])
        expected = sorted(x for x, k in layout if k == key)
        assert sorted(type(s).__name__[-1] for s in built) == expected
        for section in built:
            field = POLY_FIELD[type(section).__name__[-1]]
            assert getattr(section, field) == POLY_SOURCE[field]

    def test_nested_polymorphic_subsection_with_same_name_as_root_field(self):
        class NestedRoot(PolyRoot):
            nested = SubSection(sub_section=PolyRoot)
            nested.m_annotations[MAPPING_ANNOTATION_KEY] = {
                'k1': MapperAnnotation(mapper='.nested')
            }

        NestedRoot.m_def.m_annotations[MAPPING_ANNOTATION_KEY] = {
            'k1': MapperAnnotation(mapper='@')
        }
        self.apply_layout({('A', 'k1')})
        archive = NestedRoot()
        ExampleParser(data={'alpha': 1.0, 'nested': {'alpha': 2.0}}).convert(
            MetainfoParser(data_object=archive, annotation_key='k1')
        )

        assert [item.alpha for item in archive.settings] == [1.0]
        assert [item.alpha for item in archive.nested.settings] == [2.0]

    def test_section_annotation_without_mapped_fields(self, monkeypatch):
        self.apply_layout({('A', 'k1'), ('B', 'k1')})
        monkeypatch.delitem(PolyB.beta.m_annotations[MAPPING_ANNOTATION_KEY], 'k1')

        self.assert_key_resolution('k1', {('A', 'k1')})

    def test_polymorphic_scan_resolves_per_key(self):
        """The m_def-to-subsection feature's intent without the slot: the
        inheriting-section scan picks exactly the subclasses annotated under
        the active key."""
        self.apply_layout({('A', 'k1'), ('B', 'k2')})
        PolyRoot.settings.more.pop('mapper_m_def', None)

        self.assert_key_resolution('k1', {('A', 'k1')})
        self.assert_key_resolution('k2', {('B', 'k2')})

    def test_legacy_slot_is_inert_and_unmutated(self):
        """A slot left by an un-migrated writer must not hijack a foreign
        key's resolution, and must survive the mapper build (the removed
        reader popped it, poisoning whichever parser built first)."""
        self.apply_layout({('A', 'k1'), ('B', 'k2')})
        slot_value = PolyA.m_def.qualified_name()
        PolyRoot.settings.more['mapper_m_def'] = slot_value
        try:
            self.assert_key_resolution('k2', {('B', 'k2')})
            assert PolyRoot.settings.more.get('mapper_m_def') == slot_value
            self.assert_key_resolution('k1', {('A', 'k1')})
            assert PolyRoot.settings.more.get('mapper_m_def') == slot_value
        finally:
            PolyRoot.settings.more.pop('mapper_m_def', None)

    @pytest.mark.parametrize(
        'layout',
        [
            frozenset(),
            frozenset({('A', 'k1')}),
            frozenset({('A', 'k1'), ('B', 'k2')}),
            frozenset({('A', 'k1'), ('B', 'k1'), ('C', 'k1')}),
            frozenset({('A', 'k1'), ('A', 'k2')}),
            frozenset({('A', 'k1'), ('B', 'k1'), ('A', 'k2'), ('C', 'k2')}),
        ],
        ids=['empty', 'single', 'disjoint', 'one-key', 'shared-class', 'mixed'],
    )
    @pytest.mark.parametrize('slot', [None, 'A', 'B', 'C'])
    @pytest.mark.parametrize('order', [('k1', 'k2'), ('k2', 'k1')])
    def test_annotation_layout_matrix(self, layout, slot, order):
        """Exhaustive: per-key isolation and definition non-mutation hold for
        every representative layout x slot value x key-convert order."""
        self.apply_layout(set(layout))
        if slot is None:
            PolyRoot.settings.more.pop('mapper_m_def', None)
        else:
            PolyRoot.settings.more['mapper_m_def'] = POLY_SUBCLASSES[
                slot
            ].m_def.qualified_name()
        try:
            snapshot = {
                name: (
                    deepcopy(cls.m_def.m_annotations.get(MAPPING_ANNOTATION_KEY)),
                    PolyRoot.settings.more.get('mapper_m_def'),
                )
                for name, cls in POLY_SUBCLASSES.items()
            }

            for key in order:
                self.assert_key_resolution(key, set(layout))

            for name, cls in POLY_SUBCLASSES.items():
                annotations, slot_before = snapshot[name]
                assert (
                    cls.m_def.m_annotations.get(MAPPING_ANNOTATION_KEY) == annotations
                )
                assert PolyRoot.settings.more.get('mapper_m_def') == slot_before
        finally:
            PolyRoot.settings.more.pop('mapper_m_def', None)
