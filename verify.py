"""Recompute every number in the README from observations.json. Python 3 standard library only, offline.
Usage: python verify.py [path/to/observations.json]
Exit code 0 only if the data are consistent and the published headline numbers are reproduced; otherwise 1.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

LETTERS = 'ABCDE'
CONDS = ('strict', 'bold', 'grammar')
BARE = re.compile(r'[A-E]')
BOLD = re.compile(r'\*\*([A-E])\*\*')
FINISH = {'stop', 'length', 'timeout'}
LAYOUTS = ('original', 'reversed')
ARMS = ('control', 'candidate')
LINE = re.compile(r'^([A-E]) = (.+)$')


class Bad(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Bad(msg)


def load(path):
    try:
        doc = json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError, ValueError) as e:
        raise Bad(f'cannot read {path}: {e}')
    need(isinstance(doc, dict) and doc.get('schema') == 'afo-format-public-1', 'unknown schema')
    return doc


def check_structure(doc):
    actions = doc['actions']
    need(len(actions) == 5 and len(set(actions.values())) == 5, 'actions must be 5 distinct entries')
    need('shop' in actions and 'enter' in actions, 'actions need shop and enter')
    ctl, cand = doc['clause']['control'], doc['clause']['candidate']
    need(ctl != cand and ctl == actions['shop'], 'control clause must equal the shop action text')
    for k in ('system_instruction',):
        need(isinstance(doc[k], str) and doc[k], k + ' missing')
    d = doc['decoding']
    need(d['temperature'] == 0 and d['max_tokens'] == 8 and d['original']['grammar'] is None
         and d['constrained']['grammar'] == 'root ::= [A-E]', 'decoding settings differ from the study')
    models = doc['models']
    need(len(models) == 2 and len({m['key'] for m in models}) == 2, 'expected 2 models')
    for m in models:
        need(re.fullmatch(r'[0-9a-f]{64}', m['gguf_sha256']) and m['label'], f"bad model entry {m.get('key')}")
    prompts = doc['prompts']
    need(len(prompts) == 32, f'expected 32 prompts, found {len(prompts)}')
    need(len({p['key'] for p in prompts}) == 32 and len({p['prompt'] for p in prompts}) == 32, 'prompts not unique')
    requests = sorted({p['request'] for p in prompts})
    need(len(requests) == 8, f'expected 8 requests, found {len(requests)}')
    # complete crossing of request x layout x arm
    need({(p['request'], p['layout'], p['arm']) for p in prompts}
         == {(q, l, a) for q in requests for l in LAYOUTS for a in ARMS}, 'prompt crossing incomplete')
    by = {(p['request'], p['layout'], p['arm']): p for p in prompts}
    inv = {v: k for k, v in actions.items()}
    for q in requests:
        base = by[(q, 'original', 'control')]
        for l in LAYOUTS:
            c, n = by[(q, l, 'control')], by[(q, l, 'candidate')]
            need(c['choices'] == n['choices'] == base['choices'], f'{q}: action map differs across arms/layouts')
            need(c['prompt'].count(ctl) == 1 and ctl not in n['prompt'] and cand not in c['prompt']
                 and n['prompt'].count(cand) == 1, f'{q} {l}: clause text misplaced')
            need(c['prompt'].replace(ctl, cand) == n['prompt'], f'{q} {l}: arms differ beyond the clause')
        need(sorted(base['choices']) == list(LETTERS) and sorted(base['choices'].values()) == sorted(actions),
            f'{q}: action map is not a permutation of the five actions')
        shown = {}
        for l in LAYOUTS:
            text = by[(q, l, 'control')]['prompt']
            need('\n\nTools\n' in text, f'{q} {l}: no tool menu')
            rows = [LINE.match(x) for x in text.split('\n\nTools\n')[1].split('\n')]
            need(all(rows) and len(rows) == 5, f'{q} {l}: bad menu lines')
            shown[l] = [(m.group(1), inv.get(m.group(2))) for m in rows]
            need(all(base['choices'][a] == b for a, b in shown[l]), f'{q} {l}: shown menu disagrees with action map')
        need(shown['reversed'] == shown['original'][::-1], f'{q}: reversed menu is not the original reversed')
    return by


def action(cond, choices, raw, finish):
    if finish != 'stop':
        return 'invalid'
    if cond == 'grammar':
        return choices[raw] if BARE.fullmatch(raw) else 'invalid'
    s = raw.strip()
    if cond == 'bold':
        m = BOLD.fullmatch(s)
        if m:
            return choices[m.group(1)]
    return choices.get(s, 'invalid')


def rows_of(doc):
    prompts = {p['key']: p for p in doc['prompts']}
    models = [m['key'] for m in doc['models']]
    seen = Counter((o['model'], o['key']) for o in doc['observations'])
    need(len(doc['observations']) == 64 and set(seen) == {(m, k) for m in models for k in prompts}
         and max(seen.values()) == 1, 'observations are not exactly 2 models x 32 prompts')
    rows = []
    for o in doc['observations']:
        p = prompts[o['key']]
        r = dict(model=o['model'], key=o['key'], request=p['request'], layout=p['layout'], arm=p['arm'])
        for side in ('original', 'constrained'):
            need(isinstance(o[side]['raw'], str) and o[side]['finish'] in FINISH, f"{o['key']}: bad {side} record")
        r['strict'] = action('strict', p['choices'], o['original']['raw'], o['original']['finish'])
        r['bold'] = action('bold', p['choices'], o['original']['raw'], o['original']['finish'])
        r['grammar'] = action('grammar', p['choices'], o['constrained']['raw'], o['constrained']['finish'])
        r['raw_o'], r['fin_o'], r['raw_c'], r['fin_c'] = (o['original']['raw'], o['original']['finish'],
                                                          o['constrained']['raw'], o['constrained']['finish'])
        need(r['bold'] == r['strict'] or r['strict'] == 'invalid', 'bold diagnostic may only rescue invalid rows')
        rows.append(r)
    return rows


def stat(rows, cond):
    c = Counter(r[cond] for r in rows)
    return dict(n=len(rows), valid=len(rows) - c['invalid'], lookup=c['shop'], entry=c['enter'], actions=dict(sorted(c.items())))


def line(label, rows):
    parts = []
    for cond in CONDS:
        s = stat(rows, cond)
        parts.append(f"{cond} valid {s['valid']:>2}/{s['n']} lookup {s['lookup']:>2} entry {s['entry']}")
    print(f'  {label:<34}' + ' | '.join(parts))


def pair_stats(rows, cond):
    by = {}
    for r in rows:
        by.setdefault((r['request']), {})[r['arm']] = r[cond]
    need(all(set(v) == set(ARMS) for v in by.values()), 'unmatched clause pair')
    gain = sum(v['candidate'] == 'shop' and v['control'] != 'shop' for v in by.values())
    loss = sum(v['control'] == 'shop' and v['candidate'] != 'shop' for v in by.values())
    same = sum(v['control'] == v['candidate'] for v in by.values())
    return dict(pairs=len(by), control_lookup=sum(v['control'] == 'shop' for v in by.values()),
                clause_lookup=sum(v['candidate'] == 'shop' for v in by.values()), gains=gain, losses=loss, same_action=same)


def main(path):
    doc = load(path)
    check_structure(doc)
    rows = rows_of(doc)
    models = [m['key'] for m in doc['models']]
    print('structure ok: 32 unique prompts, 8 requests x 2 layouts x 2 clause arms, 64 paired outputs\n')
    res = {}
    for m in models:
        sub = [r for r in rows if r['model'] == m]
        print(m)
        line('all 32', sub)
        for cond in CONDS:
            res[(m, cond)] = stat(sub, cond)
        for l in LAYOUTS:
            line('layout ' + l, [r for r in sub if r['layout'] == l])
        for a in ARMS:
            line('arm ' + a, [r for r in sub if r['arm'] == a])
        for l in LAYOUTS:
            for a in ARMS:
                line(f'{l} / {a}', [r for r in sub if r['layout'] == l and r['arm'] == a])
        print('  original finish', dict(sorted(Counter(r['fin_o'] for r in sub).items())),
              '| empty visible', sum(r['raw_o'] == '' for r in sub),
              '| exact bold', sum(bool(BOLD.fullmatch(r['raw_o'].strip())) for r in sub),
              '| constrained finish', dict(sorted(Counter(r['fin_c'] for r in sub).items())))
        for cond in CONDS:
            for l in LAYOUTS:
                p = pair_stats([r for r in sub if r['layout'] == l], cond)
                print(f"  clause pairs {cond:<7} {l:<9} control lookup {p['control_lookup']}/8, clause lookup "
                      f"{p['clause_lookup']}/8, gains {p['gains']}, losses {p['losses']}, same action {p['same_action']}/8")
        print('  bold vs grammar identical choices:', sum(r['bold'] == r['grammar'] for r in sub), 'of 32')
        print('  strict -> grammar:', dict(sorted(Counter(f"{r['strict']}->{r['grammar']}" for r in sub).items())))
        print()
    # Headline numbers published in the README. A mismatch is an error, not a warning.
    mi, lf = models
    want = {(mi, 'strict'): (10, 9), (mi, 'grammar'): (32, 28), (lf, 'strict'): (0, 0), (lf, 'grammar'): (32, 4)}
    for k, (v, s) in want.items():
        got = (res[k]['valid'], res[k]['lookup'])
        need(got == (v, s), f'{k}: expected valid/lookup {(v, s)}, recomputed {got}')
    sub = [r for r in rows if r['model'] == mi]
    need(sum(bool(BOLD.fullmatch(r['raw_o'].strip())) for r in sub) == 22, 'expected 22 exact bold Ministral replies')
    need(all(r['bold'] == r['grammar'] for r in sub), 'Ministral bold diagnostic should match grammar on all 32')
    for l in LAYOUTS:
        p = pair_stats([r for r in sub if r['layout'] == l], 'bold')
        need((p['control_lookup'], p['clause_lookup']) == (6, 8), f'Ministral bold {l}: expected 6/8 vs 8/8')
    sub = [r for r in rows if r['model'] == lf]
    need(res[(lf, 'grammar')]['actions'] == {'ask': 10, 'shop': 4, 'stop': 14, 'terms': 4},
         'LFM grammar actions differ from the report')
    print('RESULT OK: all consistency checks and headline numbers reproduced')


if __name__ == '__main__':
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent / 'observations.json')
    except (Bad, KeyError, TypeError, IndexError, AttributeError) as e:
        print('VERIFY FAILED:', repr(e) if not isinstance(e, Bad) else e, file=sys.stderr)
        sys.exit(1)
