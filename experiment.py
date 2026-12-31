"""Small trusted-source runner. Configurations cannot choose a shell or arbitrary executables."""
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import median

from validate import validate

ROOT = Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def info(*cmd):
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


FLAGS = {'-O0','-O1','-O2','-O3','-fopenmp','-std=c++17','-std=f2008',
         '-g','-Wall'}


def check(c):
    keys = set('source build run n algorithm validator atol threads repeats timeout noise regression'.split())
    scalar = c['validator'] == 'scalar'
    if c['validator'] not in ('scalar','poisson') or set(c) != keys | (
            {'expected','rtol'} if scalar else {'residual'}):
        raise ValueError('unknown validator or incorrect keys, see configs/')
    compiler = {'cpp':'g++','f90':'gfortran'}
    if not re.fullmatch(r'[a-zA-Z0-9_-]+\.(cpp|f90)', c['source']):
        raise ValueError('use a single source filename in the project root')
    build, run = c['build'], c['run']
    if (type(build) != list or not build or build[0] != compiler[c['source'].split('.')[-1]]
            or '-fopenmp' not in build or not set(build[1:]) <= FLAGS):
        raise ValueError('unsupported compiler or flag')
    if (type(run) != list or run[:1] != ['{exe}'] or run.count('{n}') != 1
            or any(a != '{n}' and not re.fullmatch(r'[A-Za-z0-9_=+.-]+',a) for a in run[1:])):
        raise ValueError('run needs {exe} followed by {n} and optional literal arguments')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',c['algorithm']):
        raise ValueError('invalid algorithm ID')
    if type(c['n']) != int or not 1 <= c['n'] <= 10**9:
        raise ValueError('invalid n')
    if not scalar and (c['algorithm'] != 'rb-sor-v1' or not 16 <= c['n'] <= 512):
        raise ValueError('invalid Poisson contract')
    if (type(c['threads']) != list or 1 not in c['threads'] or
            any(type(t) != int or not 1 <= t <= 256 for t in c['threads'])
            or sorted(set(c['threads'])) != c['threads']):
        raise ValueError('use sorted unique thread counts starting at one')
    if type(c['repeats']) != int or not 3 <= c['repeats'] <= 30:
        raise ValueError('use 3 to 30 repeats')
    for k in ['timeout','noise','regression','atol'] + (['rtol','expected'] if scalar else ['residual']):
        v = c[k]
        if type(v) not in (float,int) or not math.isfinite(v) or (k != 'expected' and v < 0):
            raise ValueError('invalid '+k)
    if scalar and not math.isfinite(c['atol'] + c['rtol']*abs(c['expected'])):
        raise ValueError('nonfinite tolerance')
    if not 0 < c['timeout'] <= 300:
        raise ValueError('invalid timeout')


def invoke(argv, folder, timeout, threads=1):
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_DYNAMIC='FALSE')
    try:
        p = subprocess.run(argv, cwd=folder, env=env, timeout=timeout,
                           capture_output=True, text=True, errors='replace')
        return dict(argv=argv, code=p.returncode, stdout=p.stdout, stderr=p.stderr,
                    status='failed' if p.returncode else 'ok')
    except subprocess.TimeoutExpired as exc:
        return dict(argv=argv, status='timeout', stderr=str(exc))
    except OSError as exc:
        return dict(argv=argv, status='failed', stderr=str(exc))


def assess(c, raw, folder, t):
    n = c['n']
    if c['validator'] == 'poisson':
        data = (folder/'field.bin').read_bytes()
        result = validate(raw,data,n,t)
        result['sha256'] = digest(data)
        if result['status'] == 'valid' and (
                result['error'] > c['atol'] or result['residual'] > c['residual']):
            result['status'] = 'rejected'
        return result
    label, size, team, seconds, value = raw.split()
    seconds, value = float(seconds), float(value)
    error = abs(value-c['expected'])
    if not all(map(math.isfinite,(value,seconds,error))) or seconds <= 0:
        raise ValueError('invalid time or result')
    if (label,int(size),int(team)) != (c['algorithm'],n,t):
        return dict(status='incomparable')
    limit = c['atol'] + c['rtol']*abs(c['expected'])
    return dict(status='valid' if error <= limit else 'rejected',
                seconds=seconds, value=value, error=error)


def trial(c, exe, folder, t):
    folder.mkdir()
    argv = [str(exe)]+[str(c['n']) if a=='{n}' else a for a in c['run'][1:]]
    r = invoke(argv,folder,c['timeout'],t)
    if r['status'] == 'ok':
        try:
            r.update(assess(c,r['stdout'],folder,t))
        except (ValueError,OSError) as e:
            r.update(status='malformed', reason=str(e))
    (folder/'raw.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    return r


def run(c, out, compiler=None, study=False):
    check(c)
    source = ROOT/c['source']
    if source.is_symlink() or not source.is_file():
        raise ValueError('missing or linked source')
    name = c['build'][0]
    options = [name+'-15',name] if sys.platform == 'darwin' else [name,name+'-15']
    fc = shutil.which(compiler) if compiler else next(filter(None, map(shutil.which, options)), None)
    if not fc:
        raise ValueError('missing GNU compiler '+name)
    fc = str(Path(fc).absolute())
    out.mkdir(parents=True)
    snapshot = out/source.name
    snapshot.write_bytes(source.read_bytes())
    exe = out/'program'
    model = None
    if Path('/proc/cpuinfo').exists():
        model = next((line.split(':',1)[1].strip() for line in
                      Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')),None)
    elif sys.platform=='darwin':
        model = info('sysctl','-n','machdep.cpu.brand_string')
    host = dict(model=model,os=platform.platform(), cpu=platform.machine(), count=os.cpu_count(),
                node_hash=digest(platform.node().encode()),
                omp={k:v for k,v in os.environ.items() if k.startswith(('OMP_','GOMP_'))
                     and k not in ('OMP_DYNAMIC','OMP_NUM_THREADS')})
    build = invoke([fc,*c['build'][1:],str(snapshot),'-o',str(exe)],out,60)
    work = {k:c[k] for k in c if k not in ('build','source','threads','timeout','noise','regression','repeats')}
    d = dict(schema=2, utc=out.name, host=host, config=c, build=build,
             input_hash=digest(json.dumps(work,sort_keys=True).encode()),
             compiler=info(fc,'--version'), python=sys.version, source_hash=digest(snapshot.read_bytes()),
             head=info('git','rev-parse','--verify','HEAD') if (ROOT/'.git').exists() else None,
             dirty=info('git','status','--porcelain') if (ROOT/'.git').exists() else None,
             tools={f:digest((ROOT/f).read_bytes()) for f in
                    ['experiment.py','validate.py','tool.py','bench.py']}, samples={})
    if build['status'] != 'ok':
        return d
    if study:
        d['grids'] = {}
    for t in c['threads']:
        if study:
            d['grids'][str(t)] = [
                trial(dict(c, n=n, atol=1/n**2), exe, out/f't{t}-grid{n}', t)
                for n in (32,64,128)]
        records = d['samples'][str(t)] = []
        for i in range(c['repeats']+1):
            r = trial(c, exe, out/f't{t}-{i}', t)
            records.append(r)
            if r['status'] in ('failed','timeout'):
                break
    return d


def orders(grids):
    if len(grids)!=3 or any(g['status']!='valid' or not g['error']>0 for g in grids):
        return []
    return [math.log2(a['error']/b['error']) for a,b in zip(grids,grids[1:])]


def summary(d,t):
    c = d['config']
    if d['build']['status'] != 'ok':
        return dict(status='build-'+d['build']['status'])
    rows = d['samples'].get(str(t),[])
    scalar = c.get('validator') == 'scalar'
    errors = ([abs(r['value'] - c['expected']) for r in rows if 'value' in r] if scalar
              else [r['error'] for r in rows if 'error' in r])
    result = dict(error=max(errors,default=None))
    bad = [r['status'] for r in rows if r['status'] != 'valid']
    # Only consistently rejected samples may show a diagnostic time.
    if bad and any(r['status'] != 'rejected' for r in rows):
        return dict(result,status=bad[0])
    if len(rows) != c['repeats']+1:
        return dict(result,status='incomplete')
    if 'grids' in d:
        rates = orders(d['grids'].get(str(t),[]))
        if len(rates)!=2 or not all(1.9 <= rate <= 2.1 for rate in rates):
            return dict(result,status='grid-failed')
    if any(not math.isfinite(r['seconds']) or r['seconds'] <= 0 for r in rows):
        return dict(status='malformed')
    if scalar:
        if len(errors) != len(rows) or not all(map(math.isfinite, errors)):
            return dict(status='malformed')
        if not bad and result['error'] > c['atol'] + c['rtol']*abs(c['expected']):
            return dict(result,status='rejected')
    elif not bad and any(not (r['sweeps']==6*c['n'] and 0 <= r['error'] <= min(c['atol'],1/c['n']**2)
                              and 0 <= r['residual'] <= min(c['residual'],1e-7)) for r in rows):
        return dict(result,status='rejected')
    times = [r['seconds'] for r in rows[1:]]
    mid = median(times)
    return dict(result,status='rejected' if bad else 'valid',mid=mid,low=min(times),high=max(times),
                noisy=max(times)-min(times)>mid*c['noise'])


def scaling(first, row, threads):
    speed = first['mid'] / row['mid']
    noisy = first['noisy'] or row['noisy']
    return speed, speed/threads, noisy, not noisy and row['high'] < first['low']


def verdict(a,b,threshold):
    if a['status'] != 'valid':
        return 'baseline '+a['status']
    if b['status'] != 'valid':
        return 'numerical regression' if b['status']=='rejected' else b['status']
    if a['noisy'] or b['noisy']:
        return 'noisy'
    if b['mid'] > a['mid']*(1+threshold) and b['low'] > a['high']:
        return 'performance regression'
    if b['mid'] < a['mid']*(1-threshold) and b['high'] < a['low']:
        return 'improvement'
    return 'no clear change'


def comparable(a,b):
    return (('grids' in a)==('grids' in b) and a['schema']==b['schema']==2 and a['host']==b['host']
            and a['input_hash']==b['input_hash']
            and all(a['tools'].get(f) and a['tools'][f] == b['tools'].get(f)
                    for f in ('experiment.py', 'validate.py'))
            and all(a['config'][k]==b['config'][k] for k in a['config']
                    if k not in ('source','build','threads','timeout')))
