"""Run scientific checks and compare saved results."""
import argparse
from datetime import datetime, timezone
from html import escape
import json
import os
from pathlib import Path
import sys

from experiment import ROOT, check, comparable, orders, run, scaling, summary, verdict


def headings(d, base=None):
    labels = ['Threads', 'Status', 'Max error']
    if d['config']['validator'] == 'poisson':
        limit = min(d['config']['residual'], 1e-7)
        labels.append(f'Max residual (limit {limit})')
    labels.extend(['Median [min–max] ms', 'Scaling / efficiency'])
    if base is not None:
        labels.append('vs baseline')
    return labels


def table(d,base=None):
    first = summary(d,1)
    rows = []
    for t in sorted(set(d['config']['threads']) | (set(base['config']['threads']) if base else set())):
        r = summary(d,t)
        scale = delta = timing = '—'
        state = r['status']
        if 'mid' in r:
            timing = '%.3f [%.3f–%.3f]' % tuple(r[k]*1000 for k in ('mid','low','high'))
        if state=='valid':
            if r['noisy']:
                state += ' · noisy'
            if first['status']=='valid':
                speed, efficiency, noisy, gain = scaling(first, r, t)
                scale = f"{speed:.2f}× / {efficiency:.1%}"
                if speed < 1:
                    clear = not noisy and r['low'] > first['high']
                    scale += ' clear slowdown' if clear else ' observed slowdown'
                    if noisy:
                        scale += ' (noisy)'
                elif noisy:
                    scale += ' descriptive'
                elif gain:
                    scale += ' clear gain'
        if base:
            delta = 'incomparable'
            if comparable(base,d) and t in base['config']['threads'] and t in d['config']['threads']:
                a = summary(base,t)
                delta = verdict(a,r,d['config']['regression'])
                if a['status']==r['status']=='valid':
                    delta += ' (%+.1f%% time)' % (100*(r['mid']/a['mid']-1))
        error = '—' if r.get('error') is None else '%.4g'%r['error']
        row = [str(t), state, error]
        if d['config']['validator'] == 'poisson':
            samples = d['samples'].get(str(t), [])
            values = [s['residual'] for s in samples if s.get('residual') is not None]
            row.append(f'{max(values):.6g}' if values else '—')
        row.extend([timing, scale])
        if base is not None:
            row.append(delta)
        rows.append(row)
    return rows


def render(d,rows,base=None):
    header = ''.join('<th>'+escape(label)+'</th>' for label in headings(d, base))
    notes = ['Timing excludes warm-up. Error and residual maxima include it.'
             if d['config']['validator']=='poisson' else 'Timing excludes warm-up. Maximum error includes it.']
    if any(row[1]=='rejected' for row in rows):
        notes.append('Rejected times are diagnostic.')
    if any('noisy' in str(row) for row in rows):
        notes.append('Noisy ratios are descriptive.')
    body = ''
    for row in rows:
        level = 'bad' if not row[1].startswith('valid') or 'regression' in row[-1] else (
            'warn' if 'noisy' in str(row) or 'incomparable' in str(row) else 'ok')
        body += '<tr class="'+level+'">'+''.join('<td>'+escape(x)+'</td>' for x in row)+'</tr>'
    meta = escape(json.dumps({k:v for k,v in d.items() if k not in ('samples','grids')},indent=2))
    links = '<a href="results.json">Raw JSON including every sample</a>'
    if base:
        links += ' · <a href="baseline.json">Baseline JSON</a> · '+escape(base['utc'])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scientific checks</title><style>
body{{margin:4% auto;padding:0 3%;max-width:1160px;color:#163047;font:16px/1.5 system-ui}}
h1{{letter-spacing:-1px}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
div,pre{{overflow:auto}}th,td{{padding:12px;text-align:left;border-bottom:1px solid #ccd}}
th{{background:#163047;color:white}}.bad{{background:#ffe0dc}}.warn{{background:#fff1cf}}
.ok{{background:#e2f6ee}}a{{color:#005e82}}pre{{background:#eef3f7;padding:16px}}
</style><main><h1>{escape(d['config']['algorithm'])}</h1>
<p>{escape(d['utc'])} · N = {d['config']['n']} · {d['config']['repeats']} measured runs per complete row</p>
<div><table><thead><tr>{header}</tr></thead>
<tbody>{body}</tbody></table></div>
<p>{' '.join(notes)}</p>
<p>{links}</p><details><summary>Build, input, environment and provenance</summary>
<pre>{meta}</pre></details></main></html>"""


def study(args, root):
    ok = True
    for opt in ('-O2','-O3'):
        for mode in ('full','early'):
            full = mode == 'full'
            name = 'poisson' if full else 'early'
            c = json.loads((ROOT/f'configs/{name}.json').read_text())
            if (c['source'],c['validator'],c['run']) != ('poisson.f90','poisson',['{exe}','{n}',mode]):
                raise ValueError('expected the bundled Poisson configuration')
            c.update(n=args.n, atol=1/args.n**2, repeats=args.repeats, timeout=30,
                     threads=sorted(set(args.threads)|{1}) if full else [1],
                     build=['gfortran',opt,'-fopenmp','-std=f2008'])
            out = root/f'{opt[1:]}-{mode}'
            print(out)
            d = run(c,out,args.fc,study=full)
            d['utc'] = root.name
            save(d,out)
            for t, grids in d.get('grids', {}).items():
                print(t, 'threads, grid orders', orders(grids))
            expected = 'valid' if full else 'rejected'
            for t in c['threads']:
                result = summary(d,t)
                ok &= result['status']==expected and 'mid' in result
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd',required=True)
    study_cmd = sub.add_parser('study', help='check Poisson grid convergence and early stopping')
    study_cmd.add_argument('--fc', default=os.getenv('FC'))
    cpus = os.cpu_count() or 1
    study_cmd.add_argument('--threads', nargs='+', type=int,
                        default=[t for t in (1,2,4,8) if t <= cpus])
    study_cmd.add_argument('--n', type=int, default=256, choices=[64,128,192,256,384,512])
    study_cmd.add_argument('--repeats', type=int, default=5)
    r = sub.add_parser('run', help='run one JSON experiment')
    r.add_argument('config',type=Path)
    r.add_argument('--trust-source',action='store_true',required=True,
                   help='confirm you reviewed and trust the local source and configuration')
    c = sub.add_parser('compare', help='compare two saved experiments')
    c.add_argument('baseline',type=Path)
    c.add_argument('candidate',type=Path)
    args = p.parse_args(argv)
    out = ROOT/'runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    if args.cmd == 'study':
        if min(args.threads) < 1 or max(args.threads) > cpus:
            p.error('thread count outside available CPU range')
        return study(args, out)
    base = None
    if args.cmd=='run':
        d = run(json.loads(args.config.read_text()),out)
    else:
        base,d = [json.loads(f.read_text()) for f in (args.baseline,args.candidate)]
        for data in (base,d):
            check(data['config'])
            if data['schema']!=2:
                raise ValueError('expected v2 results')
        out.mkdir(parents=True)
        (out/'baseline.json').write_text(json.dumps(base,indent=2,allow_nan=False))
    rows = save(d,out,base)
    print(out)
    return int(any(row[1].split()[0]!='valid' or (base is not None and not row[-1].startswith(
        ('no clear change','improvement','noisy'))) for row in rows))


def save(d,out,base=None):
    (out/'results.json').write_text(json.dumps(d,indent=2,allow_nan=False))
    rows = table(d,base)
    (out/'report.html').write_text(render(d,rows,base))
    print(' | '.join(headings(d, base)))
    for row in rows:
        print(' | '.join(row))
    return rows


def cli(argv=None):
    try:
        sys.exit(main(argv))
    except (ValueError,KeyError,TypeError,OSError,OverflowError,AttributeError) as e:
        sys.exit('Invalid experiment or file: '+str(e))


if __name__ == '__main__':
    cli()
