# Experiments and comparisons

## Run a case

After the [quick start](README.md#quick-start), run the two Poisson cases separately.

```sh
python3 tool.py run configs/poisson.json --trust-source
python3 tool.py run configs/early.json --trust-source
```

The second command returns 1 as expected. The early stop violates both
numerical limits. Its timings are diagnostic. Each run saves a source
snapshot, build command, compiler version, Git state, hashes, per-process
records and an offline report under `runs/`. Keep machine paths and logs private.

## Add a program

Copy [integral.json](configs/integral.json). Put a single `.cpp` or `.f90`
file in the project root. Set `source` and choose `g++` or `gfortran` with
`-fopenmp` and [supported flags](experiment.py). macOS tries the versioned
`-15` driver first. Linux tries the unversioned driver first.

The runner appends the source and output paths to `build`. Start `run` with
`{exe}`, include `{n}` once and use literal arguments matching
`[A-Za-z0-9_=+.-]+`. Both arrays run without a shell.

For `scalar`, print five whitespace-separated fields on stdout.

```text
algorithm_id  input_size  actual_team_size  wall_seconds  scalar_value
```

Use a distinct algorithm ID per workload and measure the same work with
a monotonic clock. The runner checks the declared ID, size, actual team,
positive finite time and finite result. Absolute error must be at most
`atol + rtol × abs(expected)`. The example integrates 4/(1+x²) on [0,1]
against π. For `poisson`, `atol` and `residual` may tighten the
[field checks](GUIDE.md#numerical-contract).

Use sorted unique thread counts starting at 1 and 3–30 repeats. The runner
sets `OMP_DYNAMIC=FALSE` and `OMP_NUM_THREADS` for each team. Build timeout
is 60 s. The process timeout is configurable up to 300 s.

## Numerical contract

On the unit square solve −Δu = 2π² sin(πx) sin(πy) with homogeneous Dirichlet
data. The continuous solution is sin(πx) sin(πy). N counts intervals per axis,
h = 1/N, with (N+1)² points. Starting from zero, update each interior point
towards (sum of four neighbours + h²f)/4 with relaxation 2/(1+sin(π/N)).
Red then black updates with a barrier after each colour form a sweep.
Each colour reads the opposite colour, so its points can run concurrently.

Fixing 6N sweeps holds work constant. Acceptance requires exact zero boundaries,
finite values, maximum absolute error ≤ h² and maximum absolute discrete residual
|N²(4u − sum of neighbours) − f| ≤ 1e−7. These tolerances suit this smooth
mode in double precision. The leading discretisation error is about π²h²/12.
Python recomputes both checks from the complete field. In `study`, at N = 32, 64, 128
each full build/thread pair must also show log2(error_coarse/error_fine) in
[1.9, 2.1] on both refinements. This checks spatial order separately from
iteration convergence. The check covers this manufactured mode.

The early branch stops after N/2 sweeps. Its numerical rejection takes
precedence over the sweep mismatch. Even an accurate field with a different
sweep count is incomparable. The input hash describes requested work.
Actual work is checked from solver output. Validation relies on the reported
algorithm, grid, sweep count and team size.

The solver prints `algorithm N sweeps team_size wall_seconds`. Its `field.bin`
stores native-endian binary64 values with x varying fastest. Run a short
study with `python3 tool.py study --n 64 --threads 1 2 --repeats 3`.
Use `--fc` to select a Fortran compiler. The original `bench.py` command
forwards its arguments to `study`.

## Compare two runs

Run the same configuration in each checkout. Compare the printed results
paths, replacing the examples below with the actual directories.

```sh
python3 tool.py compare runs/BASE/results.json runs/NEXT/results.json
```

## Comparison rules

The warm-up and every repeat must pass. Maximum error and Poisson residual
include warm-up on the selected grid. Timings exclude it. A range over `noise` times the median flags noise.

- **Scaling** uses one build. Speedup is the one-thread median divided by
  the team median. Efficiency divides speedup by team size. A clear gain
  or slowdown requires two quiet, disjoint ranges. The team range lies
  below the single-thread range for a gain and above it for a slowdown.
- **Regression** compares the same team across runs. Match host, OpenMP
  environment, workload, validation settings, grid study, repeats, thresholds
  and the hashes of `experiment.py` and `validate.py`. All tool hashes are
  saved, including the CLI and report code, whose changes alone do not
  block comparisons. Program revisions, compilers, flags and timeouts may
  differ. Change the algorithm ID when changing the method.
  A tolerance failure against a valid baseline is a numerical regression.
  For quiet, disjoint ranges, a median time increase above `regression`
  signals a slowdown. A decrease above that threshold signals improvement.

Both thresholds default to 10% in the examples. These filters do not
establish statistical significance. Failed checks, regressions and
incomparable pairs return 1. Noise alone returns 0.

## Batch examples

[Slurm](examples/hx2.slurm) and [PBS Pro](examples/cx3-hx1.pbs) request
eight CPUs for one process. Check modules, shared paths, queue and
whole-node requirements. See [validation scope](RESULTS.md#validation-scope).
