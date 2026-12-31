# CPU experiments · 30 December 2026 UTC

All 16 combinations of host, workload and OpenMP team size passed validation.
Maximum absolute error was below 1.0e−12 for 40 million integration panels
and about 1.255e−5 for Poisson with 256 intervals per axis.

## Reproduction

Run `python3 tool.py run configs/integral.json --trust-source` and repeat
with `configs/poisson.json` on each host. Keep both JSON files. The runs used matching sources, runner hashes and
configurations, GNU `-O2` and one warm-up followed by five fresh measured
processes per team. Team sizes were checked. Threads were unpinned and
actual core placement was unmeasured.

* Apple M4 — 4 performance and 6 efficiency cores, macOS 27.3.1,
  Homebrew GCC 15.3.0, Python 3.14.7.
* Core Ultra 7 265K — 20 cores, one thread per core, Ubuntu 26.04.1 LTS,
  GCC 15.2.0, Python 3.14.4.

## Timing distribution

Median [minimum–maximum] in ms. An asterisk means range above 10% of median.

Case | 1 thread | 2 threads | 4 threads | 8 threads
---|---|---|---|---
Mac integral | 33.098 [32.432–34.120] | 16.963 [16.717–17.325] | 8.769 [8.706–9.071] | 6.178 [6.001–6.325]
Mac Poisson | 52.660 [52.296–53.593] | 45.728 [42.804–46.352] | 44.868 [43.375–55.359]* | 101.488 [95.046–107.048]*
Ubuntu integral | 30.466 [28.199–32.510]* | 41.309 [15.206–43.553]* | 22.496 [8.897–24.213]* | 13.577 [11.889–16.709]*
Ubuntu Poisson | 68.215 [63.785–71.695]* | 115.348 [48.131–325.570]* | 106.170 [38.356–135.713]* | 125.215 [39.087–232.313]*

On the M4, eight-thread integration achieved 5.36× speedup and 67%
efficiency. Eight-thread Poisson took longer than one thread. Poisson
uses two barriers per sweep, while integration uses a single parallel loop
and reduction. Every Ubuntu timing range exceeded 10% of its median. The
cross-host comparison marked each team size incomparable.

## Poisson grid study

The separate M4 study used the original `bench.py` at 04:20 UTC.
Reproduce it with `python3 tool.py study`. Each build and mode gets a
separate report. Timing covers team creation, sweeps and barriers,
excluding allocation, forcing, I/O and validation.

N = 256, 255² interior points, 1536 sweeps, 99,878,400 point updates per
full solve. Every full configuration passed. Maximum error was 1.2550e−5
(limit 1.5259e−5), with residual 7.85e−10 (limit 1e−7). Grid errors of
8.0358e−4, 2.0082e−4 and 5.0201e−5 gave orders 2.00052 and 2.00013.

At -O2 the early branch took 4.331 ms versus 52.392 ms for the full
one-thread solve. It performed only 128 sweeps and returned error 0.17979
and residual 440.255. Both early cases failed the numerical gate.

The shortest valid median was -O2 with four threads, but the range exceeded
the noise threshold. The -O3 four-thread result cleared the rule against
its own baseline while remaining slower than single-thread -O2. Eight threads
lost time in both builds. Fixed run order, system load and CPU frequency can affect timings.

### Solver wall times

Build | Threads | Mode | Gate | Median ms | Min–max ms | S | E | Evidence
---|---:|---|---|---:|---:|---:|---:|---
O2 | 1 | full | valid | 52.392 | 51.901–53.171 | 1.00 | 100.0% | baseline
O2 | 2 | full | valid | 45.029 | 39.025–47.531 | 1.16 | 58.2% | noisy
O2 | 4 | full | valid | 40.411 | 40.001–44.261 | 1.30 | 32.4% | noisy
O2 | 8 | full | valid | 86.120 | 85.802–89.841 | 0.61 | 7.6% | clear slowdown
O2 | 1 | early | rejected | 4.331 | 4.306–4.385 | — | — | —
O3 | 1 | full | valid | 80.312 | 79.963–82.160 | 1.00 | 100.0% | baseline
O3 | 2 | full | valid | 64.292 | 61.334–64.728 | 1.25 | 62.5% | clear gain
O3 | 4 | full | valid | 58.496 | 56.575–59.221 | 1.37 | 34.3% | clear gain
O3 | 8 | full | valid | 94.047 | 89.221–99.686 | 0.85 | 10.7% | observed slowdown (noisy)
O3 | 1 | early | rejected | 6.687 | 6.621–6.914 | — | — | —

S = median(T₁)/median(Tₚ) for each build and E = S/p. Rejected runs show
diagnostic times only. A clear gain or slowdown requires disjoint timing ranges,
each spanning at most 10% of its median. See the separate
[between-run comparison](GUIDE.md#comparison-rules).

## Data provenance

The [report](samples/report.html) summarises five historical runs. The
[CSV](samples/measurements.csv) preserves 84 original Poisson records and
96 records from the two-host study. Filter by study, build, mode and team,
then use stages 1–5 for medians and ranges in seconds. The other stages
record warm-up and grid checks.

The [manifest](samples/manifest.json) identifies the uncommitted source
snapshots used before the shared runner by their SHA-256 hashes, alongside
UTC times, compiler versions and inputs. The Fortran source is unchanged.
The current C++ source omits the old test branches. The export omits user paths, host IDs, logs, executables and fields.
Field hashes support checks against the retained local binaries.

Verify the CSV against `measurements_sha256` with
`shasum -a 256 samples/measurements.csv`.

## Validation scope

The historical suite passed 18 tests on each host. The current suite
passed 19 on macOS.
The static job examples passed local `bash -n` checks. Remote CI and
cluster jobs have not been run.
