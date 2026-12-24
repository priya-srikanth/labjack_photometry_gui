"""Grant photometry decoder (grant_figs/decoding_code_20260930/glm_final.py) on PS135-137, 12/4 and 12/7, incl. AZIMUTH.

CC re-build (2026-12-08) of replicate_grant_decoder.py, which was not saved. Recipe = the method text of
../20261204/grant_replication/grant_decoder_replication.json:
  traces    50 Hz detected envelopes -> rolling dF/F (BASE below)
  features  per trial: dF/F minus its mean over -1..0 s before the cue; mean in five cue windows and four first-lick
            windows; hit trials (first lick 0-3 s after the cue); z-scored within session
  decoder   L2 logistic regression C = 1; five folds by spout-position block (block index mod 5); balanced accuracy;
            null = labels shuffled across whole blocks (cvfit / blocks copied from glm_final.py)
  sets      all 4 | licks only (lick counts in the nine windows + first-lick latency) | all 4 + licks
  tasks     azimuth (left / centre / right), laterality, distance, six
VALIDATION (must pass before any 12/7 number is used): features vs regen_20260930/uf_PS113_20260915_110019.csv, and
accuracies vs the recorded 12/4 json. Reads only; writes into this folder.
usage: python replicate_grant_decoder_cc.py [nperm]
"""
import csv, glob, json, os, sys, warnings
import numpy as np
from scipy.ndimage import percentile_filter
from sklearn.linear_model import LogisticRegression
warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__)); P = os.path.dirname(os.path.dirname(HERE))
SESS = ['PS113_20260915_110019', 'PS135_20261204_121330', 'PS136_20261204_140552', 'PS137_20261204_155116',
        'PS135_20261207_110620', 'PS136_20261207_130735', 'PS137_20261207_145432']
CW = [(0, .25), (.25, .5), (.5, .75), (.75, 1.0), (1.0, 1.5)]; LW = [(-.1, .15), (.15, .45), (.45, .75), (.75, 1.05)]
FS = 50.0; NPERM = int(sys.argv[1]) if len(sys.argv) > 1 else 500
BASE = os.environ.get('BASE', 'p10_60')          # rolling baseline: percentile_windowSeconds
LABELS = os.environ.get('LABELS', 'cue')         # cue = position bits at the cue (correct); strobe = extract_events pos_strobe (previous trial's code; what the recorded 12/4 run used)
M = lambda: LogisticRegression(C=1.0, solver='lbfgs', max_iter=500)


def cache_file(sess, h, ch):
    c = glob.glob(P + '/decoding/20261208_azimuth_grant_decoder/cache_rolling_dff/%s_%s_%s_detect_*.npz' % (sess, h, ch))
    if not c:
        c = [f for f in glob.glob(P + '/sessions/%s/%s/%s/derived_cache_200Hz/%s_%s_%s_detect_*.npz' % (sess[:5], sess[6:14], sess, sess, h, ch))
             if float(np.load(f)['rate_hz']) == 50.0]
    assert len(c) == 1, (sess, h, ch, c)
    return c[0]


def ev_file(sess):
    for f in (P + '/decoding/compare_20261206/events/ev_%s.npz' % sess, P + '/regen_bz_20261208_cue/events/ev_%s.npz' % sess,
              P + '/regen_bz_20261207/ev_%s.npz' % sess):
        if os.path.exists(f):
            return f
    raise IOError(sess)


def rolling_dff(x):
    if BASE == 'none':
        return x / np.median(x) - 1
    pc, win = BASE[1:].split('_'); k = 10
    lo = percentile_filter(x[::k], float(pc), size=int(float(win) * FS / k) | 1, mode='nearest')
    f0 = np.interp(np.arange(x.size), np.arange(0, x.size, k), lo)
    return x / f0 - 1


def blocks(p):
    b = np.zeros(len(p), int)
    for i in range(1, len(p)): b[i] = b[i - 1] + (p[i] != p[i - 1])
    return b
def bal(y, p, K): return np.mean([(p[y == k] == k).mean() for k in range(K) if (y == k).sum() > 0])
def cvfit(X, y, g, K, nf=5):
    pred = np.full(len(y), -1); ug = np.unique(g); fold = ug % nf
    for f in range(nf):
        te = np.isin(g, ug[fold == f]); tr = ~te
        if te.sum() == 0 or len(np.unique(y[tr])) < K: continue
        pred[te] = M().fit(X[tr], y[tr]).predict(X[te])
    ok = pred >= 0; return bal(y[ok], pred[ok], K)


def wmean(t0, x, c, a, b):
    i0 = int(round((c + a - t0) * FS)); i1 = int(round((c + b - t0) * FS))
    return x[i0:i1].mean() if 0 <= i0 < i1 <= x.size else np.nan


def build(sess):
    ev = np.load(ev_file(sess)); cue, lick = np.asarray(ev['cue_s'], float), np.sort(np.asarray(ev['lick_s'], float))
    pos = ev['pos_strobe' if LABELS == 'strobe' else 'pos_at_cue'].astype(int)
    j = np.searchsorted(lick, cue, side='left'); fl = np.where(j < lick.size, lick[np.minimum(j, lick.size - 1)], np.nan)
    lat = fl - cue; hit = np.isfinite(lat) & (lat >= 0) & (lat <= 3)
    names = []; cols = []
    for h in 'LR':
        for ch in ('470', '565'):
            z = np.load(cache_file(sess, h, ch)); t0 = float(z['time_s'][0]); x = rolling_dff(np.asarray(z['envelope'], float))
            bl = np.array([wmean(t0, x, c, -1, 0) for c in cue])
            for a, b in CW:
                names.append('%s_%s_cue_%g_%g' % (h, ch, a, b)); cols.append(np.array([wmean(t0, x, c, a, b) for c in cue]) - bl)
            for a, b in LW:
                names.append('%s_%s_lick_%g_%g' % (h, ch, a, b))
                cols.append(np.array([wmean(t0, x, f, a, b) if k else np.nan for f, k in zip(fl, hit)]) - bl)
    X = np.array(cols).T
    cnt = lambda c, a, b: np.sum((lick >= c + a) & (lick < c + b))
    L = np.array([[cnt(c, a, b) for a, b in CW] + [cnt(f, a, b) if k else np.nan for a, b in LW] + [l if k else np.nan]
                  for c, f, k, l in zip(cue, fl, hit, lat)], float)
    return dict(cue=cue, pos=pos, hit=hit, X=X, L=L, names=names)


def zs(A): return (A - np.nanmean(A, 0)) / (np.nanstd(A, 0) + 1e-12)
AZ = {0: 0, 3: 0, 1: 1, 4: 1, 2: 2, 5: 2}


def decode(d, nperm):
    pos = d['pos']; ok6 = (pos >= 0) & (pos < 6); out = {}
    sets = {'all 4': d['X'], 'licks only': d['L'], 'all 4 + licks': np.hstack([d['X'], d['L']])}
    for sname, A in sets.items():
        good = np.all(np.isfinite(A), 1) & ok6; Xz = zs(A)[good]; p = pos[good]; g = blocks(pos)[good]
        for tname, K, y, m in [('laterality', 2, np.isin(p, [2, 5]).astype(int), np.isin(p, [1, 2, 4, 5])),
                               ('distance', 2, (p >= 3).astype(int), np.ones(len(p), bool)),
                               ('azimuth', 3, np.array([AZ[q] for q in p]), np.ones(len(p), bool)),
                               ('six', 6, p.copy(), np.ones(len(p), bool))]:
            Xi, yi, gi = Xz[m], y[m], g[m]; a = cvfit(Xi, yi, gi, K)
            rng = np.random.RandomState(0); ug = np.unique(gi); blab = np.array([yi[gi == u][0] for u in ug]); nu = np.empty(nperm)
            for i in range(nperm):
                bl = rng.permutation(blab); ysh = np.empty_like(yi)
                for u, v in zip(ug, bl): ysh[gi == u] = v
                nu[i] = cvfit(Xi, ysh, gi, K)
            out['%s|%s' % (sname, tname)] = dict(acc=float(a), null=float(nu.mean()), p=float((np.sum(nu >= a) + 1) / (nperm + 1)),
                                                 n=int(len(yi)), n_blocks=int(ug.size), chance=1.0 / K)
    return out


if __name__ == '__main__':
    # Accuracies of the 12/4 run that used the shifted labels (decoding/20261204/grant_replication), kept only so that
    # LABELS=strobe can be compared with it (validation of this rebuild).
    _rec = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recorded_1204_strobe_label_run_acc.json')
    REC = json.load(open(_rec)) if os.path.exists(_rec) else {}
    # feature check against the saved PS113 9/15 table
    d = build(SESS[0]); r = list(csv.DictReader(open(P + '/regen_20260930/uf_PS113_20260915_110019.csv')))
    uc = np.array([float(x['cue_s']) for x in r]); ix = np.array([np.argmin(np.abs(d['cue'] - c)) for c in uc])
    print('BASE', BASE, 'LABELS', LABELS, '| PS113 table rows %d, cue match max |dt| %.3f s, licked agree %.3f' % (
        len(r), np.abs(d['cue'][ix] - uc).max(), np.mean(d['hit'][ix] == np.array([int(x['licked']) for x in r]))))
    for pre in ('L_565_cue', 'R_565_cue', 'L_470_cue', 'R_470_cue', 'L_565_lick', 'R_565_lick', 'L_470_lick', 'R_470_lick'):
        rr = []
        for jn, n in enumerate(d['names']):
            if n.startswith(pre) and n in r[0]:
                u = np.array([float(x[n]) if x[n] else np.nan for x in r]); v = d['X'][ix, jn]; k = np.isfinite(u) & np.isfinite(v)
                rr.append(np.corrcoef(u[k], v[k])[0, 1])
        print('  feature r vs saved table %-11s %s' % (pre, ' '.join('%.2f' % q for q in rr)))
    res = {}
    for s in SESS:
        res[s] = decode(d if s == SESS[0] else build(s), NPERM)
        for fs in ('all 4', 'licks only', 'all 4 + licks'):
            print(s, fs.ljust(14), ' '.join('%s %.2f%s n%d p%.3f' % (
                t[:3], res[s][fs + '|' + t]['acc'], (' [rec %.2f n%d]' % (REC[s][fs + '|' + t]['acc'], REC[s][fs + '|' + t]['n'])) if s in REC else '',
                res[s][fs + '|' + t]['n'], res[s][fs + '|' + t]['p']) for t in ('azimuth', 'laterality', 'distance', 'six')), flush=True)
    json.dump(dict(results=res, base=BASE, nperm=NPERM, method=__doc__), open(os.path.join(HERE, 'grant_decoder_cc_%s_labels_%s.json' % (BASE, LABELS)), 'w'), indent=1)
