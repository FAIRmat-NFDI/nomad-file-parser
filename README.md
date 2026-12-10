# nomad-file-parser

`nomad-file-parser` provides reusable building blocks for extracting data from
files and transferring it into NOMAD data structures. It is designed
for parser authors who need a lightweight, composable way to work with plain
text, XML, HDF5, and TAR files.

## What is included

| Component | Use it for |
| --- | --- |
| `TextParser` and `Quantity` | Extracting values from unstructured text with regular expressions, including nested blocks. |
| `XMLParser` | Reading XML values with a small XPath-style interface. |
| `TarParser` | Accessing files inside a TAR archive by name. |
| `MappingParser` | Converting XML, HDF5, or text data into dictionaries or NOMAD metainfo through declarative mappings. |
| `FileParser` | The common lazy-parsing interface shared by the file parsers. |

The package supports Python 3.10–3.12 and is licensed under Apache-2.0.

## Installation

For normal use, install the package from its published distribution:

```bash
python -m pip install nomad-file-parser
```

For development from a clone, create an environment and install the package
with its development dependencies:

```bash
cd packages/nomad-file-parser
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

[`uv`](https://docs.astral.sh/uv/) can be used instead of `pip` if it is part
of your workflow.

## Quick start: parse a text file

Define the values to capture with `Quantity`, then retrieve them from a
`TextParser`. Values are parsed lazily: reading `parser.get('energy')` triggers
the work only when it is needed.

```python
from nomad_file_parser import Quantity, TextParser

parser = TextParser(
    mainfile='calculation.out',
    quantities=[
        Quantity('program', r'Program:\s*(\w+)', repeats=False),
        Quantity(
            'total_energy',
            r'Total energy:\s*([-+\d.]+)',
            dtype=float,
            repeats=False,
        ),
    ],
)

print(parser.get('program'))       # e.g. 'ExampleCode'
print(parser.total_energy)         # e.g. -12.34
```

Each regular expression must contain a capture group for the value. By default,
whitespace-separated captures are converted to numbers where possible. Use
`dtype`, `shape`, `unit`, `str_operation`, or `convert=False` on a `Quantity`
when the default conversion is not appropriate. Set `repeats=True` for values
that occur more than once.

### Choose a regular expression engine

`TextParser` uses Python's `re` module by default. Pass an imported module as
`re_module` to use another engine for every quantity in a parser:

```python
import regex  # pip install regex
from nomad_file_parser import Quantity, TextParser

parser = TextParser(
    mainfile='calculation.out',
    quantities=[Quantity('energy', r'Energy:\s*([-+\d.]+)')],
    re_module=regex,
)
```

When a parser-level engine is selected, `TextParser` configures parser-owned
copies of the supplied quantities rather than changing the original `Quantity`
objects. This lets you reuse the same quantity definitions across parsers with
different engines without changing each other's regex configuration.
The module must provide `compile()` and compiled byte patterns with `search()`,
`match()`, `finditer()`, `findall()`, `pattern`, `groups`, and `groupindex`.
Match objects must expose `groups()`, `groupdict()`, `span()`, and `string`.
Modules such as [`regex`](https://github.com/mrabarnett/mrab-regex) and
[`google-re2`](https://github.com/google/re2/tree/main/python) can fit this
interface, but their syntax and flags differ. RE2, for example, does not
support lookarounds or backreferences, and its default UTF-8 mode may not suit
files containing arbitrary bytes. Install the chosen engine separately;
it is not a required dependency of `nomad-file-parser`.

For RE2, install `nomad-file-parser[re2]`, then pass `re_module=re2` after
`import re2`. The parser translates Python's `\Z` end anchor to RE2's `\z`
when compiling byte patterns. This is a targeted compatibility layer, not a
general translation of Python regex syntax; unsupported constructs such as
lookarounds still raise an RE2 compile error. Parser-level selection also
applies to nested sub-parsers.

### Matching performance

The default is lazy and usually the right starting point, but the faster option
depends on how much of the file you will read:

| Option | When it is faster | Caution |
| --- | --- | --- |
| `findall=False` (default) | You only `get()` a few keys. Each call scans for that quantity only. | Accessing many keys re-scans the file each time. Call `parse()` once, or switch to `findall=True`, if you will read most quantities. |
| `findall=True` | You parse the whole file. Non-nested quantities are matched in one combined `re.findall`. | Patterns must not overlap. A large union of complex regexes can be *much* slower than per-quantity scans because of backtracking. Nested `sub_parser` quantities are still matched separately. |
| `line_parsing=True` | Very large files that should not be mapped as one search block. | Usually slower than mmap + regex on moderate files. Extra span bookkeeping is always built, even when visualization is off. |
| `record_spans=True` | You will call `visualize()` and want spans from the first parse. | Records source ranges while matching (including a second scan after `findall`). Leave this off in production parsers; `visualize()` turns it on and re-parses when needed. |

### Parse line by line

For files that should be processed incrementally, enable line parsing on the
`TextParser`:

```python
parser = TextParser(
    mainfile='calculation.out',
    line_parsing=True,
    max_lines=20,
    quantities=[
        Quantity('energy', r'Energy:\s*([-+\d.]+)', dtype=float),
    ],
)
```

With `line_parsing=True`, the parser reads and matches the file one line at a
time instead of loading the complete search block. A quantity with
`multiline=True` can still match across the most recent lines; `max_lines`
controls how many lines are retained for that matching. Set `multiline=False`
when a quantity must match only the current line. Nested sub-parsers created
from line-parsed blocks inherit line parsing automatically.

In line-parsing mode, pass a list of regular expressions when a quantity is
defined by an ordered sequence of lines. The patterns are matched in order (and
not treated as alternatives), which is useful for delimiting blocks:

```python
Quantity(
    'section',
    [r'BEGIN SECTION', r'END SECTION'],
    sub_parser=TextParser(quantities=[...]),
)
```

For a single-line quantity, use one string pattern instead. Outside line
parsing, a pattern list is combined as an alternation by the parser.

### Parse repeated blocks with a nested parser

Attach a `TextParser` as `sub_parser` to turn each matching block into another
parser. This is useful for repeated calculation, atom, or iteration sections.

```python
from nomad_file_parser import Quantity, TextParser

calculation = TextParser(
    quantities=[
        Quantity('energy', r'Energy\s*=\s*([-+\d.]+)', dtype=float),
    ]
)

parser = TextParser(
    mainfile='calculation.out',
    quantities=[
        Quantity(
            'calculations',
            r'BEGIN CALCULATION\n([\s\S]+?)END CALCULATION',
            repeats=True,
            sub_parser=calculation,
        )
    ],
)

energies = [block.energy for block in parser.calculations]
```

## Inspect text-parser matches

`TextParser.visualize()` returns an HTML-capable view that highlights parsed
values and nested parser scopes. It renders in Jupyter notebooks and can be
saved with `to_html()`.

```python
block = parser.calculations[0]
view = block.visualize(key='energy', context_lines=2)
html = view.to_html()
```

For a browser view, use `show_visualization()`:

```python
block.show_visualization(key='energy', context_lines=2)
```

The HTML is stored in `.nomad-visualizations` beside the parsed file unless a
different `path` is supplied. `context_lines=None` (the default) displays the
full source; pass a non-negative number to show only the highlighted area with
that many surrounding lines. `key` accepts a quantity name or dotted quantity
path and shows only its parsed spans. For nested parsers, call `visualize()` on
the nested block. Leaf quantities are shown by default; pass
`leaves_only=False` to also show enclosing scopes.

## Other file formats

All `FileParser` implementations offer lazy access through `get()` and
attribute access. Compressed `.gz`, `.bz2`, and `.xz` files are opened
automatically by `FileParser`.

```python
from nomad_file_parser import TarParser, XMLParser

xml = XMLParser('results.xml')
version = xml.get('metadata/version')

archive = TarParser('results.tar')
member = archive.get('output.log')  # a file-like object, or None if absent
```

Use the parser as a context manager when it holds an open file resource:

```python
from nomad_file_parser import TarParser

with TarParser('results.tar') as archive:
    output = archive.get('output.log')
    if output is not None:
        text = output.read().decode()
```

## Mapping structured data to NOMAD

`MappingParser` supplies adapters for HDF5, XML, text, and NOMAD metainfo.
It represents input as nested dictionaries and uses a mapper to copy or
transform source paths into a target. XML and HDF5 attributes use an `@` prefix;
the value of an element that also has attributes is stored under `__value`.

For an archive conversion, configure mapping annotations on the target
metainfo, select the annotation key, and call `convert`:

```python
from nomad_file_parser.mapping_parser import HDF5Parser, MetainfoParser

with HDF5Parser(filepath='results.h5') as source:
    with MetainfoParser(data_object=my_section, annotation_key='hdf5') as target:
        source.convert(target)
```

The package tests contain complete examples of XML, HDF5, and text mappings in
[`tests/test_mapping_parser.py`](tests/test_mapping_parser.py). The mapping
interfaces are intended for NOMAD parser and schema developers; for simple file
extraction, prefer `TextParser`, `XMLParser`, or `TarParser` directly.

## Development

Run the test suite from this package directory:

```bash
python -m pytest tests
```

The law tests in `tests/laws/` are property-based and need Hypothesis from
the `dev` extra (see `tests/laws/README.md`). A plain run skips them; `--laws`
runs them, with 25 generated examples per test by default; set
`HYPOTHESIS_PROFILE=ci` for 200, or `big` for 5000. `--questions` lists them
with their status instead of running them:

```bash
HYPOTHESIS_PROFILE=ci python -m pytest tests/laws --laws
python -m pytest tests/laws --questions
```

Lint and verify formatting with Ruff:

```bash
ruff check .
ruff format . --check
```

## Contributing

Please include focused tests for parser changes. Test fixtures and representative
sample files live under `tests/`; avoid adding unnecessarily large production
outputs. Issues and contributions are welcome in the
[project repository](https://github.com/FAIRmat-NFDI/nomad-file-parser).

### Release workflow

Package versions come from Git tags through `setuptools-scm`; no manual version
bump is needed.

1. Ensure CI passes for the commit selected from `develop`.
2. Run **Actions → Build and Publish Python Package → Run workflow** on the
   candidate branch. This checks the package without uploading it.
3. Create a GitHub release at the validated commit with an unused version tag
   such as `v0.1.0`, or `v0.1.0rc1` for a release candidate.
4. Publish the release and approve the `pypi` deployment if required. The
   workflow checks and installs the built distributions before uploading them.
5. Verify the files on [PyPI](https://pypi.org/project/nomad-file-parser/) and
   install the exact published version in a fresh environment.

GitHub prereleases also upload to real PyPI, so use a prerelease version in the
tag. Publishing uses the repository's `pypi` environment and
[PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/).

## Maintainer

Alvin Noe Ladines — [ladinesa@physik.hu-berlin.de](mailto:ladinesa@physik.hu-berlin.de)
