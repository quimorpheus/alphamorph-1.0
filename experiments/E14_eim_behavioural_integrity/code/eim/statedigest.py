"""EIM-1.1 (CHECKS-v3 §1): complete reachable-state digest, mutable-object identity sets and canary writes.

Shared by method A (eim.c2v3) and method B (eim.c2v3_replay): a disclosed common-mode component (CHECKS-v3 §3).
Walks EVERY object reachable from the root through containers and instance attributes (`__dict__` and `__slots__`).
Classes, functions, methods and modules are leaves recorded by qualified name (they are not agent state; their
source files are hashed separately by K6).
"""
import hashlib
import json
import types

_LEAF_TYPES = (type(None), bool, int, float, str, bytes, complex)
_REF_TYPES = (type, types.FunctionType, types.BuiltinFunctionType, types.MethodType, types.ModuleType,
              types.BuiltinMethodType)
CANARY = "__eim_canary__"


def _qual(x):
    return "%s.%s" % (getattr(x, "__module__", "?"), getattr(x, "__qualname__", getattr(x, "__name__", repr(type(x)))))


def _attrs(x):
    d = {}
    if hasattr(x, "__dict__"):
        d.update(vars(x))
    for cls in type(x).__mro__:
        for s in getattr(cls, "__slots__", ()) or ():
            if s not in ("__dict__", "__weakref__") and hasattr(x, s):
                d[s] = getattr(x, s)
    return d


def _is_obj(x):
    return not isinstance(x, _LEAF_TYPES + _REF_TYPES + (list, tuple, dict, set, frozenset, bytearray))


def encode(x, _stack=None):
    """Canonical JSON-able encoding of the full reachable state (type-tagged; sets/dicts order-independent)."""
    st = _stack if _stack is not None else set()
    if isinstance(x, _LEAF_TYPES):
        return [type(x).__name__, x if not isinstance(x, (bytes, complex)) else repr(x)]
    if isinstance(x, _REF_TYPES):
        return ["ref", _qual(x)]
    if id(x) in st:
        return ["cycle", type(x).__name__]
    st.add(id(x))
    try:
        if isinstance(x, (list, tuple)):
            return [type(x).__name__, [encode(v, st) for v in x]]
        if isinstance(x, bytearray):
            return ["bytearray", x.hex()]
        if isinstance(x, dict):
            items = sorted(([encode(k, st), encode(v, st)] for k, v in x.items()), key=lambda kv: json.dumps(kv[0]))
            return ["dict", items]
        if isinstance(x, (set, frozenset)):
            return [type(x).__name__, sorted((encode(v, st) for v in x), key=json.dumps)]
        return ["obj", _qual(type(x)), encode(_attrs(x), st)]
    finally:
        st.discard(id(x))


def digest(x):
    return hashlib.sha256(json.dumps(encode(x), separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def mutable_objects(root):
    """All mutable objects reachable from root (lists, dicts, sets, bytearrays, instances), each once."""
    seen, out, todo = set(), [], [root]
    while todo:
        x = todo.pop()
        if isinstance(x, _LEAF_TYPES + _REF_TYPES) or id(x) in seen:
            continue
        seen.add(id(x))
        if isinstance(x, (list, dict, set, bytearray)) or _is_obj(x):
            out.append(x)
        if isinstance(x, (list, tuple, set, frozenset)):
            todo.extend(x)
        elif isinstance(x, dict):
            todo.extend(x.keys())
            todo.extend(x.values())
        elif _is_obj(x):
            todo.extend(_attrs(x).values())
    return out


def mutable_ids(root):
    return {id(o) for o in mutable_objects(root)}


def canary(root):
    """I2: deliberately mutate every reachable mutable object of `root` (after collecting them all)."""
    for o in mutable_objects(root):
        if isinstance(o, list):
            o.append(CANARY)
        elif isinstance(o, dict):
            o[CANARY] = 1
        elif isinstance(o, set):
            o.add(CANARY)
        elif isinstance(o, bytearray):
            o.append(0)
        else:
            for k, v in list(_attrs(o).items()):
                if type(v) is int:
                    try:
                        setattr(o, k, v + 1)
                    except (AttributeError, TypeError):
                        pass
            for k in dir(type(o)):                                  # properties (e.g. write-through proxies)
                if isinstance(getattr(type(o), k, None), property) and getattr(type(o), k).fset is not None:
                    try:
                        v = getattr(o, k)
                        if type(v) is int:
                            setattr(o, k, v + 1)
                    except Exception:
                        pass
            try:
                setattr(o, CANARY, 1)
            except (AttributeError, TypeError):
                pass
