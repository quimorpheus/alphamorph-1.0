// alphamorph-verify (Go lineage): independent verifier for AlphaMorph Research attestations. Go standard library + CIRCL
// (SLH-DSA). Same subcommands, flags, statuses and exit codes as python/alphamorph_verify.py:
//
//	alphamorph-verify trust      PINS --trust-dir DIR [--at T] [--state F] [--json]
//	alphamorph-verify release    PINS --trust-dir DIR --envelope F (--release rN | --latest [--min-release-index N])
//	                             (--tarball F | --tree DIR | --artifact NAME=F ... | --signature-only) [COMMON]
//	alphamorph-verify ledger     PINS --trust-dir DIR --envelope F [--release rN] [--tarball F ...] [--tarball-dir D]
//	                             [--tree DIR] [--identifiers F] [--ls-remote git|huggingface=F ...] [--signature-only] [COMMON]
//	alphamorph-verify checkpoint PINS --trust-dir DIR --log-dir D --policy F [--opening F ...] [--min-statements N]
//	                             [--signature-only] [COMMON]
//	alphamorph-verify checkpoint PINS --trust-dir DIR --envelope F [COMMON]
//	                             (envelope-only: ONE operational envelope, e.g. a discontinuity declaration -- signature,
//	                             schema and role only; no log, no openings; SIGNATURE_ONLY at best)
//	alphamorph-verify vectors FILE
//	alphamorph-verify version
//
// Exit: 0 ARTIFACT_VERIFIED / TRUST_RESOLVED, 4 SIGNATURE_ONLY, 3 STALE_REVOCATION_DATA, 1 FAIL, 2 usage.
package main

import (
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"runtime"
	"sort"
	"strings"
	"time"
)

const ToolVersion = "alphamorph-verify-go/1.0"

var (
	reTarball  = regexp.MustCompile(`^alphamorph-research-(r(?:0|[1-9][0-9]{0,5})(?:\.[1-9][0-9]{0,5})?)\.tar\.gz$`) // rN or rN.M
	reStmtFile = regexp.MustCompile(`^([0-9]{6})\.dsse\.json$`)
	reSHA1     = regexp.MustCompile(`^[0-9a-f]{40}$`)
)

type multi []string

func (m *multi) String() string     { return strings.Join(*m, ",") }
func (m *multi) Set(s string) error { *m = append(*m, s); return nil }

type usageErr struct{ msg string }

func (u *usageErr) Error() string { return u.msg }
func usagef(f string, a ...any) *usageErr {
	return &usageErr{fmt.Sprintf(f, a...)}
}

func main() { os.Exit(run(os.Args[1:])) }

func run(args []string) int {
	if len(args) == 0 {
		fmt.Fprintln(os.Stderr, "usage: alphamorph-verify {trust,release,ledger,checkpoint,paper,vectors,version} ...")
		return 2
	}
	var err error
	code := 0
	switch args[0] {
	case "version":
		fmt.Printf("%s (policy %s; %s; SLH-DSA: CIRCL; Ed25519/ML-DSA: Go standard library)\n", ToolVersion, Version, runtime.Version())
		return 0
	case "vectors":
		fl := flag.NewFlagSet("vectors", flag.ContinueOnError)
		backend := fl.String("backend", "default", "")
		if fl.Parse(reorder(args[1:])) != nil || fl.NArg() != 1 || *backend != "default" {
			fmt.Fprintln(os.Stderr, "usage error: vectors FILE")
			return 2
		}
		return runVectors(fl.Arg(0))
	case "trust", "release", "ledger", "checkpoint", "paper":
		code, err = subcommand(args[0], args[1:])
	default:
		fmt.Fprintln(os.Stderr, "usage error: unknown subcommand "+args[0])
		return 2
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "usage error: "+err.Error())
		return 2
	}
	return code
}

// reorder moves positional arguments after the flags (Go's flag package stops at the first positional argument).
func reorder(a []string) []string {
	var fl, pos []string
	for i := 0; i < len(a); i++ {
		if strings.HasPrefix(a[i], "-") {
			fl = append(fl, a[i])
			if !strings.Contains(a[i], "=") && i+1 < len(a) && a[i] != "--json" {
				fl = append(fl, a[i+1])
				i++
			}
		} else {
			pos = append(pos, a[i])
		}
	}
	return append(fl, pos...)
}

type opts struct {
	cmd                                                     string
	rootKid, trustFile, trustDir, at, state, envelope       string
	recov, artifacts, tarballs, lsRemote, openings, files   multi
	thr, minIdx, minStmts                                   int64
	release, expTar, tarball, tree, tarballDir, identifiers string
	logDir, policy, backend                                 string
	latest, sigOnly, allowStale, asJSON                     bool
}

func parseOpts(cmd string, args []string) (*opts, error) {
	o := &opts{cmd: cmd}
	fl := flag.NewFlagSet(cmd, flag.ContinueOnError)
	fl.SetOutput(io.Discard)
	fl.StringVar(&o.rootKid, "root-keyid", "", "")
	fl.Var(&o.recov, "recovery-keyid", "")
	fl.Int64Var(&o.thr, "recovery-threshold", 1, "")
	fl.StringVar(&o.trustFile, "trust-file", "", "")
	fl.StringVar(&o.trustDir, "trust-dir", "", "")
	fl.StringVar(&o.at, "at", "", "")
	fl.BoolVar(&o.asJSON, "json", false, "")
	fl.StringVar(&o.backend, "backend", "default", "")
	fl.StringVar(&o.state, "state", "", "")
	if cmd != "trust" {
		fl.BoolVar(&o.allowStale, "allow-stale-revocations", false, "")
	}
	switch cmd {
	case "release":
		fl.StringVar(&o.envelope, "envelope", "", "")
		fl.StringVar(&o.release, "release", "", "")
		fl.BoolVar(&o.latest, "latest", false, "")
		fl.Int64Var(&o.minIdx, "min-release-index", 0, "")
		fl.StringVar(&o.expTar, "expected-tarball-sha256", "", "")
		fl.StringVar(&o.tarball, "tarball", "", "")
		fl.StringVar(&o.tree, "tree", "", "")
		fl.Var(&o.artifacts, "artifact", "")
		fl.BoolVar(&o.sigOnly, "signature-only", false, "")
	case "ledger":
		fl.StringVar(&o.envelope, "envelope", "", "")
		fl.StringVar(&o.release, "release", "", "")
		fl.Var(&o.tarballs, "tarball", "")
		fl.StringVar(&o.tarballDir, "tarball-dir", "", "")
		fl.StringVar(&o.tree, "tree", "", "")
		fl.StringVar(&o.identifiers, "identifiers", "", "")
		fl.Var(&o.lsRemote, "ls-remote", "")
		fl.BoolVar(&o.sigOnly, "signature-only", false, "")
	case "paper":
		fl.StringVar(&o.envelope, "envelope", "", "")
		fl.Var(&o.files, "file", "")
		fl.Var(&o.artifacts, "artifact", "")
		fl.BoolVar(&o.sigOnly, "signature-only", false, "")
	case "checkpoint":
		fl.StringVar(&o.envelope, "envelope", "", "")
		fl.StringVar(&o.logDir, "log-dir", "", "")
		fl.StringVar(&o.policy, "policy", "", "")
		fl.Var(&o.openings, "opening", "")
		fl.Int64Var(&o.minStmts, "min-statements", 0, "")
		fl.BoolVar(&o.sigOnly, "signature-only", false, "")
	}
	if err := fl.Parse(args); err != nil {
		return nil, usagef("%v", err)
	}
	if fl.NArg() != 0 {
		return nil, usagef("unexpected argument %q", fl.Arg(0))
	}
	if o.backend != "default" {
		return nil, usagef("the Go lineage has one backend (default)")
	}
	if o.trustDir == "" {
		return nil, usagef("--trust-dir is required")
	}
	if (cmd == "release" || cmd == "ledger" || cmd == "paper") && o.envelope == "" {
		return nil, usagef("--envelope is required")
	}
	if cmd == "checkpoint" && o.envelope != "" && (o.logDir != "" || o.policy != "" || len(o.openings) != 0 || o.sigOnly || o.minStmts != 0) {
		return nil, usagef("--envelope (envelope-only mode) takes no --log-dir/--policy/--opening/--signature-only/--min-statements")
	}
	if cmd == "checkpoint" && o.envelope == "" && (o.logDir == "" || o.policy == "") {
		return nil, usagef("give --log-dir DIR --policy FILE (statement log), or --envelope FILE (one envelope: signature, schema, role only)")
	}
	if cmd == "release" && o.release != "" && o.latest {
		return nil, usagef("--release and --latest are mutually exclusive")
	}
	return o, nil
}

// ---------------------------------------------------------------- output
type out struct {
	Status, Scope, Code, Detail, Release string
	Verified, Unverified, Warnings       []string
	Rev                                  map[string]any
	Root                                 string
	Epoch                                int64
	Identifiers                          *[]string
	Statements                           *int
	StmtLog                              map[string]any
	Openings                             *[]string
	Kind                                 string
	Declaration                          map[string]any
	Paper                                map[string]any
}

func failOut(code, detail string) *out { return &out{Status: "FAIL", Code: code, Detail: detail} }

func fromResult(r *Result) *out {
	o := &out{Status: r.Status, Scope: r.Scope, Code: r.Code, Detail: r.Detail, Release: r.Release, Verified: r.Verified,
		Unverified: r.Unverified, Warnings: r.Warnings, Rev: r.Rev, Root: r.Root, Epoch: r.Epoch}
	if r.Status != "FAIL" && o.Unverified == nil {
		o.Unverified = []string{}
	}
	return o
}

type pinInfo struct {
	root, source, fileSha string
	recovery              []string
	thr                   int64
}

var exitFor = map[string]int{"ARTIFACT_VERIFIED": 0, "SIGNATURE_ONLY": 4, "STALE_REVOCATION_DATA": 3, "TRUST_RESOLVED": 0}

func exitCode(status string) int {
	if c, ok := exitFor[status]; ok {
		return c
	}
	return 1
}

func emit(o *out, pins *pinInfo, asJSON bool) int {
	m := map[string]any{"status": o.Status, "scope": nilIfEmpty(o.Scope), "code": o.Code, "detail": o.Detail,
		"release": nilIfEmpty(o.Release), "verified_subjects": orEmpty(o.Verified), "unverified_subjects": o.Unverified,
		"warnings": orEmpty(o.Warnings), "revocation": nil, "root": nilIfEmpty(o.Root), "root_epoch": nil,
		"pinned_root": nil, "pin_source": nil, "verifier": ToolVersion}
	if o.Rev != nil {
		m["revocation"] = o.Rev
	}
	if o.Root != "" {
		m["root_epoch"] = o.Epoch
	}
	if o.Identifiers != nil {
		m["verified_identifiers"] = orEmpty(*o.Identifiers)
	}
	if o.Statements != nil {
		m["statements"] = *o.Statements
		m["statement_log"] = o.StmtLog
		m["openings"] = orEmpty(*o.Openings)
	}
	if o.Kind != "" {
		m["kind"] = o.Kind
		if o.Declaration != nil {
			m["declaration"] = o.Declaration
		}
	}
	if o.Paper != nil {
		m["paper"] = o.Paper
	}
	if pins != nil {
		m["pinned_root"] = pins.root
		m["pin_source"] = pins.source
		if pins.fileSha != "" {
			m["pin_file_sha256"] = pins.fileSha
		}
	}
	if asJSON {
		b, _ := json.Marshal(m)
		fmt.Println(string(b))
	} else {
		fmt.Printf("%s %s %s\n", o.Status, o.Code, o.Detail)
		pr, ps := "None", "None"
		if pins != nil {
			pr, ps = pins.root, pins.source
		}
		rel := "None"
		if o.Release != "" {
			rel = o.Release
		}
		vs := strings.Join(o.Verified, ", ")
		if vs == "" {
			vs = "none"
		}
		fmt.Printf("pinned root: %s (%s) | release: %s | verified subjects: %s\n", pr, ps, rel, vs)
		if o.Identifiers != nil && len(*o.Identifiers) > 0 {
			fmt.Println("verified identifiers: " + strings.Join(*o.Identifiers, ", "))
		}
		if o.StmtLog != nil {
			fmt.Printf("statement log: size %d root %s\n", o.StmtLog["size"], o.StmtLog["root"])
		}
		if o.Paper != nil {
			t, _ := json.Marshal(o.Paper["title"])
			fmt.Printf("paper: %v v%v DOI %v (record %v, published %v) %s\n", o.Paper["id"], o.Paper["version"], o.Paper["doi"],
				o.Paper["record_id"], o.Paper["zenodo_publication_date"], string(t))
		}
		if o.Kind != "" {
			line := "statement kind: " + o.Kind
			if o.Declaration != nil {
				d, _ := json.Marshal(o.Declaration)
				line += " " + string(d)
			}
			fmt.Println(line)
		}
		if pins != nil && pins.source == "trust-file" {
			fmt.Printf("FIRST CONTACT: the root pin came from a TRUST file (sha256 %s). Compare the root fingerprint shown by "+
				"'trust' with independently published values (VERIFY.md section 2).\n", pins.fileSha)
		}
		for _, w := range o.Warnings {
			fmt.Println("warning: " + w)
		}
	}
	return exitCode(o.Status)
}

func nilIfEmpty(s string) any {
	if s == "" {
		return nil
	}
	return s
}
func orEmpty(s []string) []string {
	if s == nil {
		return []string{}
	}
	return s
}

// ---------------------------------------------------------------- pins, trust dir, state
func fingerprint(spki []byte) string {
	alg, _, f := spkiParse(spki)
	if f != nil {
		return ""
	}
	h := strings.ToUpper(sha256hex(spki))
	var g []string
	for i := 0; i < 64; i += 4 {
		g = append(g, h[i:i+4])
	}
	return strings.ToUpper(alg) + " " + strings.Join(g, " ")
}

func resolvePins(o *opts) (*pinInfo, *Fail, error) {
	if o.rootKid != "" && o.trustFile != "" {
		return nil, nil, usagef("give either --root-keyid (with --recovery-keyid) or --trust-file, not both")
	}
	if o.rootKid != "" {
		return &pinInfo{root: o.rootKid, source: "command-line", recovery: o.recov, thr: o.thr}, nil, nil
	}
	if o.trustFile == "" {
		return nil, nil, usagef("a root pin is required: --root-keyid sha256:<hex> or --trust-file ROOT.json")
	}
	if len(o.recov) > 0 {
		return nil, nil, usagef("--recovery-keyid cannot be combined with --trust-file (the TRUST file carries the recovery pins)")
	}
	raw, err := os.ReadFile(o.trustFile)
	if err != nil {
		return nil, nil, usagef("%v", err)
	}
	pi := &pinInfo{source: "trust-file", fileSha: sha256hex(raw), thr: 1}
	doc, f := strictLoads(raw, "E_ROOT_UNTRUSTED")
	if f != nil {
		return nil, f, nil
	}
	ss, ok := fstr(doc, "spki")
	if !ok {
		return nil, fail("E_ROOT_UNTRUSTED", "TRUST file has no root spki"), nil
	}
	spki, f := b64d(ss)
	if f != nil {
		return nil, f, nil
	}
	kid := Keyid(spki)
	k, _ := fstr(doc, "keyid")
	fp, _ := fstr(doc, "fingerprint")
	if k != kid || fp != fingerprint(spki) {
		return nil, fail("E_ROOT_UNTRUSTED", "TRUST file is self-inconsistent (keyid/fingerprint do not match its spki)"), nil
	}
	pi.root = kid
	if rv, has := field(doc, "recovery"); has && rv != nil {
		l, ok := rv.([]any)
		if !ok {
			return nil, fail("E_ROOT_UNTRUSTED", "TRUST file recovery list"), nil
		}
		for _, r := range l {
			if _, ok := obj(r); !ok {
				return nil, fail("E_ROOT_UNTRUSTED", "TRUST file recovery list"), nil
			}
		}
		for _, r := range l {
			sv, _ := field(r, "spki")
			rs, f := b64d(sv)
			if f != nil {
				return nil, f, nil
			}
			rk := Keyid(rs)
			k, _ := fstr(r, "keyid")
			bad := k != rk
			if fpv, has := field(r, "fingerprint"); has {
				if s, ok := fpv.(string); !ok || s != fingerprint(rs) {
					bad = true
				}
			}
			if bad {
				return nil, fail("E_ROOT_UNTRUSTED", "TRUST file recovery entry is self-inconsistent"), nil
			}
			pi.recovery = append(pi.recovery, rk)
		}
	}
	if tv, has := field(doc, "recovery_threshold"); has {
		n, ok := tv.(int64)
		if !ok {
			return nil, fail("E_ROOT_UNTRUSTED", "TRUST file recovery_threshold"), nil
		}
		pi.thr = n
	}
	return pi, nil, nil
}

func loadTrustDir(dir string, recov []string) ([]byte, [][]byte, [][]byte, *Fail, error) {
	if st, err := os.Stat(dir); err != nil || !st.IsDir() {
		return nil, nil, nil, nil, usagef("--trust-dir %s is not a directory", dir)
	}
	rootJ, err := os.ReadFile(filepath.Join(dir, "ROOT.json"))
	if err != nil {
		return nil, nil, nil, nil, usagef("%v", err)
	}
	rootV, f := strictLoads(rootJ, "E_ROOT_UNTRUSTED")
	if f != nil {
		return nil, nil, nil, f, nil
	}
	var rspki []byte
	if _, ok := obj(rootV); ok {
		if sv, has := field(rootV, "spki"); has {
			b, f := b64d(sv)
			if f != nil {
				return nil, nil, nil, fail("E_ROOT_UNTRUSTED", "ROOT.json spki is not base64"), nil
			}
			rspki = b
		}
	}
	pinned := map[string]bool{}
	for _, k := range recov {
		pinned[k] = true
	}
	var recSpki [][]byte
	if l, ok := flist(rootV, "recovery"); ok {
		for _, x := range l {
			sv, _ := field(x, "spki")
			if b, f := b64d(sv); f == nil && sv != nil && pinned[Keyid(b)] {
				recSpki = append(recSpki, b)
			}
		}
	}
	var envs [][]byte
	var paths []string
	filepath.WalkDir(dir, func(p string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() && strings.HasSuffix(d.Name(), ".dsse.json") {
			paths = append(paths, p)
		}
		return nil
	})
	sort.Strings(paths)
	for _, p := range paths {
		if b, e := os.ReadFile(p); e == nil {
			envs = append(envs, b)
		}
	}
	return rspki, recSpki, envs, nil, nil
}

type session struct {
	pins   *pinInfo
	ts     *TrustStore
	state  *State
	loaded []byte
}

// setup mirrors the Python driver: pins, trust directory, state. A *Fail is a FAIL result; an error is a usage error.
func setup(o *opts) (*session, *Fail, error) {
	s := &session{}
	pins, f, err := resolvePins(o)
	if err != nil || f != nil {
		return s, f, err
	}
	s.pins = pins
	rspki, recSpki, envs, f, err := loadTrustDir(o.trustDir, pins.recovery)
	if err != nil || f != nil {
		return s, f, err
	}
	if o.state != "" {
		b, err := os.ReadFile(o.state)
		switch {
		case err == nil:
			if _, f := strictLoads(b, "E_STATE_INVALID"); f != nil {
				return s, f, nil
			}
			st, f := ParseState(b)
			if f != nil {
				return s, f, nil
			}
			s.state = st
		case errors.Is(err, fs.ErrNotExist):
			s.state = NewState()
		default:
			return s, nil, usagef("%v", err)
		}
		n, f := normState(s.state)
		if f != nil {
			return s, f, nil
		}
		s.loaded, _ = json.Marshal(n)
	}
	s.ts = &TrustStore{PinnedRoot: pins.root, RootSpki: rspki, Envs: envs, PinnedRecovery: pins.recovery, RecoverySpki: recSpki,
		Threshold: pins.thr, State: s.state}
	return s, nil, nil
}

func (s *session) persist(path string, status string) int {
	if path == "" || s.state == nil || s.loaded == nil {
		return -1
	}
	now, _ := json.Marshal(s.state)
	if status == "FAIL" && string(now) == string(s.loaded) {
		return -1
	}
	if err := saveState(path, s.state); err != nil {
		var pr *postRenameError
		if errors.As(err, &pr) {
			fmt.Fprintf(os.Stderr, "state write: new state file installed but directory sync failed (%v); durability uncertain: inspect the state file and re-run\n", pr.err)
		} else {
			fmt.Fprintf(os.Stderr, "state write failed before install (%v); previous state file left unchanged\n", err)
		}
		return 2
	}
	return -1
}

func parseAt(s string) (time.Time, error) {
	if s == "" {
		return time.Now().UTC(), nil
	}
	t, f := parseUTC(s, "E_USAGE")
	if f != nil {
		return t, usagef("--at must be YYYY-MM-DDTHH:MM:SSZ")
	}
	return t, nil
}

// ---------------------------------------------------------------- subcommands
func subcommand(cmd string, args []string) (int, error) {
	o, err := parseOpts(cmd, args)
	if err != nil {
		return 2, err
	}
	switch cmd {
	case "release":
		if o.release == "" && !o.latest {
			return 2, usagef("choose --release rN (archival) or --latest")
		}
		if o.tarball == "" && len(o.artifacts) == 0 && o.tree == "" && !o.sigOnly {
			return 2, usagef("no artifact supplied: give --tarball/--artifact/--tree, or --signature-only")
		}
	case "ledger":
		if o.tree != "" && o.release == "" {
			return 2, usagef("--tree needs --release")
		}
		for _, s := range o.lsRemote {
			ch, _, ok := strings.Cut(s, "=")
			if !ok || (ch != "git" && ch != "huggingface") {
				return 2, usagef("--ls-remote needs git=FILE or huggingface=FILE")
			}
		}
		if o.tarballDir != "" {
			ents, err := os.ReadDir(o.tarballDir)
			if err != nil {
				return 2, usagef("%v", err)
			}
			var names []string
			for _, e := range ents {
				if reTarball.MatchString(e.Name()) {
					names = append(names, e.Name())
				}
			}
			sort.Strings(names)
			for _, n := range names {
				o.tarballs = append(o.tarballs, filepath.Join(o.tarballDir, n))
			}
		}
		for _, t := range o.tarballs {
			if !reTarball.MatchString(filepath.Base(t)) {
				return 2, usagef("ledger tarballs must be named alphamorph-research-rN[.M].tar.gz: %s", t)
			}
		}
		if len(o.tarballs) == 0 && o.tree == "" && o.identifiers == "" && len(o.lsRemote) == 0 && !o.sigOnly {
			return 2, usagef("nothing to compare: give --tarball/--tarball-dir/--tree/--identifiers/--ls-remote, or --signature-only")
		}
	case "checkpoint":
		if o.envelope == "" && len(o.openings) == 0 && !o.sigOnly {
			return 2, usagef("give --opening FILE (leaf opening with inclusion proof) or --signature-only")
		}
	case "paper":
		if len(o.files) == 0 && len(o.artifacts) == 0 && !o.sigOnly {
			return 2, usagef("no file supplied: give --file F (matched by base name) / --artifact NAME=F, or --signature-only")
		}
	}
	if cmd == "trust" {
		return cmdTrust(o)
	}
	var pol *evoPolicy
	var stmtFiles []string
	var openings []any
	if cmd == "checkpoint" && o.envelope == "" {
		if pol, err = loadPolicy(o.policy); err != nil {
			return 2, err
		}
		sdir := filepath.Join(o.logDir, "statements")
		ents, err := os.ReadDir(sdir)
		if err != nil {
			return 2, usagef("--log-dir must contain statements/NNNNNN.dsse.json")
		}
		for _, e := range ents {
			if reStmtFile.MatchString(e.Name()) {
				stmtFiles = append(stmtFiles, e.Name())
			}
		}
		sort.Strings(stmtFiles)
		for _, p := range o.openings {
			b, err := os.ReadFile(p)
			if err != nil {
				return 2, usagef("%v", err)
			}
			v, f := strictLoads(b, "E_USAGE")
			if f != nil {
				return 2, usagef("%s: %s", f.Code, f.Detail)
			}
			openings = append(openings, v)
		}
	}
	at, err := parseAt(o.at)
	if err != nil {
		return 2, err
	}
	s, f, err := setup(o)
	if err != nil {
		return 2, err
	}
	var r *out
	if f != nil {
		r = failOut(f.Code, f.Detail)
	} else {
		switch cmd {
		case "release":
			r, err = doRelease(o, s, at)
		case "ledger":
			r, err = doLedger(o, s, at)
		case "paper":
			r, err = doPaper(o, s, at)
		case "checkpoint":
			if o.envelope != "" {
				r, err = doCheckpointEnvelope(o, s, at)
			} else {
				r, err = doCheckpoint(o, s, at, pol, stmtFiles, openings)
			}
		}
		if err != nil {
			return 2, err
		}
	}
	rc := s.persist(o.state, r.Status)
	code := emit(r, s.pins, o.asJSON)
	if rc >= 0 {
		return rc, nil
	}
	return code, nil
}

func readFile(p string) ([]byte, error) {
	b, err := os.ReadFile(p)
	if err != nil {
		return nil, usagef("%v", err)
	}
	return b, nil
}

func doRelease(o *opts, s *session, at time.Time) (*out, error) {
	env, err := readFile(o.envelope)
	if err != nil {
		return nil, err
	}
	rq := &Request{Envelope: env, At: at, Expected: []string{PredRelease}, Artifacts: map[string][]byte{}, AllowStale: o.allowStale,
		TreeChecks: map[string]string{}}
	add := func(n string, b []byte) {
		if _, ok := rq.Artifacts[n]; !ok {
			rq.ArtifactOrder = append(rq.ArtifactOrder, n)
		}
		rq.Artifacts[n] = b
	}
	for _, a := range o.artifacts {
		n, p, ok := strings.Cut(a, "=")
		if !ok || n == "" {
			return nil, usagef("--artifact needs NAME=FILE")
		}
		b, err := readFile(p)
		if err != nil {
			return nil, err
		}
		add(n, b)
	}
	if o.tarball != "" {
		b, err := readFile(o.tarball)
		if err != nil {
			return nil, err
		}
		add(filepath.Base(o.tarball), b)
	}
	if o.release != "" {
		rq.ExpectRelease = &Expect{Mode: "archival", Tag: o.release, TarballSha256: o.expTar}
	} else {
		mi := o.minIdx
		rq.ExpectRelease = &Expect{Mode: "latest", MinIndex: &mi, TarballSha256: o.expTar}
	}
	if o.tree != "" {
		tag := o.release
		if tag == "" {
			if pt, payload, _, f := parseEnvelope(env); f == nil && pt == PTIntoto {
				if st, f := strictLoads(payload, "E_MALFORMED_PAYLOAD"); f == nil {
					pr, _ := fobj(st, "predicate")
					r, _ := fobj(pr, "release")
					tag, _ = fstr(r, "tag")
				}
			}
		}
		if !reTag.MatchString(tag) {
			return nil, usagef("--tree needs --release or a release statement naming its tag")
		}
		tsha, mraw, f := treeSha256(o.tree, tag)
		if f != nil {
			return failOut(f.Code, f.Detail), nil
		}
		mname := "releases/" + tag + "/EXPORT-MANIFEST.json"
		add(mname, mraw)
		rq.TreeChecks[mname] = tsha
	}
	return fromResult(Verify(s.ts, rq)), nil
}

func flatten(o *Obj, prefix string, out map[string]any) {
	for k, v := range o.M {
		switch x := v.(type) {
		case *Obj:
			flatten(x, prefix+k+".", out)
		case []any:
		default:
			out[prefix+k] = x
		}
	}
}

func parseLsRemote(channel string, raw []byte) map[string]map[string]string {
	keys := map[string][2]string{"git": {"git.tag_object", "git.commit"},
		"huggingface": {"published_on.huggingface.tag_object", "published_on.huggingface.tag_resolves_to_commit"}}[channel] // PQR-3 sec. 10 ledger schema
	out := map[string]map[string]string{}
	for _, ln := range strings.Split(strings.ToValidUTF8(string(raw), "\uFFFD"), "\n") {
		parts := strings.Fields(strings.TrimSpace(ln))
		if len(parts) != 2 || !reSHA1.MatchString(parts[0]) || !strings.HasPrefix(parts[1], "refs/tags/") {
			continue
		}
		ref := strings.TrimPrefix(parts[1], "refs/tags/")
		peeled := strings.HasSuffix(ref, "^{}")
		tag := strings.TrimSuffix(ref, "^{}")
		if out[tag] == nil {
			out[tag] = map[string]string{}
		}
		if peeled {
			out[tag][keys[1]] = parts[0]
		} else {
			out[tag][keys[0]] = parts[0]
		}
	}
	return out
}

func canonEq(a, b any) bool {
	x, e1 := Canon(a)
	y, e2 := Canon(b)
	return e1 == nil && e2 == nil && string(x) == string(y)
}

func jsonText(v any) string {
	b, err := Canon(v)
	if err != nil {
		return fmt.Sprintf("%v", v)
	}
	return string(b)
}

func doLedger(o *opts, s *session, at time.Time) (*out, error) {
	env, err := readFile(o.envelope)
	if err != nil {
		return nil, err
	}
	rq := &Request{Envelope: env, At: at, Expected: []string{PredLedger}, Artifacts: map[string][]byte{}, AllowStale: o.allowStale,
		TreeChecks: map[string]string{}}
	add := func(n string, b []byte) {
		if _, ok := rq.Artifacts[n]; !ok {
			rq.ArtifactOrder = append(rq.ArtifactOrder, n)
		}
		rq.Artifacts[n] = b
	}
	for _, t := range o.tarballs {
		b, err := readFile(t)
		if err != nil {
			return nil, err
		}
		tag := reTarball.FindStringSubmatch(filepath.Base(t))[1]
		add(tag+"/"+filepath.Base(t), b)
	}
	if o.tree != "" {
		tsha, mraw, f := treeSha256(o.tree, o.release)
		if f != nil {
			return failOut(f.Code, f.Detail), nil
		}
		mname := o.release + "/releases/" + o.release + "/EXPORT-MANIFEST.json"
		add(mname, mraw)
		rq.TreeChecks[mname] = tsha
	}
	observed := map[string]map[string]any{}
	if o.identifiers != "" {
		b, err := readFile(o.identifiers)
		if err != nil {
			return nil, err
		}
		doc, f := strictLoads(b, "E_USAGE")
		d, ok := obj(doc)
		if f == nil && ok {
			for _, k := range d.Keys {
				if _, ok := d.M[k].(*Obj); !ok {
					d = nil
					break
				}
			}
		}
		if f != nil || d == nil {
			return nil, usagef("--identifiers must be a JSON object {\"rN\": {\"identifier\": value}}")
		}
		for _, tag := range d.Keys {
			m := d.M[tag].(*Obj)
			if observed[tag] == nil {
				observed[tag] = map[string]any{}
			}
			for _, k := range m.Keys {
				observed[tag][k] = m.M[k]
			}
		}
	}
	lsObs := map[string]map[string]string{}
	for _, spec := range o.lsRemote {
		ch, p, _ := strings.Cut(spec, "=")
		b, err := readFile(p)
		if err != nil {
			return nil, err
		}
		for tag, m := range parseLsRemote(ch, b) {
			if lsObs[tag] == nil {
				lsObs[tag] = map[string]string{}
			}
			for k, v := range m {
				lsObs[tag][k] = v
			}
		}
	}
	if o.release != "" {
		rq.ExpectRelease = &Expect{Mode: "archival", Tag: o.release}
	}
	r := Verify(s.ts, rq)
	if r.Status == "FAIL" {
		return fromResult(r), nil
	}
	st, _ := strictLoads(r.Payload, "E_MALFORMED_PAYLOAD")
	pr, _ := fobj(st, "predicate")
	rl, _ := flist(pr, "releases")
	rels := map[string]map[string]any{}
	for _, x := range rl {
		tag, _ := fstr(x, "tag")
		m := map[string]any{}
		flatten(x.(*Obj), "", m)
		rels[tag] = m
	}
	warn := append([]string{}, r.Warnings...)
	for _, tag := range sortedMapKeys(lsObs) {
		if _, ok := rels[tag]; !ok || (o.release != "" && tag != o.release) {
			suffix := ""
			if o.release != "" {
				suffix = " request"
			}
			warn = append(warn, fmt.Sprintf("ls-remote tag %s is not a release of this ledger%s; ignored", tag, suffix))
			continue
		}
		for _, k := range sortedMapKeys(lsObs[tag]) {
			v := lsObs[tag][k]
			if ov, has := observed[tag][k]; has && !canonEq(ov, v) {
				return failOut("E_USAGE", fmt.Sprintf("conflicting observed values for %s %s", tag, k)), nil
			}
			if observed[tag] == nil {
				observed[tag] = map[string]any{}
			}
			observed[tag][k] = v
		}
	}
	ver := []string{}
	for _, tag := range sortedMapKeys(observed) {
		if _, ok := rels[tag]; !ok {
			return failOut("E_IDENTIFIER_MISMATCH", fmt.Sprintf("%s is not a release of this ledger", tag)), nil
		}
		if o.release != "" && tag != o.release {
			return failOut("E_IDENTIFIER_MISMATCH", fmt.Sprintf("%s is outside the requested release %s", tag, o.release)), nil
		}
		for _, k := range sortedMapKeys(observed[tag]) {
			lv, has := rels[tag][k]
			if !has {
				return failOut("E_IDENTIFIER_MISMATCH", fmt.Sprintf("%s %s is not an identifier attested by the ledger", tag, k)), nil
			}
			if !canonEq(lv, observed[tag][k]) {
				return failOut("E_IDENTIFIER_MISMATCH", fmt.Sprintf("%s %s: ledger %s, observed %s", tag, k, jsonText(lv), jsonText(observed[tag][k]))), nil
			}
			ver = append(ver, tag+":"+k)
		}
	}
	res := fromResult(r)
	res.Warnings = warn
	res.Identifiers = &ver
	if len(ver) > 0 && res.Scope == "SIGNATURE_ONLY" {
		res.Scope = "ARTIFACT_VERIFIED"
		if res.Status == "SIGNATURE_ONLY" {
			res.Status = "ARTIFACT_VERIFIED"
		}
	}
	return res, nil
}

func loadPolicy(path string) (*evoPolicy, error) {
	b, err := readFile(path)
	if err != nil {
		return nil, err
	}
	bad := usagef("--policy must be {\"origin\": str, \"families\": {family: {\"mode\", \"kind\"}}, \"keyset_ids\": [..]|null}")
	v, f := strictLoads(b, "E_USAGE")
	d, ok := obj(v)
	if f != nil || !ok {
		return nil, bad
	}
	for k := range d.M {
		if k != "origin" && k != "families" && k != "keyset_ids" {
			return nil, bad
		}
	}
	origin, ok := fstr(d, "origin")
	fams, ok2 := fobj(d, "families")
	if !ok || !ok2 || len(fams.M) == 0 {
		return nil, bad
	}
	p := &evoPolicy{Origin: origin, Families: map[string][2]string{}}
	for k, fv := range fams.M {
		fo, ok := fv.(*Obj)
		if !ok || !setEq(fo, []string{"mode", "kind"}) {
			return nil, bad
		}
		m, ok1 := fo.M["mode"].(string)
		kd, ok2 := fo.M["kind"].(string)
		if !ok1 || !ok2 {
			return nil, bad
		}
		p.Families[k] = [2]string{m, kd}
	}
	if kv, has := d.M["keyset_ids"]; has && kv != nil {
		l, ok := kv.([]any)
		if !ok {
			return nil, bad
		}
		p.KeysetIDs = map[string]bool{}
		for _, x := range l {
			s, ok := x.(string)
			if !ok {
				return nil, bad
			}
			p.KeysetIDs[s] = true
		}
	}
	return p, nil
}

func hex64(v any) bool { s, ok := v.(string); return ok && reHex64.MatchString(s) }

func proofOK(v any) (map[string][]string, bool) {
	d, ok := obj(v)
	if !ok {
		return nil, false
	}
	out := map[string][]string{}
	for k, x := range d.M {
		e, ok := x.(*Obj)
		if !ok || !setEq(e, []string{"from", "to", "consistency"}) {
			return nil, false
		}
		_, a := e.M["from"].(int64)
		_, b := e.M["to"].(int64)
		l, c := e.M["consistency"].([]any)
		if !a || !b || !c {
			return nil, false
		}
		var hs []string
		for _, h := range l {
			if !hex64(h) {
				return nil, false
			}
			hs = append(hs, h.(string))
		}
		out[k] = hs
	}
	return out, true
}

func openingOK(v any) (*opening, bool) {
	d, ok := obj(v)
	if !ok {
		return nil, false
	}
	o := &opening{}
	var ok1, ok2, ok3 bool
	o.LogID, ok1 = fstr(d, "log_id")
	o.Seq, ok2 = fint(d, "seq")
	o.Size, ok3 = fint(d, "size")
	if !ok1 || !ok2 || !ok3 || o.Seq < 0 || o.Size <= o.Seq {
		return nil, false
	}
	rh, _ := field(d, "row_hash")
	if !hex64(rh) {
		return nil, false
	}
	o.RowHash = rh.(string)
	if sv, has := field(d, "salt"); has && sv != nil {
		if !hex64(sv) {
			return nil, false
		}
		s := sv.(string)
		o.Salt = &s
	}
	pl, ok := flist(d, "proof")
	if !ok {
		return nil, false
	}
	for _, x := range pl {
		if !hex64(x) {
			return nil, false
		}
		o.Proof = append(o.Proof, x.(string))
	}
	if rv, has := field(d, "row"); has && rv != nil {
		ro, ok := rv.(*Obj)
		if !ok {
			return nil, false
		}
		o.Row = ro
	}
	return o, true
}

func rowOK(kind string, row *Obj) bool {
	if row == nil {
		return true
	}
	switch kind {
	case "chain":
		_, a := row.M["prev"].(string)
		_, b := row.M["body"].(string)
		return setEq(row, []string{"prev", "body"}) && a && b
	case "rowlog":
		sid, a := row.M["source_id"].(int64)
		return setEq(row, []string{"source_id", "row_sha"}) && a && sid >= 0 && hex64(row.M["row_sha"])
	}
	return false
}

// doCheckpointEnvelope: envelope-only mode. ONE operational (checkpoint-predicate) envelope -- a checkpoint statement or a
// PQR-4 discontinuity declaration -- checked for signature, trust chain, role ceiling and statement schema (ValidateStatement,
// including the declaration shape: closed_instance, successor, and bridged / predecessor_rows_carried / history_inferred all
// false). No statement log, no consistency proofs, no openings: SIGNATURE_ONLY at best.
// doPaper: a separately published paper / reproduction package (paper:v1). --file is matched to a subject by its base name.
func doPaper(o *opts, s *session, at time.Time) (*out, error) {
	env, err := readFile(o.envelope)
	if err != nil {
		return nil, err
	}
	rq := &Request{Envelope: env, At: at, Expected: []string{PredPaper}, Artifacts: map[string][]byte{}, AllowStale: o.allowStale,
		TreeChecks: map[string]string{}}
	add := func(n string, b []byte) {
		if _, ok := rq.Artifacts[n]; !ok {
			rq.ArtifactOrder = append(rq.ArtifactOrder, n)
		}
		rq.Artifacts[n] = b
	}
	for _, a := range o.artifacts {
		n, p, ok := strings.Cut(a, "=")
		if !ok || n == "" {
			return nil, usagef("--artifact needs NAME=FILE")
		}
		b, err := readFile(p)
		if err != nil {
			return nil, err
		}
		add(n, b)
	}
	for _, p := range o.files {
		b, err := readFile(p)
		if err != nil {
			return nil, err
		}
		add(filepath.Base(p), b)
	}
	r := Verify(s.ts, rq)
	res := fromResult(r)
	if r.Status == "FAIL" {
		return res, nil
	}
	st, f := parseCanonical(r.Payload, "E_STATEMENT")
	if f != nil {
		return failOut(f.Code, f.Detail), nil
	}
	p, _ := fobj(st, "predicate")
	pp, _ := fobj(p, "paper")
	res.Paper = map[string]any{}
	for _, k := range []string{"id", "version", "title", "publisher", "doi", "concept_doi", "record_id", "zenodo_publication_date", "authorship"} {
		if v, ok := field(pp, k); ok {
			res.Paper[k] = v
		} else {
			res.Paper[k] = nil
		}
	}
	return res, nil
}

func doCheckpointEnvelope(o *opts, s *session, at time.Time) (*out, error) {
	env, err := readFile(o.envelope)
	if err != nil {
		return nil, err
	}
	r := Verify(s.ts, &Request{Envelope: env, At: at, Expected: []string{PredCheckpoint}, Artifacts: map[string][]byte{},
		AllowStale: o.allowStale, TreeChecks: map[string]string{}})
	if r.Status == "FAIL" {
		return fromResult(r), nil
	}
	st, f := parseCanonical(r.Payload, "E_STATEMENT")
	if f != nil {
		return failOut(f.Code, f.Detail), nil
	}
	p, _ := fobj(st, "predicate")
	subs, _ := flist(st, "subject")
	var names []string
	for _, sb := range subs {
		n, _ := fstr(sb, "name")
		names = append(names, n)
	}
	sort.Strings(names)
	res := &out{Status: r.Status, Scope: "SIGNATURE_ONLY", Code: "OK", Detail: r.Detail, Verified: []string{}, Unverified: names,
		Warnings: r.Warnings, Rev: r.Rev, Root: r.Root, Epoch: r.Epoch, Kind: "checkpoint"}
	if k, ok := fstr(p, "kind"); ok && k == DeclarationKind {
		ci, _ := fobj(p, "closed_instance")
		su, _ := fobj(p, "successor")
		id, _ := fstr(p, "declaration_id")
		clid, _ := fstr(ci, "log_id")
		fsz, _ := fint(ci, "final_size")
		fr, _ := fstr(ci, "final_root")
		slid, _ := fstr(su, "log_id")
		res.Kind = k
		res.Declaration = map[string]any{"declaration_id": id, "closed_log_id": clid, "final_size": fsz, "final_root": fr,
			"successor_log_id": slid, "bridged": false, "predecessor_rows_carried": false, "history_inferred": false}
	}
	return res, nil
}

func doCheckpoint(o *opts, s *session, at time.Time, pol *evoPolicy, files []string, openings []any) (*out, error) {
	if len(files) == 0 {
		return failOut("E_LOG_INVALID", "no statements"), nil
	}
	for i, f := range files {
		if f != fmt.Sprintf("%06d.dsse.json", i) {
			return failOut("E_LOG_INVALID", fmt.Sprintf("statement files are not contiguous from 000000: missing %06d", i)), nil
		}
	}
	if int64(len(files)) < o.minStmts {
		return failOut("E_LOG_ROLLBACK", fmt.Sprintf("%d statements, fewer than the required minimum %d", len(files), o.minStmts)), nil
	}
	sdir := filepath.Join(o.logDir, "statements")
	var payloads [][]byte
	stale := false
	var warn []string
	var last *Result
	for i, f := range files {
		env, err := readFile(filepath.Join(sdir, f))
		if err != nil {
			return nil, err
		}
		r := Verify(s.ts, &Request{Envelope: env, At: at, Expected: []string{PredCheckpoint}, Artifacts: map[string][]byte{},
			AllowStale: o.allowStale, TreeChecks: map[string]string{}})
		if r.Status == "FAIL" {
			return failOut(r.Code, fmt.Sprintf("statement %d: %s", i, r.Detail)), nil
		}
		stale = stale || r.Status == "STALE_REVOCATION_DATA"
		for _, w := range r.Warnings {
			warn = append(warn, fmt.Sprintf("statement %d: %s", i, w))
		}
		payloads = append(payloads, r.Payload)
		last = r
	}
	proofs := map[int]map[string][]string{}
	for i := range files {
		p := filepath.Join(o.logDir, "proofs", fmt.Sprintf("%06d.json", i))
		b, err := os.ReadFile(p)
		if err != nil {
			continue
		}
		v, f := strictLoads(b, "E_LOG_INVALID")
		pj, ok := proofOK(v)
		if f != nil || !ok {
			return failOut("E_LOG_INVALID", fmt.Sprintf("proofs/%06d.json is malformed", i)), nil
		}
		proofs[i] = pj
	}
	lr := VerifyLog(payloads, proofs, pol)
	if lr.Status == "FAIL" {
		p := lr.Problems[0]
		return failOut("E_LOG_INVALID", fmt.Sprintf("statement %d: %s", p.I, p.Code)), nil
	}
	if lr.Status != "PASS" {
		u := lr.Unverified[0]
		return failOut("E_LOG_UNVERIFIED_CONSISTENCY", fmt.Sprintf("statement %d: no consistency proof for %s %d -> %d", u.I, u.Log, u.S1, u.S2)), nil
	}
	var stmts []*Obj
	for _, p := range payloads {
		st, _ := parseEvo(p)
		stmts = append(stmts, st)
	}
	verified, opened := []string{}, []string{}
	for _, ov := range openings {
		op, ok := openingOK(ov)
		if !ok {
			return failOut("E_OPENING_INVALID", "malformed opening"), nil
		}
		idx := -1
		var fam *Obj
		for i := len(stmts) - 1; i >= 0 && idx < 0; i-- {
			pr, _ := fobj(stmts[i], "predicate")
			fl, _ := flist(pr, "families")
			for _, fv := range fl {
				f := fv.(*Obj)
				if lid, _ := fstr(f, "log_id"); lid == op.LogID {
					if sz, _ := fint(f, "size"); sz == op.Size && pyEq(f.M["status"], "normal") {
						idx, fam = i, f
					}
					break
				}
			}
		}
		if idx < 0 {
			return failOut("E_OPENING_INVALID", fmt.Sprintf("no signed checkpoint attests %s at size %d", op.LogID, op.Size)), nil
		}
		kind, _ := fstr(fam, "kind")
		mode, _ := fstr(fam, "mode")
		if !rowOK(kind, op.Row) || (mode == "salted") != (op.Salt != nil) {
			return failOut("E_OPENING_INVALID", fmt.Sprintf("opening does not match the family kind/mode of %s", op.LogID)), nil
		}
		if !verifyDisclosure(op, stmts[idx]) {
			return failOut("E_OPENING_INVALID", fmt.Sprintf("inclusion proof for %s seq %d does not verify against statement %d", op.LogID, op.Seq, idx)), nil
		}
		pr, _ := fobj(stmts[idx], "predicate")
		origin, _ := fstr(pr, "origin")
		name := fmt.Sprintf("%s/%s@%d", origin, op.LogID, op.Size)
		dup := false
		for _, v := range verified {
			dup = dup || v == name
		}
		if !dup {
			verified = append(verified, name)
		}
		opened = append(opened, fmt.Sprintf("%s:%d@%d", op.LogID, op.Seq, op.Size))
	}
	sort.Strings(verified)
	sort.Strings(opened)
	vset := map[string]bool{}
	for _, v := range verified {
		vset[v] = true
	}
	unv := []string{}
	subs, _ := flist(stmts[len(stmts)-1], "subject")
	for _, sv := range subs {
		if n, _ := fstr(sv, "name"); !vset[n] {
			unv = append(unv, n)
		}
	}
	sort.Strings(unv)
	scope := "SIGNATURE_ONLY"
	if len(verified) > 0 {
		scope = "ARTIFACT_VERIFIED"
	}
	status := scope
	if stale {
		status = "STALE_REVOCATION_DATA"
	}
	n := len(payloads)
	size, root := statementLogRoot(payloads)
	return &out{Status: status, Scope: scope, Code: "OK", Verified: verified, Unverified: unv, Warnings: warn, Rev: last.Rev,
		Root: last.Root, Epoch: last.Epoch, Statements: &n, StmtLog: map[string]any{"size": size, "root": root}, Openings: &opened}, nil
}

// ---------------------------------------------------------------- state write, release tree, vectors (unchanged semantics)

// postRenameError: the new state file is already installed (rename done) but the directory sync failed.
type postRenameError struct{ err error }

func (e *postRenameError) Error() string { return "post-rename directory sync: " + e.err.Error() }

// saveState: atomic, durable write. Unique temp file in the same directory (0600), write, Sync (F_FULLFSYNC on darwin), rename
// over the target, Sync the directory. An error BEFORE the rename leaves the previous state file untouched; an error AFTER
// the rename (directory open/sync) is returned as *postRenameError: the new file is installed, durability is uncertain.
func saveState(path string, st *State) error {
	b, err := json.MarshalIndent(st, "", " ")
	if err != nil {
		return err
	}
	abs, err := filepath.Abs(path)
	if err != nil {
		return err
	}
	dir := filepath.Dir(abs)
	f, err := os.CreateTemp(dir, "."+filepath.Base(abs)+".*.tmp")
	if err != nil {
		return err
	}
	tmp, done := f.Name(), false
	defer func() {
		if !done {
			f.Close()
			os.Remove(tmp)
		}
	}()
	if err = f.Chmod(0o600); err != nil {
		return err
	}
	if _, err = f.Write(append(b, '\n')); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	if err = os.Rename(tmp, abs); err != nil {
		return err
	}
	done = true
	d, err := os.Open(dir)
	if err != nil {
		return &postRenameError{err}
	}
	defer d.Close()
	if err = d.Sync(); err != nil {
		return &postRenameError{err}
	}
	return nil
}

// treeSha256 mirrors verify_release.py: listed files hash as listed; no unlisted file except the manifest, *.sig, *.pyc and
// .git/__pycache__/scratch directories; returns the recomputed tree sha256 and the manifest bytes.
func treeSha256(root, tag string) (string, []byte, *Fail) {
	manRel := "releases/" + tag + "/EXPORT-MANIFEST.json"
	raw, err := os.ReadFile(filepath.Join(root, manRel))
	if err != nil {
		return "", nil, fail("E_TREE_MISMATCH", "manifest missing")
	}
	var man struct {
		Files map[string]string `json:"files"`
		Tree  string            `json:"tree_sha256"`
	}
	if json.Unmarshal(raw, &man) != nil || man.Files == nil {
		return "", nil, fail("E_TREE_MISMATCH", "manifest has no valid files map")
	}
	for rel, h := range man.Files {
		if !reHex64.MatchString(h) {
			return "", nil, fail("E_TREE_MISMATCH", "manifest has no valid files map")
		}
		for _, part := range strings.Split(rel, "/") {
			if part == ".." {
				return "", nil, fail("E_TREE_MISMATCH", "missing: %s", rel)
			}
		}
		b, err := os.ReadFile(filepath.Join(root, rel))
		if err != nil {
			return "", nil, fail("E_TREE_MISMATCH", "missing: %s", rel)
		}
		if sha256hex(b) != h {
			return "", nil, fail("E_TREE_MISMATCH", "hash differs: %s", rel)
		}
	}
	var extra *Fail
	filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
		if err != nil || extra != nil {
			return nil
		}
		if d.IsDir() {
			if p != root && (d.Name() == ".git" || d.Name() == "__pycache__" || d.Name() == "scratch") {
				return filepath.SkipDir
			}
			return nil
		}
		rel, _ := filepath.Rel(root, p)
		rel = filepath.ToSlash(rel)
		if _, ok := man.Files[rel]; rel != manRel && !strings.HasSuffix(rel, ".pyc") && !strings.HasSuffix(rel, ".sig") && !ok {
			extra = fail("E_TREE_MISMATCH", "not in manifest: %s", rel)
		}
		return nil
	})
	if extra != nil {
		return "", nil, extra
	}
	keys := make([]string, 0, len(man.Files))
	for k := range man.Files {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var sb strings.Builder
	for _, k := range keys {
		fmt.Fprintf(&sb, "%s %s\n", k, man.Files[k])
	}
	tree := sha256hex([]byte(sb.String()))
	if tree != man.Tree {
		return "", nil, fail("E_TREE_MISMATCH", "tree sha256 does not match the manifest's own value")
	}
	return tree, raw, nil
}

type vecAnchors struct {
	RootKeyid    string   `json:"root_keyid"`
	RootSpki     string   `json:"root_spki"`
	RecoveryKids []string `json:"recovery_keyids"`
	RecoverySpki []string `json:"recovery_spki"`
	Threshold    *int64   `json:"recovery_threshold"`
}

type vecCase struct {
	ID            string                        `json:"id"`
	Anchors       vecAnchors                    `json:"anchors"`
	Trust         []string                      `json:"trust"`
	State         json.RawMessage               `json:"state"`
	ExpectedState json.RawMessage               `json:"expected_state"`
	MinRev        int64                         `json:"min_revocation_serial"`
	Envelope      json.RawMessage               `json:"envelope"`
	At            string                        `json:"at"`
	ExpectedPreds []string                      `json:"expected_predicates"`
	Artifacts     json.RawMessage               `json:"artifacts"`
	ExpDigests    map[string]map[string]string  `json:"expected_subject_digests"`
	AllowStale    bool                          `json:"allow_stale"`
	ExpectRelease *Expect                       `json:"expect_release"`
	Expected      struct{ Status, Code string } `json:"expected"`
}

type vecScenario struct {
	ID      string          `json:"id"`
	Anchors vecAnchors      `json:"anchors"`
	State   json.RawMessage `json:"state"`
	Steps   []vecCase       `json:"steps"`
}

func runCase(c vecCase, objects map[string]json.RawMessage) (*Result, *State, error) {
	ts := &TrustStore{PinnedRoot: c.Anchors.RootKeyid, MinRevSerial: c.MinRev, PinnedRecovery: c.Anchors.RecoveryKids, Threshold: 1}
	ts.RootSpki, _ = base64.StdEncoding.DecodeString(c.Anchors.RootSpki)
	if c.Anchors.Threshold != nil {
		ts.Threshold = *c.Anchors.Threshold
	}
	for _, s := range c.Anchors.RecoverySpki {
		b, _ := base64.StdEncoding.DecodeString(s)
		ts.RecoverySpki = append(ts.RecoverySpki, b)
	}
	for _, r := range c.Trust {
		ts.Envs = append(ts.Envs, []byte(objects[r]))
	}
	if len(c.State) > 0 && string(c.State) != "null" {
		ts.State = &State{}
		if json.Unmarshal(c.State, ts.State) != nil {
			return nil, nil, fmt.Errorf("bad state in %s", c.ID)
		}
	}
	var env []byte
	var s string
	if json.Unmarshal(c.Envelope, &s) == nil {
		if strings.HasPrefix(s, "ref:") {
			env = []byte(objects[s[4:]])
		} else {
			env = []byte(s)
		}
	}
	at, _ := time.Parse("2006-01-02T15:04:05Z", c.At)
	rq := &Request{Envelope: env, At: at, Expected: c.ExpectedPreds, Artifacts: map[string][]byte{}, ExpectedDigests: c.ExpDigests,
		AllowStale: c.AllowStale, ExpectRelease: c.ExpectRelease}
	if len(rq.Expected) == 0 {
		rq.Expected = []string{PredRelease, PredLedger}
	}
	if len(c.Artifacts) > 0 {
		av, _ := ParseStrict(c.Artifacts)
		if o, ok := av.(*Obj); ok {
			for _, k := range o.Keys {
				b, _ := base64.StdEncoding.DecodeString(o.M[k].(string))
				rq.ArtifactOrder = append(rq.ArtifactOrder, k)
				rq.Artifacts[k] = b
			}
		}
	}
	return Verify(ts, rq), ts.State, nil
}

func caseOK(c vecCase, r *Result, st *State) bool {
	ok := r.Status == c.Expected.Status && r.Code == c.Expected.Code
	if ok && len(c.ExpectedState) > 0 && string(c.ExpectedState) != "null" {
		var want, got any
		json.Unmarshal(c.ExpectedState, &want)
		b, _ := json.Marshal(st)
		json.Unmarshal(b, &got)
		ok = reflect.DeepEqual(want, got)
	}
	return ok
}

func report(id string, ok bool, c vecCase, r *Result) {
	mark, extra := "ok", ""
	if !ok {
		mark = "FAIL"
		extra = fmt.Sprintf("  expected %s %s; detail: %s", c.Expected.Status, c.Expected.Code, r.Detail)
	}
	fmt.Printf("%-4s %-58s %-22s %s%s\n", mark, id, r.Status, r.Code, extra)
}

func runVectors(path string) int {
	raw, err := os.ReadFile(path)
	if err != nil {
		fmt.Fprintln(os.Stderr, "usage error: "+err.Error())
		return 2
	}
	var doc struct {
		Objects   map[string]json.RawMessage `json:"objects"`
		Cases     []vecCase                  `json:"cases"`
		Scenarios []vecScenario              `json:"scenarios"`
	}
	if err := json.Unmarshal(raw, &doc); err != nil {
		fmt.Fprintln(os.Stderr, "usage error: "+err.Error())
		return 2
	}
	bad, n := 0, 0
	for _, c := range doc.Cases {
		r, st, err := runCase(c, doc.Objects)
		if err != nil {
			fmt.Fprintln(os.Stderr, "usage error: "+err.Error())
			return 2
		}
		ok := caseOK(c, r, st)
		if !ok {
			bad++
		}
		n++
		report(c.ID, ok, c, r)
	}
	for _, sc := range doc.Scenarios {
		persisted := []byte(sc.State)
		if len(persisted) == 0 || string(persisted) == "null" {
			persisted, _ = json.Marshal(NewState())
		}
		for i, c := range sc.Steps {
			c.Anchors, c.State = sc.Anchors, json.RawMessage(persisted)
			r, st, err := runCase(c, doc.Objects)
			if err != nil {
				fmt.Fprintln(os.Stderr, "usage error: "+err.Error())
				return 2
			}
			persisted, _ = json.Marshal(st)
			ok := caseOK(c, r, st)
			if !ok {
				bad++
			}
			n++
			report(fmt.Sprintf("%s/%d-%s", sc.ID, i+1, c.ID), ok, c, r)
		}
	}
	fmt.Printf("%d cases, %d mismatches (%s)\n", n, bad, Version)
	if bad != 0 {
		return 1
	}
	return 0
}

var _ = hex.EncodeToString
