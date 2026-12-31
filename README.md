# SciBench

Numerical validation and performance testing for scientific code.

A Poisson solve took **4.33 ms instead of 52.39 ms** on an Apple M4.
It stopped after 128 of 1,536 sweeps and failed validation. The maximum
discrete residual was 440.255 against a limit of 10⁻⁷.

The same checks cover OpenMP scaling on macOS and Ubuntu. All 16 full
configurations passed numerical validation in the [two-host study](RESULTS.md).
Eight-thread integration reached 5.36× on the M4. On Ubuntu, the timing range
exceeded 10% of the median in every configuration.

## Quick start

Use Python 3.9+ and GNU Fortran or GNU C++ with OpenMP. Review the local
source and configuration first. `--trust-source` runs code without isolation.

```sh
python3 tool.py study
python3 tool.py run configs/integral.json --trust-source
python3 -m unittest -v
```

`study` checks [Poisson convergence](RESULTS.md#poisson-grid-study) at two optimisation
levels and requires both early stops to fail validation. Use `run` and `compare` to
[configure a single experiment or compare builds](GUIDE.md).

Open `report.html` in a printed directory or download the
[historical report](samples/report.html) with its [measurements](samples/measurements.csv)
and [manifest](samples/manifest.json).

## Acknowledgements

AI assistance supported implementation, testing, documentation and the recorded experiments.
