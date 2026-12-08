"""Marching-squares isobars (line segments as [[lat, lon], [lat, lon]])."""
import math

import numpy as np


def isobars(lats, lons, p, interval=2):
    if not np.isfinite(p).any():
        return []
    first = math.ceil(np.nanmin(p) / interval) * interval
    out = []
    for level in np.arange(first, np.nanmax(p) + 0.001, interval):
        segments = []
        for i in range(len(lats) - 1):
            for j in range(len(lons) - 1):
                corners = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
                values = [p[c] for c in corners]
                if not all(np.isfinite(values)):
                    continue
                hits = []
                for k in range(4):
                    a, b = values[k], values[(k + 1) % 4]
                    if (a < level) != (b < level):
                        f = (level - a) / (b - a)
                        (i1, j1), (i2, j2) = corners[k], corners[(k + 1) % 4]
                        hits.append([round(float(lats[i1] + f * (lats[i2] - lats[i1])), 3),
                                     round(float(lons[j1] + f * (lons[j2] - lons[j1])), 3)])
                segments += [hits[k:k + 2] for k in range(0, len(hits) - 1, 2)]
        if segments:
            out.append({"level": float(level), "segments": segments})
    return out
