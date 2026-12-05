// `trust` subcommand: pinned root / recovery fingerprints, current root, delegations, revocation state.
package main

import (
	"encoding/base64"
	"encoding/json"
	"fmt"
	"sort"
	"time"
)

func cmdTrust(o *opts) (int, error) {
	at, err := parseAt(o.at)
	if err != nil {
		return 2, err
	}
	s, f, err := setup(o)
	if err != nil {
		return 2, err
	}
	var r map[string]any
	if f != nil {
		r = map[string]any{"status": "FAIL", "code": f.Code, "detail": f.Detail}
	} else {
		r = trustReport(s.ts, at)
	}
	r["verifier"] = ToolVersion
	if s.pins != nil {
		if _, ok := r["pinned_root"]; !ok {
			r["pinned_root"] = map[string]any{"keyid": s.pins.root}
		}
		r["pin_source"] = s.pins.source
		if s.pins.fileSha != "" {
			r["pin_file_sha256"] = s.pins.fileSha
		}
	}
	if o.asJSON {
		b, _ := json.Marshal(r)
		fmt.Println(string(b))
	} else {
		printTrust(r)
	}
	st, _ := r["status"].(string)
	return exitCode(st), nil
}

func trustReport(ts *TrustStore, at time.Time) map[string]any {
	var pfp any
	if Keyid(ts.RootSpki) == ts.PinnedRoot {
		pfp = fingerprint(ts.RootSpki)
	}
	rec := []any{}
	for _, s := range ts.RecoverySpki {
		rec = append(rec, map[string]any{"keyid": Keyid(s), "fingerprint": fingerprint(s)})
	}
	pins := append([]string{}, ts.PinnedRecovery...)
	sort.Strings(pins)
	out := map[string]any{"pinned_root": map[string]any{"keyid": ts.PinnedRoot, "fingerprint": pfp}, "recovery": rec,
		"recovery_pins": pins, "recovery_threshold": ts.Threshold}
	v, f := LoadTrust(ts, at)
	if f != nil {
		out["status"], out["code"], out["detail"] = "FAIL", f.Code, f.Detail
		return out
	}
	ns := v.newState
	curSpki, _ := base64.StdEncoding.DecodeString(ns.CurrentRoot.Spki)
	dl := []any{}
	for _, ks := range sortedMapKeys(v.delegations) {
		d := v.delegations[ks]
		st := d.st
		nbS, _ := fstr(st, "not_before")
		naS, _ := fstr(st, "not_after")
		ia, _ := fstr(st, "issued_at")
		nb, _ := parseUTC(nbS, "E_TRUST_INVALID")
		na, _ := parseUTC(naS, "E_TRUST_INVALID")
		status := "valid"
		if at.After(na) {
			status = "expired"
		} else if at.Before(nb) {
			status = "not-yet-valid"
		}
		kl, _ := flist(st, "keys")
		kids := map[string]bool{}
		type kv struct{ alg, kid, fp string }
		var keys []kv
		for _, k := range kl {
			a, _ := fstr(k, "alg")
			kid, _ := fstr(k, "keyid")
			sp, _ := fstr(k, "spki")
			b, _ := b64d(sp)
			kids[kid] = true
			keys = append(keys, kv{a, kid, fingerprint(b)})
		}
		sort.Slice(keys, func(i, j int) bool { return keys[i].kid < keys[j].kid })
		for _, e := range v.revEntries {
			if (e.IDType == "keyset_id" && e.ID == ks) || (e.IDType == "keyid" && kids[e.ID]) {
				status = "revoked:" + e.Reason
				break
			}
		}
		if v.reused[ks] {
			status = "invalid"
		}
		var kout []any
		for _, k := range keys {
			kout = append(kout, map[string]any{"alg": k.alg, "keyid": k.kid, "fingerprint": k.fp})
		}
		sc, _ := fobj(st, "scope")
		pl, _ := flist(sc, "predicate_types")
		var pts []string
		for _, x := range pl {
			if s, ok := x.(string); ok {
				pts = append(pts, s)
			}
		}
		sort.Strings(pts)
		role, _ := fstr(st, "role")
		serial, _ := fint(st, "serial")
		dl = append(dl, map[string]any{"keyset_id": ks, "role": role, "serial": serial, "issued_at": ia, "not_before": nbS,
			"not_after": naS, "predicate_types": orEmpty(pts), "keys": kout, "status": status, "sealed_payloads": len(v.seals[ks])})
	}
	others := map[string]bool{}
	for ks := range v.bad {
		others[ks] = true
	}
	for ks := range v.rolledBack {
		others[ks] = true
	}
	for _, ks := range sortedKeys(others) {
		if _, ok := v.delegations[ks]; ok {
			continue
		}
		st := "invalid"
		if _, rb := v.rolledBack[ks]; rb {
			st = "rolled-back"
		}
		dl = append(dl, map[string]any{"keyset_id": ks, "status": st})
	}
	entries := []any{}
	for _, e := range v.revEntries {
		sv := append([]string{}, e.StillValid...)
		sort.Strings(sv)
		entries = append(entries, map[string]any{"id_type": e.IDType, "id": e.ID, "reason": e.Reason, "revoked_at": e.RevokedAt,
			"still_valid_payload_sha256": sv})
	}
	ser, _ := fint(v.rev, "serial")
	ia, _ := fstr(v.rev, "issued_at")
	nu, _ := fstr(v.rev, "next_update")
	status := "TRUST_RESOLVED"
	if !v.revFresh {
		status = "STALE_REVOCATION_DATA"
	}
	retired := sortedMapKeys(ns.Retired)
	denied := append([]string{}, ns.Denied...)
	sort.Strings(denied)
	out["status"], out["code"], out["detail"] = status, "OK", ""
	out["current_root"] = map[string]any{"keyid": v.root, "fingerprint": fingerprint(curSpki), "epoch": v.epoch}
	out["retired_roots"] = orEmpty(retired)
	out["denied_roots"] = orEmpty(denied)
	out["delegations"] = dl
	out["revocation"] = map[string]any{"root": v.root, "serial": ser, "issued_at": ia, "next_update": nu, "fresh": v.revFresh,
		"entries": entries}
	out["evaluated_at"] = at.UTC().Format("2006-01-02T15:04:05Z")
	return out
}

func printTrust(r map[string]any) {
	fmt.Printf("%v %v %v\n", r["status"], r["code"], r["detail"])
	pr, _ := r["pinned_root"].(map[string]any)
	extra := ""
	if s, ok := r["pin_file_sha256"].(string); ok {
		extra = ", file sha256 " + s
	}
	fmt.Printf("pinned root     %v  (pin source: %v%s)\n", pr["keyid"], r["pin_source"], extra)
	fmt.Printf("  fingerprint   %v\n", pr["fingerprint"])
	rec, _ := r["recovery"].([]any)
	for _, x := range rec {
		m := x.(map[string]any)
		fmt.Printf("recovery        %v\n  fingerprint   %v\n", m["keyid"], m["fingerprint"])
	}
	pins, _ := r["recovery_pins"].([]string)
	fmt.Printf("recovery threshold %v of %d pinned\n", r["recovery_threshold"], len(pins))
	fmt.Println("COMPARE every fingerprint group with independently published values (VERIFY.md section 2) before relying on them.")
	if r["status"] == "FAIL" {
		return
	}
	c := r["current_root"].(map[string]any)
	fmt.Printf("current root    %v (epoch %v)\n  fingerprint   %v\n", c["keyid"], c["epoch"], c["fingerprint"])
	for _, k := range r["retired_roots"].([]string) {
		fmt.Println("retired root    " + k)
	}
	for _, k := range r["denied_roots"].([]string) {
		fmt.Println("DENIED root     " + k)
	}
	rv := r["revocation"].(map[string]any)
	fresh := "STALE"
	if rv["fresh"].(bool) {
		fresh = "fresh"
	}
	ents := rv["entries"].([]any)
	fmt.Printf("revocation list serial %v issued %v next_update %v (%s) entries %d\n", rv["serial"], rv["issued_at"], rv["next_update"], fresh, len(ents))
	for _, x := range ents {
		e := x.(map[string]any)
		fmt.Printf("  revoked %v %v (%v, revoked_at %v)\n", e["id_type"], e["id"], e["reason"], e["revoked_at"])
	}
	for _, x := range r["delegations"].([]any) {
		d := x.(map[string]any)
		if _, ok := d["role"]; !ok {
			fmt.Printf("delegation %v: %v\n", d["keyset_id"], d["status"])
			continue
		}
		fmt.Printf("delegation %v role %v serial %v %v..%v status %v\n", d["keyset_id"], d["role"], d["serial"], d["not_before"], d["not_after"], d["status"])
		for _, k := range d["keys"].([]any) {
			m := k.(map[string]any)
			fmt.Printf("  %-18v %v\n  %18s %v\n", m["alg"], m["keyid"], "", m["fingerprint"])
		}
	}
}
