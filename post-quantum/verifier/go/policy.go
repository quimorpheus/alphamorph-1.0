// PQR-3 policy v2 / PQR-2 trust model v2: second, independent implementation (Go standard library + CIRCL for SLH-DSA).
// It must agree with python/pqr_verify.py on every conformance vector (status and code).
package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/mldsa"
	"crypto/sha256"
	"crypto/sha3"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"

	"github.com/cloudflare/circl/sign/slhdsa"
)

const (
	Version         = "pqr-verify-go/2.2"
	PTIntoto        = "application/vnd.in-toto+json"
	PTTrust         = "application/vnd.alphamorph.trust.v1+json"
	StatementV1     = "https://in-toto.io/Statement/v1"
	PredRelease     = "urn:alphamorph:attestation:release:v1"
	PredLedger      = "urn:alphamorph:attestation:release-ledger:v1"
	PredPaper       = "urn:alphamorph:attestation:paper:v1" // separately published paper / reproduction package (PQR-3 sec. 10.4)
	PredCheckpoint  = "urn:alphamorph:attestation:evolution-checkpoint:v1"
	DeclarationKind = "discontinuity-declaration" // PQR-4 discontinuity declaration (checkpoint predicate, predicate.kind)
	TDelegation     = "urn:alphamorph:trust:delegation:v1"
	TRevocations    = "urn:alphamorph:trust:revocations:v1"
	TSeal           = "urn:alphamorph:trust:seal:v1"
	TTransition     = "urn:alphamorph:trust:root-transition:v1"
	TRootRevoc      = "urn:alphamorph:trust:root-revocation:v1"
	TKeyset         = "urn:alphamorph:keyset:v1"
	Scope           = "A valid attestation proves that a trusted key asserted specific data. It does not establish scientific validity, correct experimental execution or profitability."
	LedgerNotice    = "This statement was created and signed on attestation_date. No cryptographic signature existed for any listed release when it was originally published: all listed releases were published with annotated, unsigned git tags and unsigned hash manifests. The signature endorses the listed published identifiers from attestation_date onward. It is not evidence that any identifier existed before attestation_date; evidence of earlier existence is the operator-controlled replicated copies (Twigpine, Hugging Face) and any separately retained third-party evidence."
	ED              = "ed25519"
	ML              = "ml-dsa-65"
	SLH             = "slh-dsa-sha2-256s"
)

var (
	day            = 24 * time.Hour
	roleCeiling    = map[string]map[string]bool{"release": {PredRelease: true, PredLedger: true, PredPaper: true}, "operational": {PredCheckpoint: true}}
	roleMaxLife    = map[string]time.Duration{"release": 762 * day, "operational": 101 * day}
	revMaxLife     = 125 * day
	skew           = 5 * time.Minute
	digestLen      = map[string]int{"sha256": 64, "sha3_512": 128, "rfc9162_sha256": 64}
	revReasons     = map[string]bool{"compromise": true, "superseded": true, "retired": true}
	rootRevReasons = map[string]bool{"compromise": true, "loss": true, "retired": true}
	reKeyid        = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	reHex64        = regexp.MustCompile(`^[0-9a-f]{64}$`)
	reTag          = regexp.MustCompile(`^r(0|[1-9][0-9]{0,5})(\.[1-9][0-9]{0,5})?$`) // rN or point release rN.M
	reGit          = regexp.MustCompile(`^[0-9a-f]{40}$`)
	reUTC          = regexp.MustCompile(`^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$`)
	reDate         = regexp.MustCompile(`^[0-9]{4}-[0-9]{2}-[0-9]{2}$`)
	reDOI          = regexp.MustCompile(`^10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+$`) // DOI name (registrant prefix / suffix)
	reB64          = regexp.MustCompile(`^[A-Za-z0-9+/\-_]*={0,2}$`)
	oids           = map[string]string{"\x2b\x65\x70": ED, "\x60\x86\x48\x01\x65\x03\x04\x03\x12": ML, "\x60\x86\x48\x01\x65\x03\x04\x03\x18": SLH}
	rawLen         = map[string]int{ED: 32, ML: 1952, SLH: 64}
)

// Fail is a policy failure with a stable code.
// state, if set, is the authenticated trust state learned before the failure; the caller persists it.
type Fail struct {
	Code, Detail string
	state        *State
}

func (f *Fail) Error() string { return f.Code + ": " + f.Detail }
func fail(code, f string, a ...any) *Fail {
	return &Fail{Code: code, Detail: fmt.Sprintf(f, a...)}
}

// ---------------------------------------------------------------- small accessors
func obj(v any) (*Obj, bool) { o, ok := v.(*Obj); return o, ok && o != nil }
func field(v any, k string) (any, bool) {
	o, ok := obj(v)
	if !ok {
		return nil, false
	}
	return o.Get(k)
}
func fstr(v any, k string) (string, bool) {
	x, ok := field(v, k)
	s, ok2 := x.(string)
	return s, ok && ok2
}
func fint(v any, k string) (int64, bool) {
	x, ok := field(v, k)
	n, ok2 := x.(int64)
	return n, ok && ok2
}
func flist(v any, k string) ([]any, bool) {
	x, ok := field(v, k)
	l, ok2 := x.([]any)
	return l, ok && ok2
}
func fobj(v any, k string) (*Obj, bool) {
	x, ok := field(v, k)
	o, ok2 := x.(*Obj)
	return o, ok && ok2
}
func has(v any, k string) bool { _, ok := field(v, k); return ok }

func sha256hex(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

// ---------------------------------------------------------------- AMC-JSON / DSSE
func strictLoads(b []byte, code string) (any, *Fail) {
	v, err := ParseStrict(b)
	if err != nil {
		return nil, fail(code, "%v", err)
	}
	return v, nil
}

func parseCanonical(b []byte, code string) (any, *Fail) {
	v, f := strictLoads(b, code)
	if f != nil {
		return nil, f
	}
	c, err := Canon(v)
	if err != nil {
		return nil, fail(code, "%v", err)
	}
	if !bytes.Equal(c, b) {
		return nil, fail(code, "payload is not in AMC-JSON canonical form")
	}
	return v, nil
}

func PAE(pt string, body []byte) []byte {
	return []byte(fmt.Sprintf("DSSEv1 %d %s %d %s", len(pt), pt, len(body), body))
}

func b64d(v any) ([]byte, *Fail) {
	s, ok := v.(string)
	if !ok || !reB64.MatchString(s) {
		return nil, fail("E_MALFORMED_ENVELOPE", "invalid base64")
	}
	t := strings.TrimRight(s, "=")
	t = strings.NewReplacer("-", "+", "_", "/").Replace(t)
	if len(t)%4 == 1 {
		return nil, fail("E_MALFORMED_ENVELOPE", "invalid base64 length")
	}
	t += strings.Repeat("=", (4-len(t)%4)%4)
	b, err := base64.StdEncoding.DecodeString(t)
	if err != nil {
		return nil, fail("E_MALFORMED_ENVELOPE", "invalid base64")
	}
	return b, nil
}

type sig struct {
	kid string
	sig []byte
}

func parseEnvelope(raw []byte) (string, []byte, []sig, *Fail) {
	env, f := strictLoads(raw, "E_MALFORMED_ENVELOPE")
	if f != nil {
		return "", nil, nil, f
	}
	if !has(env, "payload") || !has(env, "payloadType") || !has(env, "signatures") {
		return "", nil, nil, fail("E_MALFORMED_ENVELOPE", "missing payload/payloadType/signatures")
	}
	pt, ok1 := fstr(env, "payloadType")
	sl, ok2 := flist(env, "signatures")
	if !ok1 || !ok2 {
		return "", nil, nil, fail("E_MALFORMED_ENVELOPE", "bad field types")
	}
	pv, _ := field(env, "payload")
	payload, f := b64d(pv)
	if f != nil {
		return "", nil, nil, f
	}
	var sigs []sig
	for _, s := range sl {
		if !has(s, "sig") {
			return "", nil, nil, fail("E_MALFORMED_ENVELOPE", "signature without sig")
		}
		kid := ""
		if kv, ok := field(s, "keyid"); ok {
			ks, ok := kv.(string)
			if !ok {
				return "", nil, nil, fail("E_MALFORMED_ENVELOPE", "policy requires a keyid on every signature")
			}
			kid = ks
		}
		if kid == "" {
			return "", nil, nil, fail("E_MALFORMED_ENVELOPE", "policy requires a keyid on every signature")
		}
		sv, _ := field(s, "sig")
		b, f := b64d(sv)
		if f != nil {
			return "", nil, nil, f
		}
		sigs = append(sigs, sig{kid, b})
	}
	if len(sigs) == 0 {
		return "", nil, nil, fail("E_NO_SIGNATURES", "envelope has no signatures")
	}
	seen := map[string]bool{}
	for _, s := range sigs {
		if seen[s.kid] {
			return "", nil, nil, fail("E_DUPLICATE_SIGNATURE", "keyid appears more than once")
		}
		seen[s.kid] = true
	}
	return pt, payload, sigs, nil
}

// ---------------------------------------------------------------- keys
func der(b []byte, i int, tag byte) (int, int, *Fail) {
	if i+2 > len(b) || b[i] != tag {
		return 0, 0, fail("E_MALFORMED_KEY", "not a DER SubjectPublicKeyInfo")
	}
	n, j := int(b[i+1]), i+2
	if n&0x80 != 0 {
		k := n & 0x7f
		if (k != 1 && k != 2) || j+k > len(b) {
			return 0, 0, fail("E_MALFORMED_KEY", "DER length")
		}
		n = 0
		for _, c := range b[j : j+k] {
			n = n<<8 | int(c)
		}
		j += k
	}
	if j+n > len(b) {
		return 0, 0, fail("E_MALFORMED_KEY", "DER truncated")
	}
	return j, j + n, nil
}

func spkiParse(spki []byte) (string, []byte, *Fail) {
	s, e, f := der(spki, 0, 0x30)
	if f != nil {
		return "", nil, f
	}
	if e != len(spki) {
		return "", nil, fail("E_MALFORMED_KEY", "trailing data")
	}
	a, ae, f := der(spki, s, 0x30)
	if f != nil {
		return "", nil, f
	}
	o, oe, f := der(spki, a, 0x06)
	if f != nil {
		return "", nil, f
	}
	bs, be, f := der(spki, ae, 0x03)
	if f != nil {
		return "", nil, f
	}
	if be != e || bs >= be || spki[bs] != 0 {
		return "", nil, fail("E_MALFORMED_KEY", "bit string")
	}
	alg, ok := oids[string(spki[o:oe])]
	if !ok {
		return "", nil, fail("E_UNSUPPORTED_ALGORITHM", "OID")
	}
	if oe != ae {
		return "", nil, fail("E_MALFORMED_KEY", "algorithm parameters present")
	}
	raw := spki[bs+1 : be]
	if len(raw) != rawLen[alg] {
		return "", nil, fail("E_MALFORMED_KEY", "public key length")
	}
	return alg, raw, nil
}

func Keyid(spki []byte) string { return "sha256:" + sha256hex(spki) }

func KeysetID(kids []string) string {
	s := append([]string(nil), kids...)
	sort.Strings(s)
	l := make([]any, len(s))
	for i, k := range s {
		l[i] = k
	}
	c, _ := Canon(&Obj{Keys: []string{"_type", "keyids"}, M: map[string]any{"_type": TKeyset, "keyids": l}})
	return "sha256:" + sha256hex(c)
}

// VerifySig verifies over msg with the SPKI key: Ed25519 (Go std), ML-DSA-65 pure empty context (Go std crypto/mldsa),
// SLH-DSA-SHA2-256s pure empty context (CIRCL).
func VerifySig(alg string, spki, msg, s []byte) (bool, *Fail) {
	a, raw, f := spkiParse(spki)
	if f != nil {
		return false, f
	}
	if a != alg {
		return false, fail("E_MALFORMED_KEY", "key type does not match %s", alg)
	}
	switch alg {
	case ED:
		return len(s) == ed25519.SignatureSize && ed25519.Verify(ed25519.PublicKey(raw), msg, s), nil
	case ML:
		pk, err := mldsa.NewPublicKey(mldsa.MLDSA65(), raw)
		if err != nil {
			return false, nil
		}
		return mldsa.Verify(pk, msg, s, nil) == nil, nil
	case SLH:
		pk := slhdsa.PublicKey{ID: slhdsa.SHA2_256s}
		if pk.UnmarshalBinary(raw) != nil {
			return false, nil
		}
		return slhdsa.Verify(&pk, slhdsa.NewMessage(msg), s, nil), nil
	}
	return false, fail("E_UNSUPPORTED_ALGORITHM", "%s", alg)
}

// ---------------------------------------------------------------- time
func parseUTC(v any, code string) (time.Time, *Fail) {
	s, ok := v.(string)
	if !ok || !reUTC.MatchString(s) {
		return time.Time{}, fail(code, "bad UTC time")
	}
	t, err := time.Parse("2006-01-02T15:04:05Z", s)
	if err != nil {
		return time.Time{}, fail(code, "bad UTC time")
	}
	return t, nil
}

// ---------------------------------------------------------------- trust store / state
// State v3 (PQR-2 sec. 8.1 rule 6). Everything except ReleaseHW is AUTHENTICATED TRUST STATE, learned only from root/recovery
// signed statements and persisted whether or not the target attestation passes. DelHW is the delegation high-water.
type State struct {
	Version     int                              `json:"version"`
	CurrentRoot *RootRef                         `json:"current_root"`
	Epoch       int64                            `json:"epoch"`
	Retired     map[string]string                `json:"retired_roots"`
	Denied      []string                         `json:"denied_roots"`
	Carried     []string                         `json:"carried_forward_sha256"`
	RevHW       map[string]int64                 `json:"revocation_high_water"`
	RevHWSha    map[string]string                `json:"revocation_high_water_sha256"`
	Revoked     map[string]map[string]*RevRecord `json:"revoked_entries"`
	DelHW       map[string]map[string]*DelHW     `json:"delegation_high_water"`
	Prov        Provenance                       `json:"provenance"`
	ReleaseHW   *int64                           `json:"release_high_water"`
}

type RootRef struct {
	Keyid string `json:"keyid"`
	Spki  string `json:"spki"`
}

type RevRecord struct {
	IDType     string   `json:"id_type"`
	Reason     string   `json:"reason"`
	RevokedAt  string   `json:"revoked_at"`
	StillValid []string `json:"still_valid_payload_sha256"`
	Serial     int64    `json:"serial"`
	Source     string   `json:"source_sha256"`
}

type DelHW struct {
	Serial int64  `json:"serial"`
	Sha    string `json:"sha256"`
}

type ProvDeny struct {
	By     string `json:"by"`
	Source string `json:"source_sha256"`
}

type ProvTrans struct {
	Kind   string `json:"kind"`
	Old    string `json:"old_root_keyid"`
	New    string `json:"new_root_keyid"`
	Source string `json:"source_sha256"`
}

type Provenance struct {
	Denied      map[string]ProvDeny  `json:"denied_roots"`
	Transitions map[string]ProvTrans `json:"root_transitions"`
}

const StateVersion = 3

func NewState() *State {
	return &State{Version: StateVersion, Epoch: 1, Retired: map[string]string{}, Denied: []string{}, Carried: []string{},
		RevHW: map[string]int64{}, RevHWSha: map[string]string{}, Revoked: map[string]map[string]*RevRecord{},
		DelHW: map[string]map[string]*DelHW{}, Prov: Provenance{map[string]ProvDeny{}, map[string]ProvTrans{}}}
}

// ParseState reads a persisted state (version 2 or 3). Malformed: E_STATE_INVALID.
func ParseState(b []byte) (*State, *Fail) {
	s := &State{}
	if err := json.Unmarshal(b, s); err != nil {
		return nil, fail("E_STATE_INVALID", "%v", err)
	}
	return normState(s)
}

// normState validates and returns a deep v3 copy with every map/list non-nil.
func normState(in *State) (*State, *Fail) {
	if in.Version != 2 && in.Version != StateVersion {
		return nil, fail("E_STATE_INVALID", "state must have version 2 or %d", StateVersion)
	}
	b, err := json.Marshal(in)
	if err != nil {
		return nil, fail("E_STATE_INVALID", "%v", err)
	}
	s := &State{}
	if json.Unmarshal(b, s) != nil {
		return nil, fail("E_STATE_INVALID", "state copy")
	}
	s.Version = StateVersion
	if s.Epoch == 0 {
		s.Epoch = 1
	}
	if s.Epoch < 1 || (s.CurrentRoot != nil && (s.CurrentRoot.Keyid == "" || s.CurrentRoot.Spki == "")) {
		return nil, fail("E_STATE_INVALID", "epoch/current_root")
	}
	if s.Retired == nil {
		s.Retired = map[string]string{}
	}
	if s.Denied == nil {
		s.Denied = []string{}
	}
	if s.Carried == nil {
		s.Carried = []string{}
	}
	if s.RevHW == nil {
		s.RevHW = map[string]int64{}
	}
	if s.RevHWSha == nil {
		s.RevHWSha = map[string]string{}
	}
	if s.Revoked == nil {
		s.Revoked = map[string]map[string]*RevRecord{}
	}
	for root, m := range s.Revoked {
		if m == nil {
			s.Revoked[root] = map[string]*RevRecord{}
		}
		for id, r := range m {
			if r == nil || (r.IDType != "keyid" && r.IDType != "keyset_id") {
				return nil, fail("E_STATE_INVALID", "revoked_entries")
			}
			if r.StillValid == nil {
				m[id].StillValid = []string{}
			}
		}
	}
	if s.DelHW == nil {
		s.DelHW = map[string]map[string]*DelHW{}
	}
	for root, m := range s.DelHW {
		if m == nil {
			s.DelHW[root] = map[string]*DelHW{}
		}
		for _, d := range m {
			if d == nil {
				return nil, fail("E_STATE_INVALID", "delegation_high_water")
			}
		}
	}
	if s.Prov.Denied == nil {
		s.Prov.Denied = map[string]ProvDeny{}
	}
	if s.Prov.Transitions == nil {
		s.Prov.Transitions = map[string]ProvTrans{}
	}
	return s, nil
}

type TrustStore struct {
	PinnedRoot     string
	RootSpki       []byte
	Envs           [][]byte
	MinRevSerial   int64
	PinnedRecovery []string
	RecoverySpki   [][]byte
	Threshold      int64
	State          *State // nil: stateless. Trust progress is written on EVERY result; release high-water on success.
}

type item struct {
	st      any
	payload []byte
	sigs    []sig
	sha     string
	pae     []byte
}

type keyAlg struct {
	alg  string
	spki []byte
}

func sigBy(sigs []sig, m []byte, keys map[string]keyAlg) (map[string]bool, *Fail) {
	out := map[string]bool{}
	for _, s := range sigs {
		if k, ok := keys[s.kid]; ok {
			good, f := VerifySig(k.alg, k.spki, m, s.sig)
			if f != nil {
				return nil, f
			}
			if !good {
				return nil, fail("E_BAD_SIGNATURE", "trust signature by %s invalid", s.kid)
			}
			out[s.kid] = true
		}
	}
	return out, nil
}

func hexList(v any, k string) bool {
	l, ok := flist(v, k)
	if !ok {
		return false
	}
	for _, x := range l {
		s, ok := x.(string)
		if !ok || !reHex64.MatchString(s) {
			return false
		}
	}
	return true
}

func strList(v any, k string) bool {
	l, ok := flist(v, k)
	if !ok {
		return false
	}
	for _, x := range l {
		if _, ok := x.(string); !ok {
			return false
		}
	}
	return true
}

func validateTrust(st any, at time.Time) (string, *Fail) {
	C := "E_TRUST_INVALID"
	t, ok := fstr(st, "_type")
	if !ok {
		return "", fail(C, "_type")
	}
	switch t {
	case TDelegation:
		rk, ok1 := fstr(st, "root_keyid")
		ks, ok2 := fstr(st, "keyset_id")
		role, ok3 := fstr(st, "role")
		if !ok1 || !ok2 || !ok3 || !reKeyid.MatchString(rk) || !reKeyid.MatchString(ks) || roleCeiling[role] == nil {
			return "", fail(C, "delegation ids/role")
		}
		if n, ok := fint(st, "serial"); !ok || n < 1 {
			return "", fail(C, "serial")
		}
		keys, ok := flist(st, "keys")
		if !ok || len(keys) == 0 {
			return "", fail(C, "keys")
		}
		for _, k := range keys {
			for _, f := range []string{"alg", "keyid", "spki"} {
				if _, ok := fstr(k, f); !ok {
					return "", fail(C, "keys[]")
				}
			}
		}
		sc, ok := fobj(st, "scope")
		if !ok || !strList(sc, "payload_types") || !strList(sc, "predicate_types") {
			return "", fail(C, "scope")
		}
		nbv, _ := field(st, "not_before")
		nav, _ := field(st, "not_after")
		iav, _ := field(st, "issued_at")
		nb, f := parseUTC(nbv, C)
		if f != nil {
			return "", f
		}
		na, f := parseUTC(nav, C)
		if f != nil {
			return "", f
		}
		ia, f := parseUTC(iav, C)
		if f != nil {
			return "", f
		}
		if !nb.Before(na) || na.Sub(nb) > roleMaxLife[role] || ia.After(na) {
			return "", fail(C, "delegation validity bounds")
		}
	case TRevocations:
		rk, ok := fstr(st, "root_keyid")
		n, ok2 := fint(st, "serial")
		if !ok || !reKeyid.MatchString(rk) || !ok2 || n < 1 {
			return "", fail(C, "revocations ids/serial")
		}
		iav, _ := field(st, "issued_at")
		nuv, _ := field(st, "next_update")
		ia, f := parseUTC(iav, C)
		if f != nil {
			return "", f
		}
		nu, f := parseUTC(nuv, C)
		if f != nil {
			return "", f
		}
		if !ia.Before(nu) || nu.Sub(ia) > revMaxLife {
			return "", fail(C, "revocation list lifetime")
		}
		if ia.After(at.Add(skew)) {
			return "", fail(C, "revocation list issued in the future")
		}
		ents, ok := flist(st, "entries")
		if !ok {
			return "", fail(C, "entries")
		}
		for _, e := range ents {
			if _, ok := obj(e); !ok || has(e, "keyid") == has(e, "keyset_id") {
				return "", fail(C, "entry needs exactly one of keyid/keyset_id")
			}
			id, ok := fstr(e, "keyid")
			if !has(e, "keyid") {
				id, ok = fstr(e, "keyset_id")
			}
			reason, _ := fstr(e, "reason")
			if !ok || !reKeyid.MatchString(id) || !revReasons[reason] {
				return "", fail(C, "entry id/reason")
			}
			rv, _ := field(e, "revoked_at")
			if _, f := parseUTC(rv, C); f != nil {
				return "", f
			}
			if has(e, "still_valid_payload_sha256") && !hexList(e, "still_valid_payload_sha256") {
				return "", fail(C, "still_valid_payload_sha256")
			}
		}
	case TSeal:
		rk, ok := fstr(st, "root_keyid")
		ks, ok2 := fstr(st, "keyset_id")
		if !ok || !ok2 || !reKeyid.MatchString(rk) || !reKeyid.MatchString(ks) {
			return "", fail(C, "seal ids")
		}
		iav, _ := field(st, "issued_at")
		if _, f := parseUTC(iav, C); f != nil {
			return "", f
		}
		if !hexList(st, "payload_sha256") {
			return "", fail(C, "seal digests")
		}
	case TTransition:
		ep, ok := fint(st, "epoch")
		kind, ok2 := fstr(st, "kind")
		if !ok || ep < 2 || !ok2 || (kind != "planned" && kind != "recovery") {
			return "", fail(C, "transition epoch/kind")
		}
		if ok, _ := fstr(st, "old_root_keyid"); !reKeyid.MatchString(ok) {
			return "", fail(C, "old_root_keyid")
		}
		nr, ok := fobj(st, "new_root")
		if !ok {
			return "", fail(C, "new_root")
		}
		for _, f := range []string{"alg", "keyid", "spki"} {
			if _, ok := fstr(nr, f); !ok {
				return "", fail(C, "new_root")
			}
		}
		iav, _ := field(st, "issued_at")
		if _, f := parseUTC(iav, C); f != nil {
			return "", f
		}
		if !hexList(st, "carry_forward_sha256") {
			return "", fail(C, "carry_forward_sha256")
		}
	case TRootRevoc:
		r, ok := fstr(st, "revoked_root_keyid")
		if !ok || !reKeyid.MatchString(r) {
			return "", fail(C, "revoked_root_keyid")
		}
		reason, ok := fstr(st, "reason")
		if !ok || !rootRevReasons[reason] {
			return "", fail(C, "reason")
		}
		iav, _ := field(st, "issued_at")
		if _, f := parseUTC(iav, C); f != nil {
			return "", f
		}
	default:
		return "", fail(C, "unknown trust statement type")
	}
	return t, nil
}

type Delegation struct {
	st     any
	role   string
	ksid   string
	keys   map[string]keyAlg
	algs   []string
	serial int64
	rk     string
	sha    string
}

// RevEntry is a revocation entry in force (from the remembered, monotonic per-root entry set).
type RevEntry struct {
	IDType, ID, Reason, RevokedAt string
	StillValid                    []string
}

type View struct {
	root, rootSpki string
	epoch          int64
	delegations    map[string]*Delegation
	bad            map[string]string
	rolledBack     map[string]string
	reused         map[string]bool
	rev            any
	revEntries     []RevEntry
	revFresh       bool
	seals          map[string]map[string]bool
	newState       *State
}

func sortedMapKeys[V any](m map[string]V) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

// LoadTrust resolves the current root and its authority. The authenticated trust state learned so far is returned in
// View.newState or, on failure, attached to the Fail (Fail.state), so the caller persists it whatever happens to the target.
func LoadTrust(ts *TrustStore, at time.Time) (v *View, ff *Fail) {
	st8 := NewState()
	if ts.State != nil {
		s, f := normState(ts.State)
		if f != nil {
			return nil, f
		}
		st8 = s
	}
	var snap func() *State
	defer func() {
		if ff != nil && snap != nil && ff.state == nil {
			ff.state = snap()
		}
	}()
	if !reKeyid.MatchString(ts.PinnedRoot) {
		return nil, fail("E_ROOT_UNTRUSTED", "pinned root keyid malformed")
	}
	if Keyid(ts.RootSpki) != ts.PinnedRoot {
		return nil, fail("E_ROOT_UNTRUSTED", "root key does not match the pinned fingerprint")
	}
	if a, _, f := spkiParse(ts.RootSpki); f != nil {
		return nil, f
	} else if a != SLH {
		return nil, fail("E_UNSUPPORTED_ALGORITHM", "root algorithm")
	}
	pinned := map[string]bool{}
	for _, k := range ts.PinnedRecovery {
		pinned[k] = true
	}
	recovery := map[string]keyAlg{}
	for _, s := range ts.RecoverySpki {
		kid := Keyid(s)
		if !pinned[kid] {
			return nil, fail("E_RECOVERY_UNTRUSTED", "recovery key %s is not pinned", kid)
		}
		a, _, f := spkiParse(s)
		if f != nil {
			return nil, f
		}
		if a != SLH {
			return nil, fail("E_UNSUPPORTED_ALGORITHM", "recovery algorithm")
		}
		recovery[kid] = keyAlg{SLH, s}
	}
	thr := ts.Threshold
	if len(ts.PinnedRecovery) > 0 && (thr < 1 || thr > int64(len(ts.PinnedRecovery))) {
		return nil, fail("E_RECOVERY_UNTRUSTED", "recovery threshold")
	}
	var items []*item
	for _, raw := range ts.Envs {
		pt, payload, sigs, f := parseEnvelope(raw)
		if f != nil || pt != PTTrust {
			continue
		}
		st, f := parseCanonical(payload, "E_TRUST_INVALID")
		if f != nil {
			continue
		}
		if _, ok := obj(st); !ok {
			continue
		}
		items = append(items, &item{st, payload, sigs, sha256hex(payload), PAE(pt, payload)})
	}
	sort.SliceStable(items, func(i, j int) bool { return items[i].sha < items[j].sha })
	// ---- authenticated trust state (st8 is already a private deep copy)
	denied := map[string]bool{}
	for _, d := range st8.Denied {
		denied[d] = true
	}
	retired := st8.Retired
	carried := map[string]bool{}
	for _, c := range st8.Carried {
		carried[c] = true
	}
	hw, hwSha, revoked, dhw := st8.RevHW, st8.RevHWSha, st8.Revoked, st8.DelHW
	provD, provT := st8.Prov.Denied, st8.Prov.Transitions
	var curKid string
	var curSpki []byte
	var epoch int64
	if st8.CurrentRoot != nil {
		b, f := b64d(st8.CurrentRoot.Spki)
		if f != nil || Keyid(b) != st8.CurrentRoot.Keyid {
			return nil, fail("E_STATE_INVALID", "state current_root spki does not hash to its keyid")
		}
		curKid, curSpki, epoch = st8.CurrentRoot.Keyid, b, st8.Epoch
	} else {
		curKid, curSpki, epoch = ts.PinnedRoot, ts.RootSpki, 1
	}
	allRoots := map[string][]byte{curKid: curSpki}
	for k, val := range retired {
		b, f := b64d(val)
		if f != nil {
			return nil, fail("E_STATE_INVALID", "retired root spki")
		}
		allRoots[k] = b
	}
	snap = func() *State {
		ns := &State{Version: StateVersion, CurrentRoot: &RootRef{curKid, base64.StdEncoding.EncodeToString(curSpki)}, Epoch: epoch,
			Retired: retired, Denied: sortedKeys(denied), Carried: sortedKeys(carried), RevHW: hw, RevHWSha: hwSha, Revoked: revoked,
			DelHW: dhw, Prov: Provenance{provD, provT}, ReleaseHW: st8.ReleaseHW}
		c, _ := normState(ns) // deep copy
		return c
	}
	for {
		type cand struct {
			it    *item
			nspki []byte
		}
		cands := map[string]cand{}
		for _, it := range items {
			if t, _ := fstr(it.st, "_type"); t != TTransition {
				continue
			}
			if _, f := validateTrust(it.st, at); f != nil {
				continue
			}
			old, _ := fstr(it.st, "old_root_keyid")
			ep, _ := fint(it.st, "epoch")
			if old != curKid || ep != epoch+1 {
				continue
			}
			nr, _ := fobj(it.st, "new_root")
			nsv, _ := field(nr, "spki")
			nspki, f := b64d(nsv)
			if f != nil {
				continue
			}
			nk, _ := fstr(nr, "keyid")
			na, _ := fstr(nr, "alg")
			a, _, f := spkiParse(nspki)
			if f != nil || Keyid(nspki) != nk || a != na || na != SLH {
				continue
			}
			if _, used := allRoots[nk]; denied[nk] || used {
				continue
			}
			keys := map[string]keyAlg{}
			for k, val := range recovery {
				keys[k] = val
			}
			keys[nk] = keyAlg{SLH, nspki}
			kind, _ := fstr(it.st, "kind")
			if kind == "planned" {
				keys[curKid] = keyAlg{SLH, curSpki}
			}
			signed, f := sigBy(it.sigs, it.pae, keys)
			if f != nil {
				continue
			}
			nrec := int64(0)
			for k := range recovery {
				if signed[k] {
					nrec++
				}
			}
			if signed[nk] && nrec >= thr && (kind == "recovery" || signed[curKid]) && len(recovery) > 0 {
				cands[it.sha] = cand{it, nspki}
			}
		}
		if len(cands) == 0 {
			break
		}
		if len(cands) > 1 {
			return nil, fail("E_ROOT_CONFLICT", "competing valid root transitions from %s at epoch %d", curKid, epoch+1)
		}
		var c cand
		for _, val := range cands {
			c = val
		}
		kind, _ := fstr(c.it.st, "kind")
		if kind == "planned" {
			retired[curKid] = base64.StdEncoding.EncodeToString(curSpki)
			l, _ := flist(c.it.st, "carry_forward_sha256")
			for _, x := range l {
				carried[x.(string)] = true
			}
		} else {
			denied[curKid] = true
			delete(retired, curKid)
			if _, ok := provD[curKid]; !ok {
				provD[curKid] = ProvDeny{"recovery-transition", c.it.sha}
			}
		}
		nr, _ := fobj(c.it.st, "new_root")
		nk, _ := fstr(nr, "keyid")
		provT[strconv.FormatInt(epoch+1, 10)] = ProvTrans{kind, curKid, nk, c.it.sha}
		curKid = nk
		curSpki, epoch = c.nspki, epoch+1
		allRoots[curKid] = curSpki
	}
	for _, it := range items {
		if t, _ := fstr(it.st, "_type"); t != TRootRevoc {
			continue
		}
		if _, f := validateTrust(it.st, at); f != nil {
			continue
		}
		r, _ := fstr(it.st, "revoked_root_keyid")
		keys := map[string]keyAlg{}
		for k, val := range recovery {
			keys[k] = val
		}
		if s, ok := allRoots[r]; ok {
			keys[r] = keyAlg{SLH, s}
		}
		signed, f := sigBy(it.sigs, it.pae, keys)
		if f != nil {
			continue
		}
		nrec := int64(0)
		for k := range recovery {
			if signed[k] {
				nrec++
			}
		}
		if signed[r] || (len(recovery) > 0 && nrec >= thr) {
			denied[r] = true
			if _, ok := provD[r]; !ok {
				provD[r] = ProvDeny{"root-revocation", it.sha}
			}
		}
	}
	for r := range retired {
		if denied[r] {
			delete(retired, r)
		}
	}
	if denied[curKid] {
		return nil, fail("E_ROOT_REVOKED", "the current root %s is revoked (deny-pin)", curKid)
	}
	v = &View{root: curKid, rootSpki: base64.StdEncoding.EncodeToString(curSpki), epoch: epoch, delegations: map[string]*Delegation{},
		bad: map[string]string{}, rolledBack: map[string]string{}, reused: map[string]bool{}, seals: map[string]map[string]bool{}}
	setBad := func(st any, why string) {
		if ks, ok := fstr(st, "keyset_id"); ok {
			if _, done := v.bad[ks]; !done {
				v.bad[ks] = why
			}
		}
	}
	type acc struct {
		st    any
		fresh bool
		it    *item
	}
	byType := map[string][]acc{}
	seen := map[string]string{}
	committed := map[string]string{} // root|type|serial -> payload sha256 remembered in the state
	for _, root := range sortedMapKeys(hwSha) {
		if n, ok := hw[root]; ok {
			committed[root+"|"+TRevocations+"|"+strconv.FormatInt(n, 10)] = hwSha[root]
		}
	}
	for _, root := range sortedMapKeys(dhw) {
		for _, ks := range sortedMapKeys(dhw[root]) {
			d := dhw[root][ks]
			committed[root+"|"+TDelegation+"|"+strconv.FormatInt(d.Serial, 10)] = d.Sha
		}
	}
	for _, it := range items {
		t, _ := fstr(it.st, "_type")
		if t != TDelegation && t != TRevocations && t != TSeal {
			continue
		}
		rk, _ := fstr(it.st, "root_keyid")
		var fresh bool
		if rk == curKid && has(it.st, "root_keyid") {
			fresh = true
		} else if _, isRet := retired[rk]; isRet && carried[it.sha] {
			fresh = false
		} else {
			if t == TDelegation {
				setBad(it.st, "not issued by the current root (or a carried-forward retired root)")
			}
			continue
		}
		signed, f := sigBy(it.sigs, it.pae, map[string]keyAlg{rk: {SLH, allRoots[rk]}})
		if f != nil || !signed[rk] {
			if t == TDelegation {
				setBad(it.st, "not signed by the root it names")
			}
			continue
		}
		if _, f := validateTrust(it.st, at); f != nil {
			if t == TRevocations && fresh {
				return nil, fail("E_REVOCATION_INVALID", "%s", f.Detail)
			}
			if t == TDelegation {
				setBad(it.st, f.Detail)
			}
			continue
		}
		if n, ok := fint(it.st, "serial"); ok {
			k := rk + "|" + t + "|" + strconv.FormatInt(n, 10)
			if prev, dup := seen[k]; dup && prev != it.sha {
				return nil, fail("E_TRUST_CONFLICT", "two different statements with serial %d", n)
			}
			if prev, ok := committed[k]; ok && prev != it.sha {
				return nil, fail("E_TRUST_CONFLICT", "serial %d from %s differs from the statement remembered in the verifier state", n, rk)
			}
			seen[k] = it.sha
		}
		byType[t] = append(byType[t], acc{it.st, fresh, it})
	}
	dl := byType[TDelegation]
	sort.SliceStable(dl, func(i, j int) bool {
		a, _ := fint(dl[i].st, "serial")
		b, _ := fint(dl[j].st, "serial")
		if a != b {
			return a < b
		}
		return dl[i].it.sha < dl[j].it.sha
	})
	chosen := map[string]*Delegation{}
	for _, d := range dl {
		ok := true
		role, _ := fstr(d.st, "role")
		ks, _ := fstr(d.st, "keyset_id")
		rk, _ := fstr(d.st, "root_keyid")
		keysL, _ := flist(d.st, "keys")
		keys := map[string]keyAlg{}
		var kids, algs []string
		for _, k := range keysL {
			sv, _ := field(k, "spki")
			spki, f := b64d(sv)
			kid, _ := fstr(k, "keyid")
			alg, _ := fstr(k, "alg")
			if f != nil {
				ok = false
				continue
			}
			a, _, f := spkiParse(spki)
			if f != nil || Keyid(spki) != kid || a != alg {
				ok = false
			}
			kids = append(kids, kid)
			algs = append(algs, alg)
			keys[kid] = keyAlg{alg, spki}
		}
		uniq := map[string]bool{}
		for _, k := range kids {
			uniq[k] = true
		}
		if KeysetID(kids) != ks || len(uniq) != len(kids) {
			ok = false
		}
		sort.Strings(algs)
		if strings.Join(algs, ",") != ED+","+ML {
			ok = false
		}
		iav, _ := field(d.st, "issued_at")
		if ia, f := parseUTC(iav, "E_TRUST_INVALID"); f != nil || ia.After(at.Add(skew)) {
			ok = false
		}
		if !ok {
			setBad(d.st, "delegation content invalid")
			continue
		}
		n, _ := fint(d.st, "serial")
		chosen[ks] = &Delegation{st: d.st, role: role, ksid: ks, keys: keys, algs: algs, serial: n, rk: rk, sha: d.it.sha}
	}
	for _, ks := range sortedMapKeys(chosen) {
		d := chosen[ks]
		if prev, ok := dhw[d.rk][ks]; ok && d.serial < prev.Serial {
			v.rolledBack[ks] = fmt.Sprintf("delegation serial %d < remembered high-water %d for key set %s (root %s)", d.serial, prev.Serial, ks, d.rk)
			continue
		}
		if dhw[d.rk] == nil {
			dhw[d.rk] = map[string]*DelHW{}
		}
		dhw[d.rk][ks] = &DelHW{d.serial, d.sha}
		v.delegations[ks] = d
	}
	for ks, d := range v.delegations {
		for k := range d.keys {
			for o, d2 := range v.delegations {
				if o != ks {
					if _, ok := d2.keys[k]; ok {
						v.reused[ks], v.reused[o] = true, true
					}
				}
			}
		}
	}
	var rv any
	var rvSerial int64 = -1
	rvSha := ""
	for _, r := range byType[TRevocations] {
		if r.fresh {
			n, _ := fint(r.st, "serial")
			if n > rvSerial || (n == rvSerial && r.it.sha > rvSha) {
				rv, rvSerial, rvSha = r.st, n, r.it.sha
			}
		}
	}
	if rv == nil {
		return nil, fail("E_REVOCATION_MISSING", "no valid revocation list issued by the current root %s", curKid)
	}
	floor := hw[curKid]
	if curKid == ts.PinnedRoot && ts.MinRevSerial > floor {
		floor = ts.MinRevSerial
	}
	if rvSerial < floor {
		return nil, fail("E_REVOCATION_ROLLBACK", "revocation list serial %d < high-water %d", rvSerial, floor)
	}
	v.rev = rv
	record := func(root string, lst any, serial int64, sha string) {
		ents, _ := flist(lst, "entries")
		for _, e := range ents {
			idt := "keyset_id"
			if has(e, "keyid") {
				idt = "keyid"
			}
			id, _ := fstr(e, idt)
			if revoked[root] == nil {
				revoked[root] = map[string]*RevRecord{}
			}
			old, ok := revoked[root][id]
			if !ok || serial >= old.Serial {
				reason, _ := fstr(e, "reason")
				ra, _ := fstr(e, "revoked_at")
				sv := []string{}
				if l, ok := flist(e, "still_valid_payload_sha256"); ok {
					for _, x := range l {
						sv = append(sv, x.(string))
					}
				}
				revoked[root][id] = &RevRecord{idt, reason, ra, sv, serial, sha}
			}
		}
	}
	carriedLists := []acc{}
	for _, r := range byType[TRevocations] {
		if !r.fresh {
			carriedLists = append(carriedLists, r)
		}
	}
	sort.SliceStable(carriedLists, func(i, j int) bool {
		a, _ := fint(carriedLists[i].st, "serial")
		b, _ := fint(carriedLists[j].st, "serial")
		if a != b {
			return a < b
		}
		return carriedLists[i].it.sha < carriedLists[j].it.sha
	})
	for _, r := range carriedLists {
		rk, _ := fstr(r.st, "root_keyid")
		n, _ := fint(r.st, "serial")
		record(rk, r.st, n, r.it.sha)
	}
	record(curKid, rv, rvSerial, rvSha)
	if rvSerial > hw[curKid] {
		hw[curKid] = rvSerial
	}
	hwSha[curKid] = rvSha
	applicable := map[string]bool{curKid: true}
	for r := range retired {
		applicable[r] = true
	}
	for _, root := range sortedKeys(applicable) {
		m := revoked[root]
		for _, id := range sortedMapKeys(m) {
			rec := m[id]
			v.revEntries = append(v.revEntries, RevEntry{rec.IDType, id, rec.Reason, rec.RevokedAt, append([]string{}, rec.StillValid...)})
		}
	}
	nuv, _ := field(rv, "next_update")
	nu, _ := parseUTC(nuv, "E_TRUST_INVALID")
	v.revFresh = !at.After(nu)
	for _, s := range byType[TSeal] {
		ks, _ := fstr(s.st, "keyset_id")
		if v.seals[ks] == nil {
			v.seals[ks] = map[string]bool{}
		}
		l, _ := flist(s.st, "payload_sha256")
		for _, x := range l {
			v.seals[ks][x.(string)] = true
		}
	}
	v.newState = snap()
	return v, nil
}

func sortedKeys(m map[string]bool) []string {
	out := []string{}
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

// ---------------------------------------------------------------- statement schema
func hexOK(alg string, v any) bool {
	n, ok := digestLen[alg]
	s, ok2 := v.(string)
	if !ok || !ok2 || len(s) != n {
		return false
	}
	for _, c := range s {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}

func ValidateStatement(st any, at time.Time) (string, *Fail) {
	C := "E_STATEMENT"
	if t, ok := fstr(st, "_type"); !ok || t != StatementV1 {
		return "", fail(C, "not an in-toto Statement v1")
	}
	pt, _ := fstr(st, "predicateType")
	if pt != PredRelease && pt != PredLedger && pt != PredCheckpoint && pt != PredPaper {
		return "", fail(C, "unknown predicateType")
	}
	subs, ok := flist(st, "subject")
	if !ok || len(subs) == 0 {
		return "", fail(C, "subject must be a non-empty list")
	}
	need, allowed := "sha256", map[string]bool{"sha256": true, "sha3_512": true}
	if pt == PredCheckpoint {
		need, allowed = "rfc9162_sha256", map[string]bool{"rfc9162_sha256": true}
	}
	names := map[string]*Obj{}
	for _, s := range subs {
		name, ok := fstr(s, "name")
		if !ok || name == "" {
			return "", fail(C, "subject without a non-empty name")
		}
		if _, dup := names[name]; dup {
			return "", fail(C, "duplicate subject name %s", name)
		}
		names[name] = s.(*Obj)
		dg, ok := fobj(s, "digest")
		if !ok || !has(dg, need) {
			return "", fail(C, "subject %s lacks a %s digest", name, need)
		}
		for _, a := range dg.Keys {
			if !allowed[a] || !hexOK(a, dg.M[a]) {
				return "", fail(C, "subject %s: digest %s not allowed here or malformed", name, a)
			}
		}
	}
	p, ok := fobj(st, "predicate")
	if !ok {
		return "", fail(C, "predicate must be an object")
	}
	ks, ok := field(p, "attestor")
	kss, ok2 := fstr(ks, "keyset_id")
	if !ok || !ok2 || !reKeyid.MatchString(kss) {
		return "", fail(C, "predicate.attestor.keyset_id missing or malformed")
	}
	if s, _ := fstr(p, "scope_of_assurance"); s != Scope {
		return "", fail(C, "scope_of_assurance")
	}
	ad, ok := fstr(p, "attestation_date")
	if !ok || !reDate.MatchString(ad) {
		return "", fail(C, "attestation_date")
	}
	d, err := time.Parse("2006-01-02", ad)
	if err != nil {
		return "", fail(C, "attestation_date")
	}
	lim := at.Add(day)
	limDay := time.Date(lim.Year(), lim.Month(), lim.Day(), 0, 0, 0, 0, time.UTC)
	if d.After(limDay) {
		return "", fail(C, "attestation_date is after the verification time")
	}
	subDigest := func(n string) string { s, _ := fobj(names[n], "digest"); x, _ := fstr(s, "sha256"); return x }
	switch pt {
	case PredRelease:
		r, ok := fobj(p, "release")
		if !ok {
			return "", fail(C, "predicate.release missing")
		}
		tag, ok := fstr(r, "tag")
		if !ok || !reTag.MatchString(tag) {
			return "", fail(C, "release.tag")
		}
		if c, ok := fstr(r, "commit"); !ok || !reGit.MatchString(c) {
			return "", fail(C, "release.commit")
		}
		if c, ok := fstr(r, "tree_sha256"); !ok || !reHex64.MatchString(c) {
			return "", fail(C, "release.tree_sha256")
		}
		mp, _ := fstr(r, "manifest_path")
		if _, in := names[mp]; mp != "releases/"+tag+"/EXPORT-MANIFEST.json" || !in {
			return "", fail(C, "release.manifest_path")
		}
		tb, ok := fobj(r, "tarball")
		tn, _ := fstr(tb, "name")
		if _, in := names[tn]; !ok || tn != "alphamorph-research-"+tag+".tar.gz" || !in {
			return "", fail(C, "release.tarball.name")
		}
	case PredLedger:
		rt, ok := fobj(p, "retrospective")
		os_, _ := field(rt, "originally_signed")
		notice, _ := fstr(rt, "notice")
		if !ok || os_ != false || notice != LedgerNotice {
			return "", fail(C, "retrospective")
		}
		if pr, ok := fstr(rt, "preservation"); !ok || pr == "" {
			return "", fail(C, "retrospective.preservation missing")
		}
		rels, ok := flist(p, "releases")
		if !ok || len(rels) == 0 {
			return "", fail(C, "releases must be a non-empty list")
		}
		tags := map[string]bool{}
		for _, r := range rels {
			tag, ok := fstr(r, "tag")
			if _, isObj := obj(r); !isObj || !ok || !reTag.MatchString(tag) || tags[tag] {
				return "", fail(C, "releases[].tag")
			}
			tags[tag] = true
			if sp, _ := field(r, "signed_at_original_publication"); sp != false {
				return "", fail(C, "signed_at_original_publication must be false")
			}
			if c, ok := fstr(r, "tree_sha256"); !ok || !reHex64.MatchString(c) {
				return "", fail(C, "releases[].tree_sha256")
			}
			man, ok1 := fobj(r, "manifest")
			tb, ok2 := fobj(r, "tarball")
			if !ok1 || !ok2 {
				return "", fail(C, "releases[] manifest/tarball")
			}
			for _, pair := range [][2]any{{man, "path"}, {tb, "name"}} {
				o := pair[0].(*Obj)
				nm, okn := fstr(o, pair[1].(string))
				full := tag + "/" + nm
				want, _ := o.Get("sha256")
				if _, in := names[full]; !okn || !in || subDigest(full) != want {
					return "", fail(C, "releases[%s]: %s is not a subject with the same sha256", tag, full)
				}
			}
		}
	case PredPaper:
		// separately published paper / reproduction package: every subject is a published file named in predicate.paper.files
		// with the same sha256; the publication identifiers are present and well-formed; retrospective, never signed at
		// publication. No release binding exists for papers (releaseBinding refuses one).
		rt, ok := fobj(p, "retrospective")
		os_, _ := field(rt, "originally_signed")
		notice, okn := fstr(rt, "notice")
		if !ok || os_ != false || !okn || notice == "" {
			return "", fail(C, "retrospective.originally_signed must be false and retrospective.notice present")
		}
		pp, ok := fobj(p, "paper")
		if !ok {
			return "", fail(C, "predicate.paper missing")
		}
		for _, k := range []string{"id", "version", "title", "publisher", "authorship"} {
			if v, ok := fstr(pp, k); !ok || v == "" {
				return "", fail(C, "paper.%s missing or empty", k)
			}
		}
		if d, ok := fstr(pp, "doi"); !ok || !reDOI.MatchString(d) {
			return "", fail(C, "paper.doi missing or malformed")
		}
		if v, ok := field(pp, "concept_doi"); ok {
			if cd, isStr := v.(string); !isStr || !reDOI.MatchString(cd) {
				return "", fail(C, "paper.concept_doi malformed")
			}
		}
		pd, okd := fstr(pp, "zenodo_publication_date")
		if !okd {
			pd, okd = fstr(pp, "publication_date")
		}
		if !okd || !reDate.MatchString(pd) {
			return "", fail(C, "paper publication date missing or malformed")
		}
		if v, ok := field(pp, "signed_at_original_publication"); !ok || v != false {
			return "", fail(C, "paper.signed_at_original_publication must be false")
		}
		files, ok := flist(pp, "files")
		if !ok || len(files) == 0 {
			return "", fail(C, "paper.files must be a non-empty list")
		}
		seen := map[string]bool{}
		for _, f := range files {
			name, okn := fstr(f, "name")
			if _, isObj := obj(f); !isObj || !okn || seen[name] {
				return "", fail(C, "paper.files[].name missing or duplicate")
			}
			seen[name] = true
			want, _ := fstr(f, "sha256")
			if _, in := names[name]; !in || subDigest(name) != want {
				return "", fail(C, "paper.files[%s] is not a subject with the same sha256", name)
			}
			if n, ok := fint(f, "bytes"); !ok || n < 0 {
				return "", fail(C, "paper.files[%s].bytes", name)
			}
		}
		if len(seen) != len(names) {
			return "", fail(C, "every subject must be listed in paper.files")
		}
	case PredCheckpoint:
		if has(p, "kind") {
			// PQR-4 discontinuity declaration: an OPS-signed checkpoint-predicate statement that closes a log instance and
			// authorises its successor from seq 0. The three "nothing was reconstructed" flags must be present and false.
			if k, _ := fstr(p, "kind"); k != DeclarationKind {
				return "", fail(C, "predicate.kind is not a known checkpoint statement kind")
			}
			if id, ok := fstr(p, "declaration_id"); !ok || id == "" {
				return "", fail(C, "declaration_id missing")
			}
			ci, ok1 := fobj(p, "closed_instance")
			su, ok2 := fobj(p, "successor")
			clid, okc := fstr(ci, "log_id")
			fsz, oks := fint(ci, "final_size")
			fr, okr := fstr(ci, "final_root")
			if !ok1 || !okc || !oks || fsz < 0 || !okr || !reHex64.MatchString(fr) {
				return "", fail(C, "closed_instance must carry log_id, final_size and final_root")
			}
			slid, oksl := fstr(su, "log_id")
			sseq, okq := fint(su, "starts_at_seq")
			if !ok2 || !oksl || !okq || sseq != 0 {
				return "", fail(C, "successor must carry log_id and starts_at_seq 0")
			}
			if slid == clid {
				return "", fail(C, "successor must be a different log instance")
			}
			for _, flag := range []string{"bridged", "predecessor_rows_carried", "history_inferred"} {
				if v, ok := field(p, flag); !ok || v != false {
					return "", fail(C, "declaration flag %s must be present and false", flag)
				}
			}
		}
	}
	return pt, nil
}

// ---------------------------------------------------------------- verify
type Expect struct {
	Mode          string `json:"mode"`
	Tag           string `json:"tag"`
	TarballSha256 string `json:"tarball_sha256"`
	MinIndex      *int64 `json:"min_index"`
}

type Result struct {
	Status, Scope, Code, Detail string
	Release                     string
	Verified, Unverified        []string
	Warnings                    []string
	Payload                     []byte
	Root                        string
	Epoch                       int64
	Rev                         map[string]any
}

type Request struct {
	Envelope        []byte
	At              time.Time
	Expected        []string
	Artifacts       map[string][]byte
	ArtifactOrder   []string
	ExpectedDigests map[string]map[string]string
	AllowStale      bool
	ExpectRelease   *Expect
	TreeChecks      map[string]string
}

func Verify(ts *TrustStore, rq *Request) *Result {
	r, f := verify(ts, rq)
	if f != nil {
		return &Result{Status: "FAIL", Code: f.Code, Detail: f.Detail}
	}
	return r
}

// idx: latest-mode index = major number N of rN / rN.M (point releases share their major's index).
func idx(tag string) int64 {
	maj := strings.SplitN(tag[1:], ".", 2)[0]
	n, _ := strconv.ParseInt(maj, 10, 64)
	return n
}

func verify(ts *TrustStore, rq *Request) (*Result, *Fail) {
	at := rq.At
	view, f := LoadTrust(ts, at)
	if f != nil {
		if ts.State != nil && f.state != nil {
			*ts.State = *f.state // authenticated trust progress survives a FAIL
		}
		return nil, f
	}
	if ts.State != nil { // trust state is committed before (and independent of) target acceptance
		*ts.State = *view.newState
	}
	if !view.revFresh && !rq.AllowStale {
		return nil, fail("E_REVOCATION_STALE", "revocation list expired")
	}
	pt, payload, sigs, f := parseEnvelope(rq.Envelope)
	if f != nil {
		return nil, f
	}
	if pt != PTIntoto {
		return nil, fail("E_PAYLOAD_TYPE", "expected %s, got %s", PTIntoto, pt)
	}
	st, f := parseCanonical(payload, "E_MALFORMED_PAYLOAD")
	if f != nil {
		return nil, f
	}
	pred, f := ValidateStatement(st, at)
	if f != nil {
		return nil, f
	}
	okp := false
	for _, e := range rq.Expected {
		okp = okp || e == pred
	}
	if !okp {
		return nil, fail("E_STATEMENT", "predicateType not expected here")
	}
	p, _ := fobj(st, "predicate")
	att, _ := fobj(p, "attestor")
	ksid, _ := fstr(att, "keyset_id")
	if view.reused[ksid] {
		return nil, fail("E_DELEGATION_INVALID", "a component key is delegated in more than one key set")
	}
	if why, rb := view.rolledBack[ksid]; rb {
		return nil, fail("E_DELEGATION_ROLLBACK", "%s", why)
	}
	dlg := view.delegations[ksid]
	if dlg == nil {
		if why, bad := view.bad[ksid]; bad {
			return nil, fail("E_DELEGATION_INVALID", "the delegation for this key set does not verify: %s", why)
		}
		return nil, fail("E_NOT_DELEGATED", "key set %s is not delegated by the trusted root", ksid)
	}
	sc, _ := fobj(dlg.st, "scope")
	preds, _ := flist(sc, "predicate_types")
	pts, _ := flist(sc, "payload_types")
	inScope, ptOK := false, false
	for _, x := range preds {
		inScope = inScope || (x == pred && roleCeiling[dlg.role][pred])
	}
	for _, x := range pts {
		ptOK = ptOK || x == PTIntoto
	}
	if !inScope || !ptOK {
		return nil, fail("E_SCOPE", "%s key set may not sign %s", dlg.role, pred)
	}
	m := PAE(pt, payload)
	good := map[string]bool{}
	var warn []string
	for _, s := range sigs {
		if k, ok := dlg.keys[s.kid]; ok {
			okv, f := VerifySig(k.alg, k.spki, m, s.sig)
			if f != nil {
				return nil, f
			}
			if !okv {
				return nil, fail("E_BAD_SIGNATURE", "%s signature by %s does not verify over the DSSE PAE", k.alg, s.kid)
			}
			good[k.alg] = true
		} else {
			warn = append(warn, "ignored signature with keyid "+s.kid+" (not a component of the named key set)")
		}
	}
	if len(good) == 0 {
		return nil, fail("E_MISSING_SIGNATURE", "no signature by the named key set")
	}
	if len(good) != 2 {
		d := "partial"
		if good[ED] {
			d = "classical-only"
		} else if good[ML] {
			d = "pq-only"
		}
		return nil, fail("E_MISSING_COMPONENT", "%s", d)
	}
	psha := sha256hex(payload)
	sealed := view.seals[ksid][psha]
	nbv, _ := field(dlg.st, "not_before")
	nav, _ := field(dlg.st, "not_after")
	nb, _ := parseUTC(nbv, "")
	na, _ := parseUTC(nav, "")
	if (at.Before(nb) || at.After(na)) && !sealed {
		if at.After(na) {
			return nil, fail("E_DELEGATION_EXPIRED", "expired")
		}
		return nil, fail("E_DELEGATION_NOT_YET_VALID", "not yet valid")
	}
	for _, e := range view.revEntries {
		_, isComp := dlg.keys[e.ID]
		if (e.IDType == "keyset_id" && e.ID == ksid) || (e.IDType == "keyid" && isComp) {
			keep := map[string]bool{}
			for _, s := range e.StillValid {
				keep[s] = true
			}
			if e.Reason != "compromise" {
				for k := range view.seals[ksid] {
					keep[k] = true
				}
			}
			if !keep[psha] {
				return nil, fail("E_REVOKED", "%s revoked", ksid)
			}
			warn = append(warn, "key set revoked but this payload is root-listed as still valid")
		}
	}
	bound, f := releaseBinding(st, pred, rq.ExpectRelease, ts.State)
	if f != nil {
		return nil, f
	}
	subs, _ := flist(st, "subject")
	bysub := map[string]*Obj{}
	var subNames []string
	for _, s := range subs {
		n, _ := fstr(s, "name")
		bysub[n] = s.(*Obj)
		subNames = append(subNames, n)
	}
	var verified []string
	for _, name := range rq.ArtifactOrder {
		data := rq.Artifacts[name]
		s, ok := bysub[name]
		if !ok {
			return nil, fail("E_SUBJECT_MISMATCH", "artifact %s is not a subject", name)
		}
		dg, _ := fobj(s, "digest")
		for _, a := range dg.Keys {
			var h string
			switch a {
			case "sha256":
				h = sha256hex(data)
			case "sha3_512":
				x := sha3.Sum512(data)
				h = hex.EncodeToString(x[:])
			default:
				return nil, fail("E_SUBJECT_MISMATCH", "%s: digest %s cannot be checked from bytes", name, a)
			}
			if h != dg.M[a] {
				return nil, fail("E_SUBJECT_MISMATCH", "%s %s differs", name, a)
			}
		}
		verified = append(verified, name)
	}
	edn := make([]string, 0, len(rq.ExpectedDigests))
	for n := range rq.ExpectedDigests {
		edn = append(edn, n)
	}
	sort.Strings(edn)
	for _, name := range edn {
		dg := rq.ExpectedDigests[name]
		s, ok := bysub[name]
		if !ok {
			return nil, fail("E_SUBJECT_MISMATCH", "expected digest for %s, which is not a subject", name)
		}
		if len(dg) == 0 {
			return nil, fail("E_USAGE", "expected digests must be {alg: hex}")
		}
		sd, _ := fobj(s, "digest")
		for a, val := range dg {
			if got, ok := sd.M[a]; !ok || got != val {
				return nil, fail("E_SUBJECT_MISMATCH", "%s %s differs from the expected value", name, a)
			}
		}
		verified = append(verified, name)
	}
	for name, treeSha := range rq.TreeChecks {
		want := ""
		if pred == PredRelease {
			r, _ := fobj(p, "release")
			want, _ = fstr(r, "tree_sha256")
		} else if pred == PredLedger {
			rels, _ := flist(p, "releases")
			for _, r := range rels {
				if t, _ := fstr(r, "tag"); t == strings.SplitN(name, "/", 2)[0] {
					want, _ = fstr(r, "tree_sha256")
				}
			}
		}
		in := false
		for _, v := range verified {
			in = in || v == name
		}
		if !in || treeSha != want {
			return nil, fail("E_TREE_MISMATCH", "release tree sha256 %s does not equal the attested %s", treeSha, want)
		}
	}
	rel := subNames
	if pred == PredLedger && bound != "" {
		rel = nil
		for _, n := range subNames {
			if strings.HasPrefix(n, bound+"/") {
				rel = append(rel, n)
			}
		}
	}
	relSet := map[string]bool{}
	for _, n := range rel {
		relSet[n] = true
	}
	for _, n := range verified {
		if !relSet[n] {
			return nil, fail("E_SUBJECT_MISMATCH", "artifacts outside the requested release: %s", n)
		}
	}
	scope := "SIGNATURE_ONLY"
	if len(verified) > 0 {
		scope = "ARTIFACT_VERIFIED"
	}
	status := scope
	if !view.revFresh {
		status = "STALE_REVOCATION_DATA"
	}
	vset := map[string]bool{}
	for _, n := range verified {
		vset[n] = true
	}
	var unv []string
	for _, n := range rel {
		if !vset[n] {
			unv = append(unv, n)
		}
	}
	sort.Strings(verified)
	sort.Strings(unv)
	if ts.State != nil && bound != "" && rq.ExpectRelease != nil && rq.ExpectRelease.Mode == "latest" { // target state: success only
		b := idx(bound)
		if ts.State.ReleaseHW == nil || *ts.State.ReleaseHW < b {
			ts.State.ReleaseHW = &b
		}
	}
	ser, _ := fint(view.rev, "serial")
	ia, _ := fstr(view.rev, "issued_at")
	nu, _ := fstr(view.rev, "next_update")
	detail := ""
	if sealed {
		detail = "sealed"
	}
	return &Result{Status: status, Scope: scope, Code: "OK", Detail: detail, Release: bound, Verified: verified, Unverified: unv,
		Warnings: warn, Payload: payload, Root: view.root, Epoch: view.epoch,
		Rev: map[string]any{"root": view.root, "serial": ser, "issued_at": ia, "next_update": nu, "fresh": view.revFresh}}, nil
}

func releaseBinding(st any, pred string, ex *Expect, state *State) (string, *Fail) {
	if ex == nil {
		return "", nil
	}
	if pred == PredCheckpoint {
		return "", fail("E_RELEASE_MISMATCH", "a release binding was requested but this is a checkpoint statement")
	}
	if pred == PredPaper {
		return "", fail("E_RELEASE_MISMATCH", "a release binding was requested but this is a paper statement (no release binding exists)")
	}
	p, _ := fobj(st, "predicate")
	tags := map[string]string{}
	var tagList []string
	if pred == PredRelease {
		r, _ := fobj(p, "release")
		t, _ := fstr(r, "tag")
		tb, _ := fobj(r, "tarball")
		n, _ := fstr(tb, "name")
		tags[t] = n
		tagList = append(tagList, t)
	} else {
		rels, _ := flist(p, "releases")
		for _, r := range rels {
			t, _ := fstr(r, "tag")
			tb, _ := fobj(r, "tarball")
			n, _ := fstr(tb, "name")
			tags[t] = t + "/" + n
			tagList = append(tagList, t)
		}
	}
	switch ex.Mode {
	case "archival":
		name, ok := tags[ex.Tag]
		if !ok {
			return "", fail("E_RELEASE_MISMATCH", "statement does not attest the requested release %s", ex.Tag)
		}
		if ex.TarballSha256 != "" {
			subs, _ := flist(st, "subject")
			for _, s := range subs {
				if n, _ := fstr(s, "name"); n == name {
					dg, _ := fobj(s, "digest")
					if v, _ := fstr(dg, "sha256"); v != ex.TarballSha256 {
						return "", fail("E_RELEASE_MISMATCH", "tarball digest differs from the expected digest")
					}
				}
			}
		}
		return ex.Tag, nil
	case "latest":
		if pred != PredRelease {
			return "", fail("E_RELEASE_MISMATCH", "latest-release mode needs a release statement, not a ledger")
		}
		t := tagList[0]
		var floor int64
		if ex.MinIndex != nil {
			floor = *ex.MinIndex
		}
		if state != nil && state.ReleaseHW != nil && *state.ReleaseHW > floor {
			floor = *state.ReleaseHW
		}
		if idx(t) < floor {
			return "", fail("E_RELEASE_ROLLBACK", "statement attests %s, older than the required minimum r%d", t, floor)
		}
		return t, nil
	}
	return "", fail("E_USAGE", "unknown release-binding mode %q", ex.Mode)
}
