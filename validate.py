"""Check a native binary64 solution independently of the Fortran solver."""
from array import array
import math


def validate(raw, field, n, threads):
    algorithm, grid, steps, actual, seconds = raw.split()
    grid, steps, actual = map(int, (grid, steps, actual))
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("invalid wall time")
    if grid != n or algorithm != 'rb-sor-v1' or actual != threads:
        return dict(status='incomparable', seconds=seconds)
    u = array('d', field)
    width = n + 1
    if len(u) != width**2 or not all(map(math.isfinite, u)):
        raise ValueError("wrong field size or nonfinite value")
    if any(u[:width] + u[-width:] + u[::width] + u[n::width]):
        raise ValueError("nonzero boundary")
    sine = [math.sin(math.pi*i/n) for i in range(width)]
    error = residual = 0.
    for j in range(1, n):
        for i in range(1, n):
            p = j*width + i
            exact = sine[i]*sine[j]
            lap = (4*u[p]-u[p-1]-u[p+1]-u[p-width]-u[p+width])*n*n
            error = max(error, abs(u[p]-exact))
            residual = max(residual, abs(lap-2*math.pi**2*exact))
    if residual > 1e-7 or error > 1/n**2:
        status = 'rejected'
    elif steps != 6*n:
        status = 'incomparable'
    else:
        status = 'valid'
    return dict(status=status, seconds=seconds, error=error, sweeps=steps,
                residual=residual if math.isfinite(residual) else None)
