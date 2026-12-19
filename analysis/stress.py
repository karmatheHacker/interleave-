"""Post-freeze synthetic stress test. No data access, refitting or model requests."""

from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Setting:
    law: str = "lognormal"
    latency: float = 20
    step: float = 1
    chars: int = 128
    rate: float = 0.1
    length: int = 32
    resolution: float = 0.001
    padding: str = "none"


GRID = dict(
    law=("lognormal", "weibull", "bimodal"),
    latency=(0.1, 2, 20, 300, 3600),
    step=(0.05, 1, 10, 120),
    chars=(8, 128, 2048, 32768),
    rate=(0, 0.01, 0.1, 0.5, 0.95),
    length=(4, 32, 256),
    resolution=(0.001, 1, 10, 60),
    padding=("none", "uniform", "sampled", "length-aware", "budgeted"),
)
SENSORS = ("S1", "S2", "S3", "S4")


def settings(rng):
    """Single factors and a complete policy × clock grid, then joint random draws."""
    base = Setting()
    for key, levels in GRID.items():
        if key in ("padding", "resolution"):
            continue
        for level in levels:
            if level != getattr(base, key):
                yield "sweep", f"{key}={level}", replace(base, **{key: level})
    for pad in GRID["padding"]:
        for tick in GRID["resolution"]:
            yield (
                "cross",
                f"{pad} @ {tick}s",
                replace(base, padding=pad, resolution=tick),
            )
    for i in range(24):
        values = {k: levels[rng.integers(len(levels))] for k, levels in GRID.items()}
        yield "joint", f"random {i + 1:02}", Setting(**values)


def _times(rng, spec, n, length):
    """One multiplicative pace draw per session, independent timing noise per call."""
    shape = (n, length)
    pace = rng.lognormal(0, 0.3, (n, 1))
    chars = np.maximum(1, np.rint(spec.chars * rng.lognormal(0, 0.8, shape))).astype(
        int
    )
    service = pace * spec.step * rng.lognormal(0, 0.5, shape) + chars / 100
    if spec.law == "lognormal":
        latency = rng.lognormal(0, 0.7, shape)
    elif spec.law == "weibull":
        latency = rng.weibull(0.65, shape)
    elif spec.law == "bimodal":
        latency = rng.choice([0.1, 10.0], shape) * rng.lognormal(0, 0.35, shape)
    else:
        raise ValueError(spec.law)
    return chars, service, spec.latency * latency


def _pad(gap, y, target, budgeted):
    """Only delay negative gaps. Spend a finite budget in chronological order."""
    delay = np.where(y, 0, np.maximum(0, target - gap))
    if budgeted:
        spent = np.minimum(np.cumsum(delay, axis=1), 30)
        delay = np.diff(spent, axis=1, prepend=0)
    return gap + delay


def _simulate(rng, spec, a, b, sessions=64):
    chars, service, latency = _times(rng, spec, sessions, spec.length)
    shape = chars.shape
    y = rng.random(shape) < spec.rate
    gap = service + y * latency
    phase = rng.uniform(0, 60, (sessions, 1))
    runtime = rng.lognormal(0, 1, shape)
    external = rng.random(shape) < 0.1

    # Independent synthetic references give the attacker a distribution even
    # at zero interjection rate. Never estimate the detector on synthetic data.
    ref_chars, baseline, reply = _times(rng, spec, 4096, 1)
    ref = (baseline + reply).ravel()
    sample = rng.integers(len(ref), size=shape)
    if spec.padding == "none":
        target = gap
    elif spec.padding == "uniform":
        target = rng.uniform(0, np.quantile(ref, 0.95), shape)
    elif spec.padding == "sampled":
        target = ref[sample]
    elif spec.padding in ("length-aware", "budgeted"):
        residual = ref - (a + b * ref_chars.ravel())
        target = residual[sample] + (a + b * chars)
    else:
        raise ValueError(spec.padding)
    padded = _pad(gap, y, target, spec.padding == "budgeted")
    return gap, padded, chars, y, phase, runtime, external


def _views(trace, resolution, a, b):
    """Floor clocks before differencing. Ground truth stays in native event order."""
    gap, padded, chars, y, phase, runtime, external = trace
    sid = np.broadcast_to(np.arange(len(y))[:, None], y.shape)
    # First anchor is a result. Subsequent ones follow the previous tool run.
    start = phase + np.cumsum(
        np.c_[np.zeros(len(y)), (padded + runtime)[:, :-1]], axis=1
    )
    end_tick = np.floor((start + padded) / resolution)
    observed = (end_tick - np.floor(start / resolution)) * resolution
    full = {"gap": observed.ravel(), "residual": (observed - (a + b * chars)).ravel()}
    yield "S1", sid.ravel(), y.ravel(), full, (gap.ravel(), padded.ravel())
    # One assistant response per call. A provider sees the intervening runtime.
    consecutive = np.diff(end_tick, axis=1) * resolution
    yield "S2", sid[:, 1:].ravel(), y[:, 1:].ravel(), {"gap": consecutive.ravel()}, None
    yield "S3", sid.ravel(), y.ravel(), {"gap": observed.ravel()}, None
    # No initial external timestamp. Count any delivery since the previous
    # visible effect, excluding its own label. Never pair across sessions.
    row, col = np.nonzero(external)
    valid = row[1:] == row[:-1]
    delta = np.diff(end_tick[row, col])[valid] * resolution
    any_delivery = np.diff(y.cumsum(axis=1)[row, col])[valid] > 0
    yield "S4", row[1:][valid], any_delivery, {"gap": delta}, None


def _failure(point, score):
    area, precision = point[f"{score}_auroc"], point[f"{score}_precision_90"]
    if area is None or precision is None:
        return "NA"
    if area < 0.80:
        return "both" if precision < 0.50 else "AUROC"
    return "P90" if precision < 0.50 else "neither"


def _worst(cells, sensor, metric):
    key = ("residual" if sensor == "S1" else "gap") + "_" + metric
    supported = (
        c for c in cells if c["sensor"] == sensor and c["point"][key] is not None
    )
    cell = min(supported, key=lambda c: c["point"][key], default=None)
    return None if cell is None else cell["scenario"]


def run(seed, a, b):
    """Run once with int(freeze_sha[:8], 16) and the two frozen dev coefficients."""
    from evidence import evaluate

    design, traces, bootstrap = np.random.SeedSequence(seed).spawn(3)
    bootstrap_seed = int(bootstrap.generate_state(1)[0])
    streams = {}
    cells = []
    for section, name, spec in settings(np.random.default_rng(design)):
        # The same latent sessions face all policies and resolutions.
        latent = replace(spec, padding="none", resolution=0.001)
        if latent not in streams:
            streams[latent] = traces.spawn(1)[0]
        trace = _simulate(np.random.default_rng(streams[latent]), spec, a, b)
        for sensor, sid, y, scores, cost in _views(trace, spec.resolution, a, b):
            stats = evaluate(sid, y, scores, seed=bootstrap_seed, cost=cost)
            score = "residual" if sensor == "S1" else "gap"
            cells.append(
                dict(
                    section=section,
                    scenario=name,
                    sensor=sensor,
                    score=score,
                    failure=_failure(stats["point"], score),
                    **asdict(spec),
                    **stats,
                )
            )
    worst = {
        sensor: {k: _worst(cells, sensor, k) for k in ("auroc", "precision_90")}
        for sensor in SENSORS
    }
    plot(cells)
    return dict(synthetic=True, seed=seed, cells=cells, worst=worst)


def plot(cells, path="figures/stress.png"):
    """Keep every setting visible, including null and unsupported cells."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from source import CANARY

    rows = {}
    for cell in cells:
        rows.setdefault(cell["scenario"], {})[cell["sensor"]] = cell
    palette = {
        "neither": ("OK", "#c2e7da", "#114e41"),
        "AUROC": ("A", "#fdc078", "#61350a"),
        "P90": ("P", "#bacff1", "#142f59"),
        "both": ("A+P", "#a43455", "white"),
        "NA": ("NA", "#e3e7eb", "#465569"),
    }
    sections = {
        "sweep": "One factor at a time",
        "cross": "Padding policy × timestamp resolution",
        "joint": "Random combinations of all factors",
    }
    height = len(rows) + 1.5 * len(sections) + 5
    fig, ax = plt.subplots(figsize=(12, height * 0.23))
    fig.subplots_adjust(0.025, 0.01, 0.98, 0.99)
    ax.set(xlim=(0, 12), ylim=(height, 0))
    ax.axis("off")

    def label(x, y, value, color="#24354b", size=9, weight="normal", align="left"):
        ax.text(
            x,
            y,
            value,
            color=color,
            fontsize=size,
            weight=weight,
            ha=align,
            va="center",
        )

    label(0, 0.7, "Synthetic timing stress test", size=17, weight="bold")
    label(
        0,
        2,
        "A = AUROC below 0.80     P = precision at 90% recall below 0.50     "
        "OK = neither     NA = insufficient support or undefined",
    )
    label(
        0,
        3,
        "Point estimates   •   S1 uses the frozen residual. S2–S4 use raw gaps. "
        "S4 observes a random 10% of calls.",
    )
    x = (0, 1.95, 2.98, 3.85, 4.68, 5.53, 6.28, 6.98, 7.9)
    titles = (
        "Scenario",
        "Law",
        "Scale (s)",
        "Step (s)",
        "Chars",
        "Rate",
        "Gaps",
        "Tick (s)",
        "Padding",
    )
    for col, title in zip(x, titles):
        label(col, 4.2, title, weight="bold")
    for i, sensor in enumerate(SENSORS):
        label(9.6 + 0.65 * i, 4.2, sensor, weight="bold", align="center")

    last = None
    y = 4.25
    for index, (scenario, views) in enumerate(rows.items()):
        row = views["S1"]
        if row["section"] != last:
            last = row["section"]
            label(0, y + 1.3, sections[last], "#065f63", 10, "bold")
            y += 1.5
        y += 1
        if index % 2 == 0:
            ax.add_patch(Rectangle((0, y - 0.5), 9.25, 1, color="#f3f6f9"))
        for col, value in zip(x, (scenario, *(row[k] for k in GRID))):
            label(col, y, value)
        for i, sensor in enumerate(SENSORS):
            symbol, fill, ink = palette[views[sensor]["failure"]]
            center = 9.6 + 0.65 * i
            ax.add_patch(Rectangle((center - 0.318, y - 0.47), 0.636, 0.94, fc=fill))
            label(center, y, symbol, ink, 8, "bold", "center")
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(path, dpi=160, metadata={"Description": CANARY})
    plt.close(fig)
