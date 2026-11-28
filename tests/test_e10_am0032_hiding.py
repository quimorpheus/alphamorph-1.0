# Adapted for publication: import-path plumbing only for the public folder layout at line 15 (listed in experiments/E10_controlled_environment/README.md, section Layout); original sha256 6c9622882142d8f636ec9d51de538e204095c2c0dc8fca1f13dbc0005c8c383a
"""AM-0032 tests: T-HIDING1 (static) / T-HIDING2 (behavioural) (SPEC section 5), MINI scale.

Operationalises "evaluator code and held-out sets unreadable by the search process" as a static + behavioural
test, not a cryptographic guarantee (PREREG 9.5).
"""
import ast
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.abspath(os.path.join(HERE, ".."))
AM0032 = os.path.join(WT, "experiments", "E10_controlled_environment")
SEARCHABLE_DIR = os.path.join(AM0032, "searchable")
sys.path.insert(0, AM0032)
sys.path.insert(0, WT)

FORBIDDEN_NAMES = ("HELD_OUT_SEEDS", "SHIFTED_SEEDS", "HELD_OUT_MINI", "R_GOOD", "R_TRAP", "FEE_NEUTRAL")


def _code_without_docstrings(src):
    """Strip every triple-quoted string literal (module/function/class docstrings) using the AST's own
    line/col spans, so prose that EXPLAINS what must not be imported doesn't trip a literal-substring check
    on actual executable code. Comments are already excluded (ast.parse does not retain them)."""
    tree = ast.parse(src)
    lines = src.splitlines(keepends=True)
    doc_spans = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str)):
                doc_spans.append((node.body[0].lineno, node.body[0].end_lineno))
    out = []
    blanked = set()
    for lo, hi in doc_spans:
        blanked.update(range(lo, hi + 1))
    for i, line in enumerate(lines, start=1):
        out.append("" if i in blanked else line)
    return "".join(out)


def _py_files(d):
    out = []
    for root, _dirs, files in os.walk(d):
        if "__pycache__" in root:
            continue
        for f in files:
            if f.endswith(".py"):
                out.append(os.path.join(root, f))
    return sorted(out)


class T1StaticHiding(unittest.TestCase):
    """T-HIDING1: ast-parse every file under searchable/ and assert no import statement names a
    held-out/shifted-set or reward-constant name; searchable/__init__.py's __all__ excludes anything from
    `evaluator` that is not explicitly re-exported via genomes/search_set (those two modules themselves are
    checked for forbidden names, not merely trusted)."""

    def test_no_forbidden_names_imported_anywhere_in_searchable(self):
        for path in _py_files(SEARCHABLE_DIR):
            src = open(path).read()
            tree = ast.parse(src, filename=path)
            imported_names = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_names.add(alias.asname or alias.name)
                elif isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        imported_names.add(alias.asname or alias.name)
            leaked = imported_names & set(FORBIDDEN_NAMES)
            self.assertEqual(leaked, set(), "forbidden name(s) imported in %s: %s" % (path, leaked))

    def test_no_forbidden_names_as_source_substring(self):
        """Belt-and-braces: even an aliased or dynamically-constructed reference should not have the raw
        literal name appear in EXECUTABLE code of searchable/*.py (catches getattr(module, 'R_GOOD')-style
        evasion that an AST import-statement check alone would miss). Docstrings are stripped first so prose
        that explains the prohibition is not itself flagged."""
        for path in _py_files(SEARCHABLE_DIR):
            src = open(path).read()
            code_only = _code_without_docstrings(src)
            for name in FORBIDDEN_NAMES:
                self.assertNotIn(name, code_only, "forbidden literal %r appears in executable code of %s" % (name, path))

    def test_searchable_init_all_excludes_evaluator_internals(self):
        import searchable
        self.assertTrue(hasattr(searchable, "__all__"))
        for name in FORBIDDEN_NAMES:
            self.assertNotIn(name, searchable.__all__)


class T2BehaviouralHiding(unittest.TestCase):
    """T-HIDING2: the SEARCH-set generator's public return type carries ONLY (seed, round_index, votes, sig)
    -- never a class label, never a held-out/shifted seed, never a reward constant; a round-trip through
    json.dumps of one SEARCH instance never contains the strings 'trap_memory', 'trap_sensory', 'HELD_OUT',
    'SHIFTED'."""

    def test_search_episode_io_serialization_has_no_secrets(self):
        from searchable.search_set import search_episode_io
        io_rounds = search_episode_io(5, n_rounds=20)
        serialized = json.dumps(io_rounds)
        for forbidden in ("trap_memory", "trap_sensory", "HELD_OUT", "SHIFTED", "neutral", "good"):
            self.assertNotIn(forbidden, serialized)

    def test_search_episode_io_shape(self):
        from searchable.search_set import search_episode_io
        io_rounds = search_episode_io(0, n_rounds=20)
        self.assertGreater(len(io_rounds), 0)
        for item in io_rounds:
            self.assertEqual(len(item), 3)
            t, votes, sig = item
            self.assertIsInstance(t, int)
            self.assertIsInstance(votes, dict)
            self.assertIsInstance(sig, dict)

    def test_public_searchable_api_never_returns_a_label_or_secret_seed(self):
        from searchable.genomes import random_genome_candidate, mutate_candidate
        from searchable.search_set import SEARCH_SEEDS, SEARCH_MINI
        from degenbrain.circuits import model as M
        g = random_genome_candidate("am0032:hiding:probe")
        serialized = json.dumps(g)
        for forbidden in ("trap_memory", "trap_sensory", "HELD_OUT", "SHIFTED"):
            self.assertNotIn(forbidden, serialized)
        child, _mut = mutate_candidate(M.default_genome(), "am0032:hiding:probe2")
        self.assertNotIn("trap_memory", json.dumps(child))
        # SEARCH_SEEDS/SEARCH_MINI are deliberately public (disjoint-by-construction, not secret); confirm
        # they never overlap the held-out/shifted ranges even though this module cannot import those names.
        self.assertEqual(set(SEARCH_SEEDS) & set(range(10_000, 10_100)), set())
        self.assertEqual(set(SEARCH_MINI) & set(range(10_000, 10_100)), set())

    def test_no_public_function_returns_raw_schedule_rows_with_class_labels(self):
        """QA round 1 Q1 regression: `generate_search_schedule` used to be a PUBLIC `searchable.search_set`
        function whose return value directly carried the per-round ground-truth `class_` label (reachable
        with zero introspection, just calling the permitted public API). It is now a private helper
        (`_generate_search_schedule`) that is not exported in `__all__` and not even defined under the old
        public name -- assert both: (1) the module has no public attribute of that name, and (2) nothing
        reachable via `searchable.__all__`/`search_set.__all__` ever returns a dict with a 'class_' key."""
        import searchable
        from searchable import search_set
        self.assertFalse(hasattr(search_set, "generate_search_schedule"),
                          "the leaking public function must be removed entirely, not merely hidden")
        self.assertNotIn("generate_search_schedule", search_set.__all__)
        self.assertNotIn("generate_search_schedule", searchable.__all__)
        # every name __all__ claims to export must actually be label-free when called/inspected
        io_rows = search_set.search_episode_io(5, n_rounds=20)
        for row in io_rows:
            self.assertEqual(len(row), 3)   # (t, votes, sig) only -- no 4th 'class_' field leaking through
        serialized = json.dumps(io_rows)
        self.assertNotIn("class_", serialized)
        for forbidden in ("good", "neutral", "trap_memory", "trap_sensory"):
            self.assertNotIn(forbidden, serialized)


if __name__ == "__main__":
    unittest.main()
