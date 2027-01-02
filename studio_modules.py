"""Serve frontend/modules as native ES modules with content-addressed URLs.

A module's version covers its own code and everything it imports, so a page never mixes
two releases and an unchanged feature stays cached. That needs an import graph without
cycles; a cycle stops the build of the page (and its test) instead of reaching a learner.
"""
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import posixpath
import re
from typing import NamedTuple

MODULES = Path(__file__).resolve().parent / 'frontend' / 'modules'
# One import per line, by relative path, is all that the modules may use.
IMPORT = re.compile(r"""^((?:import|export)\b[^'"\n]*?)'(\.{1,2}/[\w./-]+\.mjs)';$""", re.M)
ANY_IMPORT = re.compile(r"""^\s*(?:import\b(?!\.meta)|export\b[^'"\n]*\bfrom\b)|\bimport\(\s*['"`]\.""", re.M)
# What the studio page may load by name, and the modules that are pages of their own.
# Everything else is reached only through one of these.
FEATURES = {'speaking': 'speaking/index'}
PAGES = {'question-editor': 'speaking/question-editor'}
ENTRIES = {**FEATURES, **PAGES}
VERSION = 16  # hex digits of the SHA-256 that a URL carries


def fingerprint(body: str):
    """Build one deterministic version for raw and gzip representations."""
    raw = body.encode('utf-8')
    return hashlib.sha256(raw).hexdigest(), raw, gzip.compress(raw, compresslevel=5, mtime=0)


class Module(NamedTuple):
    url: str
    asset: tuple
    needs: tuple  # every module it loads, directly or not, in loading order


def build_modules(root=MODULES):
    """Resolve, check and version every module below root."""
    built, open_names = {}, []

    def build(name):
        if name in built:
            return built[name]
        if name in open_names:
            raise ValueError('Cyclic module import: ' + ' -> '.join((*open_names, name)))
        path = (root / (name + '.mjs')).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError('Unknown module: ' + name)
        source, needs = path.read_text(encoding='utf-8'), []
        if len(IMPORT.findall(source)) != len(ANY_IMPORT.findall(source)):
            raise ValueError('Unsupported import in ' + name)
        open_names.append(name)

        def linked(match):
            target = build(posixpath.normpath(posixpath.join(posixpath.dirname(name), match[2])).removesuffix('.mjs'))
            needs.extend(need for need in (*target.needs, target.url) if need not in needs)
            return f"{match[1]}'{target.url}';"
        asset = fingerprint(IMPORT.sub(linked, source))
        open_names.pop()
        built[name] = Module(f'/studio-modules/{asset[0][:VERSION]}/{name}.mjs', asset, tuple(needs))
        return built[name]

    for path in sorted(root.rglob('*.mjs')):
        build(path.relative_to(root).as_posix().removesuffix('.mjs'))
    return built


modules = lru_cache(maxsize=1)(build_modules)


def module_url(entry):
    return modules()[ENTRIES[entry]].url


@lru_cache(maxsize=1)
def module_manifest():
    """What the page needs to load a feature: its entry first, then the files that entry imports."""
    built = modules()
    return json.dumps({entry: [built[name].url, *built[name].needs] for entry, name in FEATURES.items()},
                      separators=(',', ':'))


def module_asset(name, digest, attempt=''):
    """The files for one module. A browser may remember a failed address, so a retry asks for
    the same code under fresh addresses, all the way down."""
    module = modules().get(name)
    if module is None or module.asset[0][:VERSION] != digest:
        return None
    if not attempt:
        return module.asset
    source = module.asset[1].decode('utf-8')
    return fingerprint(re.sub(r"'(/studio-modules/[\w/-]+\.mjs)';", rf"'\1?retry={attempt}';", source))
