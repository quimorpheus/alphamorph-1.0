// SPDX-License-Identifier: UNLICENSED
// RESEARCH PROTOTYPE ONLY - not audited, not for deployment. Bit-exact port of
// degenbrainos degenbrain/circuits/engine.py evaluate() (circuit VERSION 3, legacy=False, relax=())
// plus the runtime off-regime gate, and memory.py Episodic.retrieve(cand=...).
// All arithmetic mirrors Python int semantics: `//` -> fdiv (floor), mulppm -> truncation toward zero.
pragma solidity 0.8.28;

contract AlphaCircuit {
    int256 internal constant PPM = 1_000_000;
    uint256 internal constant N = 9; // thalamus,prefrontal,hippocampus,amygdala,go,nogo,acc,cerebellum,dopamine
    uint256 internal constant GO = 4;
    uint256 internal constant NOGO = 5;
    int256 internal constant MIN_ALLOC = 50_000;
    int256 internal constant CONVERGE = 1000;
    uint256 internal constant MAX_ITERS = 4;
    uint256 internal constant MAX_EDGES = 24;

    // ---- input layout (int256[]), see py/codec.py
    uint256 internal constant I_PRESENT = 12; // bitmask of present signals 0..11
    uint256 internal constant I_TIER = 13; // 0 none,1 proven,2 serial,3 new,4 unknown
    uint256 internal constant I_VMASK = 14; // bit0 awareness, bit1 timing, bit2 risk (vote is a dict)
    uint256 internal constant I_G = 32; // genome block start
    uint256 internal constant I_NE = 51; // edge count, then 5 ints per edge (src,dst,w,sign,decay)

    function _fdiv(int256 a, int256 b) internal pure returns (int256 q) {
        q = a / b;
        if ((a % b != 0) && ((a < 0) != (b < 0))) q -= 1;
    }

    function _mul(int256 a, int256 b) internal pure returns (int256) {
        return (a * b) / PPM; // Solidity signed division truncates toward zero == model.mulppm
    }

    function _clamp(int256 v, int256 lo, int256 hi) internal pure returns (int256) {
        return v < lo ? lo : (v > hi ? hi : v);
    }

    function _abs(int256 v) internal pure returns (int256) {
        return v < 0 ? -v : v;
    }

    function _min(int256 a, int256 b) internal pure returns (int256) {
        return a < b ? a : b;
    }

    function _max(int256 a, int256 b) internal pure returns (int256) {
        return a > b ? a : b;
    }

    // value of signal s, or 0 when missing (engine._b)
    function _b(int256[] calldata x, uint256 s) internal pure returns (int256) {
        return (uint256(x[I_PRESENT]) >> s) & 1 == 1 ? x[s] : int256(0);
    }

    function _has(int256[] calldata x, uint256 s) internal pure returns (bool) {
        return (uint256(x[I_PRESENT]) >> s) & 1 == 1;
    }

    // signal ids
    uint256 internal constant S_GRAD = 0;
    uint256 internal constant S_CHG = 1;
    uint256 internal constant S_TRADES = 2;
    uint256 internal constant S_SELFBUY = 3;
    uint256 internal constant S_FCONC = 4;
    uint256 internal constant S_WHALE = 5;
    uint256 internal constant S_SNIPER = 6;
    uint256 internal constant S_AGE = 7;
    uint256 internal constant S_PLAUNCH = 8;
    uint256 internal constant S_PWIN = 9;
    uint256 internal constant S_BFLOW = 10;
    uint256 internal constant S_IMPACT = 11;

    struct Ctx {
        bool haveVotes;
        bool riskVeto;
        int256 sens;
        int256 combined;
        int256 spread;
        int256 sizePct;
        int256 plan;
        bool planOk;
        int256 thExt;
        int256 threat;
        int256 hAct;
        int256 pol;
        int256 conflict;
        int256 inference; // 0 present 1 missing 2 not_requested
        uint256 gateMask;
    }

    function _sensory(int256[] calldata x) internal pure returns (int256) {
        int256 flow = _has(x, S_BFLOW) ? _clamp((x[S_BFLOW] - 4500) * 180, 0, PPM) : int256(0);
        int256 vel = _min(10, _b(x, S_TRADES)) * 60_000;
        int256 mom = _has(x, S_CHG) ? _clamp(x[S_CHG] * 300, 0, PPM) : int256(0);
        int256 curve;
        if (_has(x, S_GRAD)) {
            int256 gp = x[S_GRAD];
            int256 base = gp < 300 ? int256(200_000) : 600_000 - _clamp((gp - 7000) * 200, 0, 600_000);
            curve = _clamp(base - _b(x, S_IMPACT) * 2000, 0, PPM);
        }
        int256 t = x[I_TIER];
        int256 tierV = t == 1 ? int256(700_000) : t == 2 ? int256(450_000) : t == 3 ? int256(300_000) : int256(250_000);
        int256 prov = _clamp(tierV - _b(x, S_SELFBUY) * 200, 0, PPM);
        return _clamp(_fdiv(3 * flow + 2 * vel + 2 * mom + 2 * curve + prov, 10), 0, PPM);
    }

    function _salience(int256[] calldata x, int256 salVotes, bool haveVotes) internal pure returns (int256[5] memory s) {
        int256 t = x[I_TIER];
        int256 prov = _min(300_000, _b(x, S_SELFBUY) * 30) + _min(300_000, _max(0, _b(x, S_FCONC) - 4000) * 50)
            + ((t == 3 || t == 4) ? int256(200_000) : int256(0));
        int256 vel = _min(30, _b(x, S_TRADES));
        s[0] = _clamp(_b(x, S_GRAD) * 100, 0, PPM); // curve
        s[1] = _clamp(vel * 20_000 + _b(x, S_WHALE) * 40 + _b(x, S_SNIPER) * 40, 0, PPM); // flow
        s[2] = _clamp(_abs(_b(x, S_CHG)) * 200, 0, PPM); // momentum
        s[3] = _clamp(prov, 0, PPM); // provenance
        s[4] = haveVotes ? _clamp(_abs(salVotes - 500_000) * 2, 0, PPM) : int256(0); // votes
    }

    // thalamus top-k routing; returns ordered channel list (idx+1, 0 = empty) and mask
    function _route(int256[5] memory sal, int256 topK) internal pure returns (uint256[5] memory order, uint256 mask, int256 thExt) {
        uint256 used;
        uint256 cnt;
        int256 sum;
        for (uint256 r = 0; r < 5 && int256(cnt) < topK; r++) {
            int256 best = 0;
            uint256 bi = 5;
            for (uint256 c = 0; c < 5; c++) {
                if ((used >> c) & 1 == 1) continue;
                if (sal[c] > best) {
                    best = sal[c];
                    bi = c;
                }
            }
            if (bi == 5) break; // nothing left with sal > 0
            used |= (1 << bi);
            order[cnt] = bi + 1;
            cnt++;
            sum += sal[bi];
        }
        mask = used;
        thExt = cnt > 0 ? _fdiv(sum, int256(cnt)) : int256(0);
    }

    // amygdala; components order: sniper,whale,tax,snipe,full,self_buy,first_conc,history
    function _threat(int256[] calldata x, uint256 mask) internal pure returns (int256 thr, int256[8] memory seen) {
        int256[8] memory c;
        c[0] = _mul(_b(x, S_SNIPER) * 100, 500_000);
        c[1] = _mul(_max(0, _b(x, S_WHALE) - 5000) * 200, 500_000);
        c[2] = _clamp(x[20] * 400, 0, PPM);
        if (_has(x, S_AGE) && x[S_AGE] <= 5) c[3] = _clamp(_fdiv((6 - x[S_AGE]) * 500_000, 6), 0, 500_000);
        c[4] = _clamp((_b(x, S_GRAD) - 8000) * 500, 0, PPM);
        c[5] = _mul(_b(x, S_SELFBUY) * 100, 500_000);
        c[6] = _clamp((_b(x, S_FCONC) - 6000) * 100, 0, 400_000);
        int256 hist;
        int256 pwin = _has(x, S_PWIN) ? x[S_PWIN] : int256(10_000);
        if (_b(x, S_PLAUNCH) >= 3 && pwin < 1000) hist += 300_000;
        if (x[I_TIER] == 3 || x[I_TIER] == 4) hist += 60_000;
        c[7] = hist;
        // channel of each component: flow=1, curve=0, provenance=3
        uint8[8] memory reg = [1, 1, 0, 0, 0, 3, 3, 3];
        for (uint256 i = 0; i < 8; i++) {
            seen[i] = ((mask >> reg[i]) & 1 == 1) ? c[i] : int256(0);
        }
        // noisy-or over values sorted ascending (truncation makes order matter)
        int256[8] memory v; // explicit copy: memory-array assignment would alias `seen`
        for (uint256 i = 0; i < 8; i++) v[i] = seen[i];
        for (uint256 i = 1; i < 8; i++) {
            int256 k = v[i];
            uint256 j = i;
            while (j > 0 && v[j - 1] > k) {
                v[j] = v[j - 1];
                j--;
            }
            v[j] = k;
        }
        int256 keep = PPM;
        for (uint256 i = 0; i < 8; i++) {
            keep = _mul(keep, PPM - _clamp(v[i], 0, PPM));
        }
        thr = PPM - keep;
    }

    function _settle(int256[] calldata x, int256[9] memory ext, int256 pol)
        internal
        pure
        returns (int256[9] memory act, uint256 used, bool converged)
    {
        int256 iters = x[I_G + 1];
        uint256 it = iters > int256(MAX_ITERS) ? MAX_ITERS : uint256(iters);
        int256 leak = x[I_G + 2];
        int256 carry = x[I_G + 3];
        for (uint256 n = 0; n < N; n++) {
            int256 e = _clamp(ext[n], 0, PPM);
            if (n == GO) act[n] = _clamp(_mul(carry, x[27]) + e, 0, PPM);
            else if (n == NOGO) act[n] = _clamp(_mul(carry, x[28]) + e, 0, PPM);
            else act[n] = e;
        }
        uint256 ne = uint256(x[I_NE]);
        require(ne >= 1 && ne <= MAX_EDGES, "edges");
        int256[MAX_EDGES] memory gain;
        for (uint256 k = 0; k < ne; k++) gain[k] = PPM;
        int256 moved;
        for (uint256 r = 0; r < it; r++) {
            used++;
            int256[9] memory exc;
            int256[9] memory inh;
            for (uint256 k = 0; k < ne; k++) {
                uint256 b = I_NE + 1 + 5 * k;
                uint256 s = uint256(x[b]);
                uint256 d = uint256(x[b + 1]);
                int256 p = s == 2 ? pol : int256(1); // only the hippocampus carries polarity
                int256 t = x[b + 3] * _mul(_mul(x[b + 2], gain[k]), p * act[s]);
                if (t >= 0) exc[d] += t;
                else inh[d] -= t;
            }
            int256[9] memory nw;
            moved = 0;
            for (uint256 n = 0; n < N; n++) {
                int256 e = _clamp(ext[n], 0, PPM);
                if (n != GO && n != NOGO) {
                    nw[n] = _clamp(e + exc[n] - inh[n], 0, PPM);
                } else {
                    int256 target = _fdiv(_clamp(e + exc[n], 0, PPM) * PPM, PPM + inh[n]);
                    nw[n] = _mul(leak, act[n]) + _mul(PPM - leak, target);
                }
                int256 mv = _abs(nw[n] - act[n]);
                if (mv > moved) moved = mv;
            }
            act = nw;
            for (uint256 k = 0; k < ne; k++) {
                gain[k] = _mul(gain[k], PPM - x[I_NE + 1 + 5 * k + 4]);
            }
            if (moved <= CONVERGE) break;
        }
        converged = moved <= CONVERGE;
    }

    function _votes(int256[] calldata x, Ctx memory c) internal pure {
        uint256 vm = uint256(x[I_VMASK]);
        bool[3] memory cons;
        bool missing;
        for (uint256 r = 0; r < 3; r++) {
            cons[r] = x[I_G + 4 + r] >= MIN_ALLOC;
            if (cons[r] && ((vm >> r) & 1) == 0) missing = true;
        }
        c.haveVotes = !missing;
        c.riskVeto = cons[2] && ((vm >> 2) & 1) == 1 && x[18] != 0;
        if (c.haveVotes) {
            int256 wsum;
            int256 num;
            int256 mx = type(int256).min;
            int256 mn = type(int256).max;
            int256 vthr = x[29] * 10_000;
            bool anyHi;
            bool anyLo;
            for (uint256 r = 0; r < 3; r++) {
                if (!cons[r]) continue;
                int256 sc = x[15 + r] * 10_000;
                wsum += x[I_G + 4 + r];
                num += x[I_G + 4 + r] * sc;
                if (sc > mx) mx = sc;
                if (sc < mn) mn = sc;
                if (sc >= vthr) anyHi = true;
                else anyLo = true;
            }
            c.combined = _fdiv(num, wsum);
            c.spread = mx - mn;
            c.sizePct = cons[2] ? x[19] : x[I_G + 13];
            int256 blend = x[I_G + 17];
            c.plan = _fdiv(c.combined * (PPM - blend) + c.sens * blend, PPM);
            c.planOk = c.plan >= x[I_G + 7];
            c.conflict = _clamp(_max(0, c.spread - 200_000) * 2 + ((anyHi && anyLo) ? int256(100_000) : int256(0)), 0, PPM);
        } else {
            c.sizePct = _min(x[I_G + 13], 30);
            c.plan = c.sens;
            c.planOk = c.sens >= x[I_G + 16];
        }
    }

    function _hippo(int256[] calldata x, Ctx memory c) internal pure {
        c.pol = 1;
        int256 neff = x[24];
        if (neff < 2 * PPM) return;
        int256 m = x[22];
        int256 conf = _clamp(_fdiv(neff, _max(1, x[23])), 0, PPM);
        c.hAct = _mul(_clamp(_abs(m) * 8, 0, PPM), conf);
        c.pol = m >= 0 ? int256(1) : int256(-1);
    }

    /// @notice evaluate one decision. Pure: identical inputs => identical outputs on every node.
    function evaluate(int256[] calldata x) public pure returns (int256[] memory o) {
        // fail closed outside the validate_genome domain (Python would silently do something else; see REPORT §6.5)
        require(x[I_G] >= 2 && x[I_G] <= 5 && x[I_G + 1] >= 1 && x[I_G + 1] <= int256(MAX_ITERS), "genome bounds");
        o = new int256[](48);
        Ctx memory c;
        c.sens = _sensory(x);
        _votes(x, c);
        int256[5] memory sal = _salience(x, c.haveVotes ? c.combined : c.sens, c.haveVotes);
        (uint256[5] memory order, uint256 mask, int256 thExt) = _route(sal, x[I_G]);
        c.thExt = thExt;
        c.gateMask = mask;
        int256[8] memory seen;
        (c.threat, seen) = _threat(x, mask);
        if (!c.haveVotes) {
            bool want = thExt >= x[I_G + 14] && c.threat < x[I_G + 10] && !c.riskVeto;
            c.inference = (want || x[30] != 0) ? int256(1) : int256(2);
        }
        _hippo(x, c);
        if (c.pol < 0 && c.planOk) c.conflict = _clamp(c.conflict + _fdiv(c.hAct, 2), 0, PPM);
        int256[9] memory ext;
        ext[0] = thExt;
        ext[1] = c.plan;
        ext[2] = c.hAct;
        ext[3] = c.threat;
        ext[6] = c.conflict;
        ext[7] = _clamp((x[25] + 100 * _b(x, S_IMPACT)) * 8, 0, PPM);
        ext[8] = x[26];
        ext[NOGO] = x[I_G + 12];
        (int256[9] memory act, uint256 used, bool conv) = _settle(x, ext, c.pol);
        int256 margin = act[GO] - act[NOGO];
        // fixed decision order (engine.evaluate)
        int256 why; // 0 none,1 risk_veto,2 threat_veto,3 acc_conflict,4 no_attention,5 no_plan,6 nogo
        if (c.riskVeto) why = 1;
        else if (c.threat >= x[I_G + 10]) why = 2;
        else if (act[6] >= x[I_G + 11]) why = 3;
        else if (!c.haveVotes && thExt < x[I_G + 15]) why = 4;
        else if (!c.planOk) why = 5;
        else if (margin < x[I_G + 8] || act[GO] < x[I_G + 9]) why = 6;
        // reason code: 0 go,1 risk_veto,2 threat_veto,3 acc_conflict,4 sensory_only,
        // 5 sensory_only:no_attention,6 sensory_only:no_plan,7 sensory_only:nogo,8 no_plan,9 nogo,11 off_regime
        int256 reason;
        if (c.haveVotes || (why >= 1 && why <= 3)) reason = why == 0 ? int256(0) : why <= 3 ? why : why == 5 ? int256(8) : int256(9);
        else reason = why == 0 ? int256(4) : why + 1;
        o[0] = why == 0 ? int256(1) : int256(0);
        o[1] = reason;
        o[2] = act[GO];
        o[3] = act[NOGO];
        o[4] = c.threat;
        o[5] = thExt;
        o[6] = c.plan;
        o[7] = c.sens;
        o[8] = c.haveVotes ? int256(1) : int256(0);
        o[9] = c.combined;
        o[10] = c.spread;
        o[11] = c.sizePct;
        o[12] = int256(used);
        o[13] = conv ? int256(1) : int256(0);
        o[14] = c.pol;
        o[15] = c.inference;
        o[16] = _clamp(_abs(margin), 0, PPM);
        for (uint256 i = 0; i < 5; i++) o[17 + i] = int256(order[i]);
        for (uint256 i = 0; i < 9; i++) o[22 + i] = act[i];
        for (uint256 i = 0; i < 8; i++) o[31 + i] = seen[i];
        o[42] = c.hAct;
        o[43] = ext[7];
        _regimeGate(x, o);
    }

    // runtime off-regime gate (runtime._decide): regime 1 hot_up 2 hot_down 3 cold_up 4 cold_down
    function _regimeGate(int256[] calldata x, int256[] memory o) internal pure {
        bool hot = _b(x, S_TRADES) >= 8;
        bool up = _b(x, S_CHG) >= 0;
        int256 regime = hot ? (up ? int256(1) : int256(2)) : (up ? int256(3) : int256(4));
        o[39] = regime;
        int256 gr = x[I_G + 18];
        bool off = gr != 0 && gr != regime;
        o[40] = off ? int256(0) : o[0];
        o[41] = off ? int256(11) : o[1];
    }

    event Decision(bytes32 indexed inputHash, int256 action, int256 reason, int256 goPpm, int256 nogoPpm);

    /// @notice Minimal fail-closed guard: the two ABSOLUTE vetoes of engine.evaluate (risk_veto, threat_veto).
    /// They are independent of the go/no-go competition, so this subset needs no settle loop and no memory.
    /// Returns 0 = no veto, 1 = risk_veto, 2 = threat_veto. A guard like this can only BLOCK, never authorise.
    function vetoOnly(int256[] calldata x) public pure returns (int256) {
        Ctx memory c;
        c.sens = _sensory(x);
        _votes(x, c);
        if (c.riskVeto) return 1;
        int256[5] memory sal = _salience(x, c.haveVotes ? c.combined : c.sens, c.haveVotes);
        (, uint256 mask,) = _route(sal, x[I_G]);
        (int256 thr,) = _threat(x, mask);
        return thr >= x[I_G + 10] ? int256(2) : int256(0);
    }

    function vetoOnlyTx(int256[] calldata x) external returns (int256 v) {
        v = vetoOnly(x);
        emit Decision(keccak256(abi.encodePacked(x[:I_G])), v, 0, 0, 0);
    }

    // Commitment variant: the genome+weights segment x[32:] must hash to a committed value (one SLOAD + keccak).
    // PoC only: no access control, never deployed outside a local devnet/fork.
    bytes32 public genomeCommit;

    function setCommit(bytes32 h) external {
        genomeCommit = h;
    }

    function evaluateCommitted(int256[] calldata x) external returns (int256 action) {
        require(keccak256(abi.encodePacked(x[I_G:])) == genomeCommit, "genome not committed");
        int256[] memory o = evaluate(x);
        emit Decision(keccak256(abi.encodePacked(x[:I_G])), o[40], o[41], o[2], o[3]);
        return o[40];
    }

    /// @notice state-changing wrapper used only to measure "fully on-chain" transaction gas (emits the result).
    function evaluateTx(int256[] calldata x) external returns (int256 action) {
        int256[] memory o = evaluate(x);
        emit Decision(keccak256(abi.encode(x)), o[40], o[41], o[2], o[3]);
        return o[40];
    }

    // ------------------------------------------------------------------ hippocampal retrieval (memory.py)
    // query: [vec0..9, query_obs, query_ts, k, base_w_ppm]
    // episodes: flat, 15 ints each: id, isOwn(1)/baseline(0), closed_obs, closed_ts, ret_ppm, vec0..9
    int256 internal constant MAX_DIST = 30_000;
    int256 internal constant MISSING_PENALTY = 5_000;
    int256 internal constant MAX_BASE_W = 500_000;
    uint256 internal constant EP = 15;

    function _dist(int256[] calldata q, int256[] calldata e, uint256 off) internal pure returns (int256 d) {
        for (uint256 i = 0; i < 10; i++) {
            int256 a = q[i];
            int256 b = e[off + 5 + i];
            d += (a < 0 || b < 0) ? MISSING_PENALTY : _abs(a - b);
        }
    }

    // select up to k nearest of the given pool (own=1 / baseline=0), ordered by (dist, id)
    function _near(int256[] calldata q, int256[] calldata e, int256 pool, uint256 k)
        internal
        pure
        returns (uint256[] memory idx, uint256 cnt)
    {
        uint256 ne = e.length / EP;
        idx = new uint256[](k);
        int256[] memory dd = new int256[](k);
        int256[] memory ii = new int256[](k);
        for (uint256 j = 0; j < ne; j++) {
            uint256 off = j * EP;
            if (e[off + 1] != pool) continue;
            if (e[off + 2] >= q[10] || e[off + 3] > q[11]) continue; // no look-ahead
            int256 d = _dist(q, e, off);
            if (d > MAX_DIST) continue;
            int256 id = e[off];
            // insertion into a bounded sorted list
            uint256 pos = cnt;
            while (pos > 0 && (dd[pos - 1] > d || (dd[pos - 1] == d && ii[pos - 1] > id))) pos--;
            if (pos >= k) continue;
            uint256 last = cnt < k ? cnt : k - 1;
            for (uint256 m = last; m > pos; m--) {
                dd[m] = dd[m - 1];
                ii[m] = ii[m - 1];
                idx[m] = idx[m - 1];
            }
            dd[pos] = d;
            ii[pos] = id;
            idx[pos] = j;
            if (cnt < k) cnt++;
        }
    }

    /// @return r [n, mean_ret_ppm, neff_ppm, n_own, n_base, ref ids...]
    function retrieve(int256[] calldata q, int256[] calldata e) public pure returns (int256[] memory r) {
        uint256 k = uint256(q[12]);
        require(k >= 1 && k <= 8, "k");
        (uint256[] memory own, uint256 no) = _near(q, e, 1, k);
        (uint256[] memory base, uint256 nb) = _near(q, e, 0, k - no);
        int256 w = _max(0, _min(MAX_BASE_W, q[13]));
        if (no > 0 && nb > 0 && w * int256(nb) > PPM * int256(no)) w = (PPM * int256(no)) / int256(nb);
        int256 wsum;
        int256 wret;
        r = new int256[](5 + no + nb);
        for (uint256 i = 0; i < no; i++) {
            wsum += PPM;
            wret += e[own[i] * EP + 4] * PPM;
            r[5 + i] = e[own[i] * EP];
        }
        for (uint256 i = 0; i < nb; i++) {
            wsum += w;
            wret += e[base[i] * EP + 4] * w;
            r[5 + no + i] = e[base[i] * EP];
        }
        r[0] = int256(no + nb);
        r[1] = wsum > 0 ? wret / wsum : int256(0); // memory.py: symmetric truncation toward zero
        r[2] = wsum;
        r[3] = int256(no);
        r[4] = int256(nb);
    }

    function retrieveTx(int256[] calldata q, int256[] calldata e) external returns (int256 n) {
        int256[] memory r = retrieve(q, e);
        emit Decision(keccak256(abi.encode(q)), r[0], r[1], r[2], 0);
        return r[0];
    }
}
