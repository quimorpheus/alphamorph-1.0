// PQR-4/2 checkpoint statement-log rules and RFC 9162 proof verification: second, independent implementation (Go std only).
// Ported from the specification (PQR-4 sec. 9.7 / 11) and checked for identical PASS / UNVERIFIED_CONSISTENCY / FAIL
// classification against the Python reference evoprov.verify_log (tests/test_public_verifier.py).
package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/sha3"
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"regexp"
	"sort"
	"strings"
)

const (
	evoSpec      = "PQR-4/2"
	evoTreeAlg   = "rfc9162-sha256"
	evoLeafFmt   = "AMPQR4/v1"
	evoRootKey   = "rfc9162_sha256"
	dsLeaf       = "AMPQR4/v1/leaf\x00"
	dsLeafCommit = "AMPQR4/v1/leaf-commit\x00"
	dsStmtLeaf   = "AMPQR4/v1/statement\x00"
	dsRowlog     = "AMPQR4/v1/rowlog-entry\x00"
)

// Python's re `$` also matches before one trailing newline; kept identical on purpose.
var (
	reLogID  = regexp.MustCompile(`^([a-z][a-z0-9_/]{0,63})#([1-9][0-9]{0,5})\n?$`)
	reEHex64 = regexp.MustCompile(`^[0-9a-f]{64}\n?$`)
	reHex128 = regexp.MustCompile(`^[0-9a-f]{128}\n?$`)
	reEDate  = regexp.MustCompile(`^[0-9]{4}-[0-9]{2}-[0-9]{2}\n?$`)
)

var (
	predKeys    = []string{"spec", "origin", "statement_seq", "prev", "epoch", "attestation_date", "attestor", "scope_of_assurance", "statement_log", "tree_alg", "leaf_format", "families", "closed_logs", "opened_logs", "software"}
	famReq      = []string{"log_id", "family", "mode", "kind", "status", "size", "root", "new_leaves", "first_seq", "last_seq", "consistency_from", "completeness", "source_ids", "head", "head_commit"}
	famOpt      = []string{"withheld", "leafstream_sha3_512", "withheld_observed", "withheld_authorisation", "salt_key_id"}
	closedKeys  = []string{"log_id", "final_size", "final_root", "reason", "successor", "predecessor_rows_carried", "authorisation"}
	closedOpt   = []string{"observed"}
	openedKeys  = []string{"log_id", "reason", "predecessor"}
	statuses    = map[string]bool{"normal": true, "withheld": true}
	completions = map[string]bool{"checked_against_independent_head_report": true, "unverified_no_independent_head_report": true, "not_applicable": true}
	modes       = map[string]byte{"public": 1, "salted": 2}
)

// ---------------------------------------------------------------- RFC 9162
func h256(parts ...[]byte) []byte {
	h := sha256.New()
	for _, p := range parts {
		h.Write(p)
	}
	return h.Sum(nil)
}

type mtree struct {
	levels [][][]byte
	size   int
}

func (t *mtree) append(leafInput []byte) {
	h := h256([]byte{0}, leafInput)
	if len(t.levels) == 0 {
		t.levels = append(t.levels, nil)
	}
	t.levels[0] = append(t.levels[0], h)
	t.size++
	idx, level := t.size-1, 0
	for idx&1 == 1 {
		left := t.levels[level][idx-1]
		h = h256([]byte{1}, left, h)
		level++
		idx >>= 1
		if len(t.levels) <= level {
			t.levels = append(t.levels, nil)
		}
		t.levels[level] = append(t.levels[level], h)
	}
}

func (t *mtree) subtree(lo, hi int) []byte {
	n := hi - lo
	if n&(n-1) == 0 && lo%n == 0 {
		l := 0
		for (1 << l) < n {
			l++
		}
		return t.levels[l][lo/n]
	}
	k := 1
	for k<<1 < n {
		k <<= 1
	}
	return h256([]byte{1}, t.subtree(lo, lo+k), t.subtree(lo+k, hi))
}

func (t *mtree) root() []byte {
	if t.size == 0 {
		return h256()
	}
	return t.subtree(0, t.size)
}

func verifyInclusion(leaf []byte, index, size int64, path [][]byte, root []byte) bool {
	if index < 0 || index >= size || len(leaf) != 32 || len(root) != 32 {
		return false
	}
	for _, p := range path {
		if len(p) != 32 {
			return false
		}
	}
	fn, sn, r := index, size-1, leaf
	for _, p := range path {
		if sn == 0 {
			return false
		}
		if fn&1 == 1 || fn == sn {
			r = h256([]byte{1}, p, r)
			if fn&1 == 0 {
				for fn&1 == 0 && fn != 0 {
					fn >>= 1
					sn >>= 1
				}
			}
		} else {
			r = h256([]byte{1}, r, p)
		}
		fn >>= 1
		sn >>= 1
	}
	return sn == 0 && bytes.Equal(r, root)
}

func verifyConsistency(first, second int64, firstHash, secondHash []byte, path [][]byte) bool {
	if first < 0 || second < first || len(firstHash) != 32 || len(secondHash) != 32 {
		return false
	}
	for _, p := range path {
		if len(p) != 32 {
			return false
		}
	}
	if first == second {
		return len(path) == 0 && bytes.Equal(firstHash, secondHash)
	}
	if first == 0 {
		return len(path) == 0 && bytes.Equal(firstHash, h256())
	}
	if len(path) == 0 {
		return false
	}
	p := append([][]byte{}, path...)
	if first&(first-1) == 0 {
		p = append([][]byte{firstHash}, p...)
	}
	fn, sn := first-1, second-1
	for fn&1 == 1 {
		fn >>= 1
		sn >>= 1
	}
	fr, sr := p[0], p[0]
	for _, c := range p[1:] {
		if sn == 0 {
			return false
		}
		if fn&1 == 1 || fn == sn {
			fr = h256([]byte{1}, c, fr)
			sr = h256([]byte{1}, c, sr)
			if fn&1 == 0 {
				for fn&1 == 0 && fn != 0 {
					fn >>= 1
					sn >>= 1
				}
			}
		} else {
			sr = h256([]byte{1}, sr, c)
		}
		fn >>= 1
		sn >>= 1
	}
	return bytes.Equal(fr, firstHash) && bytes.Equal(sr, secondHash) && sn == 0
}

// ---------------------------------------------------------------- Python value semantics (kept identical on purpose)
// pyEq is Python ==: bool is an int (True == 1), objects compare by key set and values, lists element-wise.
func pyNum(v any) (int64, bool) {
	switch x := v.(type) {
	case int64:
		return x, true
	case bool:
		if x {
			return 1, true
		}
		return 0, true
	}
	return 0, false
}

func pyEq(a, b any) bool {
	if x, ok := pyNum(a); ok {
		y, ok2 := pyNum(b)
		return ok2 && x == y
	}
	switch x := a.(type) {
	case nil:
		return b == nil
	case string:
		y, ok := b.(string)
		return ok && x == y
	case bigNum:
		y, ok := b.(bigNum)
		return ok && x == y
	case []any:
		y, ok := b.([]any)
		if !ok || len(x) != len(y) {
			return false
		}
		for i := range x {
			if !pyEq(x[i], y[i]) {
				return false
			}
		}
		return true
	case *Obj:
		y, ok := b.(*Obj)
		if !ok || x == nil || y == nil || len(x.M) != len(y.M) {
			return false
		}
		for k, v := range x.M {
			w, ok := y.M[k]
			if !ok || !pyEq(v, w) {
				return false
			}
		}
		return true
	}
	return false
}

func isNat(v any) bool { n, ok := v.(int64); return ok && n >= 0 } // evoprov._is_int

// strictEq is evoprov._eq: structural equality in which a JSON boolean never equals a number (strict integers: statement_seq,
// prev, statement_log, closure final_size, first_seq/last_seq and the subject list are compared type-strictly).
func strictEq(a, b any) bool {
	switch x := a.(type) {
	case bool:
		y, ok := b.(bool)
		return ok && x == y
	case []any:
		y, ok := b.([]any)
		if !ok || len(x) != len(y) {
			return false
		}
		for i := range x {
			if !strictEq(x[i], y[i]) {
				return false
			}
		}
		return true
	case *Obj:
		y, ok := b.(*Obj)
		if !ok || x == nil || y == nil || len(x.M) != len(y.M) {
			return false
		}
		for k, v := range x.M {
			w, ok := y.M[k]
			if !ok || !strictEq(v, w) {
				return false
			}
		}
		return true
	}
	if _, ok := b.(bool); ok {
		return false
	}
	return pyEq(a, b)
}

// hashable reports whether Python could use v as a dict/set key (str, int, bool, None); hkey is its key (True == 1).
func hkey(v any) (string, bool) {
	switch x := v.(type) {
	case nil:
		return "n:", true
	case string:
		return "s:" + x, true
	case int64, bool:
		n, _ := pyNum(x)
		return fmt.Sprintf("i:%d", n), true
	}
	return "", false
}

func setEq(o *Obj, want []string) bool {
	if len(o.M) != len(want) {
		return false
	}
	for _, k := range want {
		if _, ok := o.M[k]; !ok {
			return false
		}
	}
	return true
}

func subsetBetween(o *Obj, req, opt []string) bool {
	allowed := map[string]bool{}
	for _, k := range req {
		if _, ok := o.M[k]; !ok {
			return false
		}
		allowed[k] = true
	}
	for _, k := range opt {
		allowed[k] = true
	}
	for k := range o.M {
		if !allowed[k] {
			return false
		}
	}
	return true
}

func fromHexPy(s string) ([]byte, bool) {
	b, err := hex.DecodeString(strings.TrimRight(s, " \t\n\r\v\f"))
	return b, err == nil
}

func sha3hex(b []byte) string { h := sha3.Sum512(b); return hex.EncodeToString(h[:]) }

func digestsOf(p []byte) (string, string) {
	return sha256hex(p), sha3hex(p)
}

// ---------------------------------------------------------------- statement log verification
type evoPolicy struct {
	Origin    string
	Families  map[string][2]string // family -> {mode, kind}
	KeysetIDs map[string]bool      // nil: any
}

type logProblem struct {
	I    int
	Code string
}

type unverified struct {
	I      int
	Log    string
	S1, S2 int64
}

type logResult struct {
	Status     string
	Problems   []logProblem
	Unverified []unverified
}

type logEntry struct {
	size int64
	root string
}

// parseEvo mirrors evoprov.parse for a payload that already passed the PQR-3 AMC-JSON canonical check: ASCII only.
func parseEvo(p []byte) (*Obj, bool) {
	for _, c := range p {
		if c >= 0x80 {
			return nil, false
		}
	}
	v, f := parseCanonical(p, "E_MALFORMED_PAYLOAD")
	if f != nil {
		return nil, false
	}
	o, ok := obj(v)
	if !ok {
		return nil, false
	}
	t, _ := fstr(o, "_type")
	pt, _ := fstr(o, "predicateType")
	return o, t == StatementV1 && pt == PredCheckpoint
}

// VerifyLog: strict statement-log verification (signatures verified beforehand). proofs: statement index -> log_id ->
// consistency path (hex). Status PASS | UNVERIFIED_CONSISTENCY | FAIL.
func VerifyLog(payloads [][]byte, proofs map[int]map[string][]string, pol *evoPolicy) *logResult {
	res := &logResult{}
	bad := func(i int, code string) { res.Problems = append(res.Problems, logProblem{i, code}) }
	t := &mtree{}
	last := map[string]logEntry{}
	active, closed, ever := map[string]bool{}, map[string]bool{}, map[string]bool{}
	famInst := map[string]map[string]bool{}
	var prevEpoch *int64
	var prevPayload []byte
	emptyRoot := hex.EncodeToString(h256())
	for i, p := range payloads {
		stmt, ok := parseEvo(p)
		if !ok {
			bad(i, "malformed")
			break
		}
		if !setEq(stmt, []string{"_type", "subject", "predicateType", "predicate"}) {
			bad(i, "schema_statement_keys")
			break
		}
		st, ok := fobj(stmt, "predicate")
		if !ok || !setEq(st, predKeys) {
			bad(i, "schema_predicate_keys")
			break
		}
		origin := st.M["origin"]
		if s, ok := origin.(string); !ok || s != pol.Origin {
			bad(i, "origin_not_pinned")
		}
		if !pyEq(st.M["spec"], evoSpec) || !pyEq(st.M["tree_alg"], evoTreeAlg) || !pyEq(st.M["leaf_format"], evoLeafFmt) {
			bad(i, "schema_constants")
		}
		if !pyEq(st.M["scope_of_assurance"], Scope) {
			bad(i, "scope_of_assurance")
		}
		if s, ok := st.M["attestation_date"].(string); !ok || !reEDate.MatchString(s) {
			bad(i, "attestation_date")
		}
		att, ok := st.M["attestor"].(*Obj)
		if !ok || !setEq(att, []string{"keyset_id"}) {
			bad(i, "attestor_keyset_id")
		} else if ks, ok := att.M["keyset_id"].(string); !ok {
			bad(i, "attestor_keyset_id")
		} else if pol.KeysetIDs != nil && !pol.KeysetIDs[ks] {
			bad(i, "keyset_not_pinned")
		}
		if !strictEq(st.M["statement_seq"], int64(i)) {
			bad(i, "statement_seq")
		}
		if prevPayload == nil {
			if st.M["prev"] != nil {
				bad(i, "prev_on_genesis")
			}
		} else {
			s2, s3 := digestsOf(prevPayload)
			want := &Obj{M: map[string]any{"statement_seq": int64(i - 1), "sha256": s2, "sha3_512": s3}}
			if !strictEq(st.M["prev"], want) {
				bad(i, "prev_digest")
			}
		}
		if !strictEq(st.M["statement_log"], &Obj{M: map[string]any{"size": int64(t.size), "root": hex.EncodeToString(t.root())}}) {
			bad(i, "statement_log_root")
		}
		ep, ok := st.M["epoch"].(*Obj)
		var epID int64
		var epKind string
		if ok {
			id, _ := ep.Get("id")
			epID, _ = id.(int64)
			k, _ := ep.Get("kind")
			epKind, _ = k.(string)
			if !isNat(id) {
				ok = false
			}
			if epKind != "normal" && epKind != "gap" {
				ok = false
			}
		}
		if !ok {
			bad(i, "schema_epoch")
			break
		}
		if prevEpoch != nil && epID != *prevEpoch+1 {
			bad(i, "epoch_not_contiguous")
		}
		pe := epID
		prevEpoch = &pe
		fams, ok1 := st.M["families"].([]any)
		cls, ok2 := st.M["closed_logs"].([]any)
		ops, ok3 := st.M["opened_logs"].([]any)
		if !ok1 || !ok2 || !ok3 {
			bad(i, "schema_lists")
			break
		}
		if epKind == "gap" {
			gr, _ := ep.Get("gap_reason")
			if _, s := gr.(string); len(fams) > 0 || len(cls) > 0 || len(ops) > 0 || !s {
				bad(i, "gap_with_data")
			}
		}
		// ids: family log ids (None for non-objects); duplicates under Python hashing; unhashable -> FAIL
		var ids []any
		idSeen := map[string]bool{}
		for _, f := range fams {
			var id any
			if fo, ok := f.(*Obj); ok {
				id = fo.M["log_id"]
			}
			ids = append(ids, id)
			k, h := hkey(id)
			if !h {
				bad(i, "unhashable_family_log_id")
				continue
			}
			if idSeen[k] {
				bad(i, "duplicate_family")
			}
			idSeen[k] = true
		}
		inIDs := func(v any) bool {
			for _, x := range ids {
				if pyEq(x, v) {
					return true
				}
			}
			return false
		}
		openedNow := map[string]*Obj{}
		var openedOrder []string
		for _, ov := range ops {
			o, ok := ov.(*Obj)
			if !ok || !setEq(o, openedKeys) {
				bad(i, "schema_opened")
				continue
			}
			lid, ok := o.M["log_id"].(string)
			if !ok {
				bad(i, "schema_opened")
				continue
			}
			if ever[lid] {
				bad(i, "reused_log_id")
			}
			if r, _ := o.M["reason"].(string); r != "first_seen" && r != "declared_regenesis" {
				bad(i, "schema_opened_reason")
			}
			if _, seen := openedNow[lid]; !seen {
				openedOrder = append(openedOrder, lid)
			}
			openedNow[lid] = o
		}
		closedNow := map[string]*Obj{}
		for _, cv := range cls {
			c, ok := cv.(*Obj)
			if !ok || !subsetBetween(c, closedKeys, closedOpt) {
				bad(i, "schema_closed")
				continue
			}
			lid, isStr := c.M["log_id"].(string)
			if !isStr {
				bad(i, "close_of_inactive_log") // non-string ids are never active (unhashable ones abort in Python)
				continue
			}
			if !active[lid] {
				bad(i, "close_of_inactive_log")
			}
			prev, ok := last[lid]
			if !ok {
				prev = logEntry{0, emptyRoot}
			}
			if !strictEq(c.M["final_size"], prev.size) || !strictEq(c.M["final_root"], prev.root) {
				bad(i, "closure_not_bound_to_last_checkpoint")
			}
			if b, ok := c.M["predecessor_rows_carried"].(bool); !ok || b {
				bad(i, "closure_carries_rows")
			}
			if inIDs(lid) {
				bad(i, "closed_log_in_families")
			}
			if s := c.M["successor"]; s != nil {
				ss, sok := s.(string)
				o := openedNow[ss]
				if !sok || o == nil || !pyEq(o.M["reason"], "declared_regenesis") || !pyEq(o.M["predecessor"], lid) {
					bad(i, "successor_not_declared")
				}
				if sok && (ever[ss] || ss == lid) {
					bad(i, "reused_log_id")
				}
			}
			closedNow[lid] = c
		}
		for _, lid := range openedOrder {
			o := openedNow[lid]
			fam := ""
			if m := reLogID.FindStringSubmatch(lid); m != nil {
				fam = m[1]
			}
			reason, _ := o.M["reason"].(string)
			if reason == "first_seen" && len(famInst[fam]) > 0 {
				bad(i, "first_seen_but_family_had_instances")
			}
			if reason == "declared_regenesis" {
				pred, ps := o.M["predecessor"].(string)
				c := closedNow[pred]
				if !ps || c == nil || !pyEq(c.M["successor"], lid) {
					bad(i, "regenesis_without_closure")
				}
			}
			if !inIDs(lid) && epKind == "normal" {
				bad(i, "opened_log_not_reported")
			}
		}
		// subjects must equal the families' roots (or the statement log when every log is empty)
		var exp []any
		for _, fv := range fams {
			f, ok := fv.(*Obj)
			if !ok {
				continue
			}
			size, ok := f.M["size"].(int64)
			if !ok || size <= 0 {
				continue
			}
			exp = append(exp, &Obj{M: map[string]any{"name": fmt.Sprintf("%s/%s@%d", pyStr(origin), pyStr(f.M["log_id"]), size),
				"digest": &Obj{M: map[string]any{evoRootKey: f.M["root"]}}}})
		}
		if len(exp) == 0 {
			exp = []any{&Obj{M: map[string]any{"name": fmt.Sprintf("%s/statement-log@%d", pyStr(origin), t.size),
				"digest": &Obj{M: map[string]any{evoRootKey: hex.EncodeToString(t.root())}}}}}
		}
		if !strictEq(stmt.M["subject"], exp) {
			bad(i, "subjects_do_not_match_families")
		}
		reported := map[string]bool{}
		var reportedOrder []string
		for _, fv := range fams {
			f, ok := fv.(*Obj)
			if !ok || !subsetBetween(f, famReq, famOpt) {
				bad(i, "schema_family")
				continue
			}
			lid, lidStr := f.M["log_id"].(string)
			var m []string
			if lidStr {
				m = reLogID.FindStringSubmatch(lid)
			}
			famName, famStr := f.M["family"].(string)
			pf, polOK := pol.Families[famName]
			if m == nil || !famStr || m[1] != famName || !polOK {
				bad(i, "family_not_in_policy")
				continue
			}
			if !pyEq(f.M["mode"], pf[0]) || !pyEq(f.M["kind"], pf[1]) {
				bad(i, "mode_or_kind_not_pinned")
			}
			if closed[lid] || closedNow[lid] != nil {
				bad(i, "closed_log_reused")
			}
			if _, op := openedNow[lid]; !ever[lid] && !op {
				bad(i, "undeclared_new_log")
			}
			stv, sok := f.M["status"].(string)
			cpv, cok := f.M["completeness"].(string)
			if !sok || !statuses[stv] || !cok || !completions[cpv] {
				bad(i, "schema_family_enums")
			}
			rootS, rok := f.M["root"].(string)
			if !isNat(f.M["size"]) || !isNat(f.M["new_leaves"]) || !isNat(f.M["consistency_from"]) || !rok || !reEHex64.MatchString(rootS) {
				bad(i, "schema_family_types")
				continue
			}
			prev, seen := last[lid]
			psize := int64(0)
			if seen {
				psize = prev.size
			}
			n, nw, cf := f.M["size"].(int64), f.M["new_leaves"].(int64), f.M["consistency_from"].(int64)
			if cf != psize {
				bad(i, "consistency_from")
			}
			if n < psize {
				bad(i, "size_decreased")
			}
			if nw != n-cf {
				bad(i, "range_new_leaves")
			}
			if n > psize {
				if !strictEq(f.M["first_seq"], psize) || !strictEq(f.M["last_seq"], n-1) {
					bad(i, "range_first_last_seq")
				}
			} else if f.M["first_seq"] != nil || f.M["last_seq"] != nil {
				bad(i, "range_first_last_seq")
			}
			if n == 0 && rootS != emptyRoot {
				bad(i, "empty_root")
			}
			if stv == "withheld" {
				_, hasW := f.M["withheld"]
				if n != psize || (psize != 0 && rootS != prev.root) || !hasW {
					bad(i, "withheld_changed_log")
				}
			}
			if psize != 0 && n == psize && rootS != prev.root {
				bad(i, "root_changed_same_size")
			}
			if psize != 0 && n > psize {
				pr, has := proofs[i][lid]
				if proofs == nil || !has {
					res.Unverified = append(res.Unverified, unverified{i, lid, psize, n})
				} else {
					r1, ok1 := fromHexPy(prev.root)
					r2, ok2 := fromHexPy(rootS)
					var path [][]byte
					okp := ok1 && ok2
					for _, x := range pr {
						b, ok := fromHexPy(x)
						okp = okp && ok
						path = append(path, b)
					}
					if !okp || !verifyConsistency(psize, n, r1, r2, path) {
						bad(i, "invalid_consistency_proof")
					}
				}
			}
			if ls, has := f.M["leafstream_sha3_512"]; has {
				if s, ok := ls.(string); !ok || !reHex128.MatchString(s) {
					bad(i, "schema_leafstream")
				}
			}
			last[lid] = logEntry{n, rootS}
			if !reported[lid] {
				reportedOrder = append(reportedOrder, lid)
			}
			reported[lid] = true
		}
		if epKind == "normal" {
			var missing []string
			for lid := range active {
				if !reported[lid] && closedNow[lid] == nil {
					missing = append(missing, lid)
				}
			}
			sort.Strings(missing)
			for range missing {
				bad(i, "active_log_not_accounted")
			}
		}
		for lid := range closedNow {
			closed[lid] = true
			delete(active, lid)
		}
		for _, lid := range reportedOrder {
			active[lid] = true
			ever[lid] = true
			m := reLogID.FindStringSubmatch(lid)
			if famInst[m[1]] == nil {
				famInst[m[1]] = map[string]bool{}
			}
			famInst[m[1]][lid] = true
		}
		for lid := range openedNow {
			ever[lid] = true
		}
		t.append(append([]byte(dsStmtLeaf), p...))
		prevPayload = p
	}
	switch {
	case len(res.Problems) > 0:
		res.Status = "FAIL"
	case len(res.Unverified) > 0:
		res.Status = "UNVERIFIED_CONSISTENCY"
	default:
		res.Status = "PASS"
	}
	return res
}

// pyStr formats like Python "%s" for the JSON value types that can reach a subject name.
func pyStr(v any) string {
	switch x := v.(type) {
	case string:
		return x
	case int64:
		return fmt.Sprintf("%d", x)
	case bool:
		if x {
			return "True"
		}
		return "False"
	case nil:
		return "None"
	}
	return fmt.Sprintf("<%T>", v) // never equal to a policy-pinned origin / valid log id
}

func statementLogRoot(payloads [][]byte) (int, string) {
	t := &mtree{}
	for _, p := range payloads {
		t.append(append([]byte(dsStmtLeaf), p...))
	}
	return t.size, hex.EncodeToString(t.root())
}

// ---------------------------------------------------------------- leaf opening (disclosure)
type opening struct {
	LogID   string
	Seq     int64
	Size    int64
	RowHash string
	Salt    *string
	Proof   []string
	Row     *Obj
}

func lp(b []byte) []byte {
	out := make([]byte, 2, 2+len(b))
	binary.BigEndian.PutUint16(out, uint16(len(b)))
	return append(out, b...)
}

func u64(n uint64) []byte {
	b := make([]byte, 8)
	binary.BigEndian.PutUint64(b, n)
	return b
}

func asciiOnly(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] >= 0x80 {
			return false
		}
	}
	return true
}

// verifyDisclosure mirrors evoprov.verify_disclosure (with the CLI's validated opening).
func verifyDisclosure(o *opening, stmt *Obj) bool {
	st, _ := fobj(stmt, "predicate")
	fl, _ := flist(st, "families")
	var fam *Obj
	n := 0
	for _, fv := range fl {
		if f, ok := fv.(*Obj); ok && pyEq(f.M["log_id"], o.LogID) {
			fam = f
			n++
		}
	}
	if n != 1 || !pyEq(fam.M["size"], o.Size) {
		return false
	}
	if s, ok := fam.M["status"]; ok && !pyEq(s, "normal") {
		return false
	}
	kind, _ := fam.M["kind"].(string)
	if o.Row != nil {
		if kind == "chain" {
			prev, _ := o.Row.M["prev"].(string)
			body, _ := o.Row.M["body"].(string)
			if sha256hex([]byte(prev+body)) != o.RowHash {
				return false
			}
		}
		if kind == "rowlog" {
			sid, _ := o.Row.M["source_id"].(int64)
			rs, _ := o.Row.M["row_sha"].(string)
			raw, _ := hex.DecodeString(rs)
			if sha256hex(append(append([]byte(dsRowlog), u64(uint64(sid))...), raw...)) != o.RowHash {
				return false
			}
		}
	}
	mode, _ := fam.M["mode"].(string)
	mb, ok := modes[mode]
	if !ok || !asciiOnly(o.LogID) || len(o.LogID) > 0xFFFF {
		return false
	}
	raw, _ := hex.DecodeString(o.RowHash)
	commit := raw
	if mode == "salted" {
		if o.Salt == nil {
			return false
		}
		salt, _ := hex.DecodeString(*o.Salt)
		if len(salt) != 32 {
			return false
		}
		commit = h256([]byte(dsLeafCommit), salt, raw)
	}
	li := append([]byte(dsLeaf), 1)
	li = append(li, lp([]byte(o.LogID))...)
	li = append(li, u64(uint64(o.Seq))...)
	li = append(li, mb, byte(len(commit)))
	li = append(li, commit...)
	var path [][]byte
	for _, x := range o.Proof {
		b, _ := hex.DecodeString(x)
		path = append(path, b)
	}
	rootS, _ := fam.M["root"].(string)
	root, ok := fromHexPy(rootS)
	if !ok {
		return false
	}
	return verifyInclusion(h256([]byte{0}, li), o.Seq, o.Size, path, root)
}
