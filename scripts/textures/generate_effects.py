#!/usr/bin/env python3
"""Draws the small tiling textures behind the animated lava, water, gold and gems.

The shaders read these instead of computing noise for every pixel, which is what
keeps the effects cheap on weak graphics cards. Needs numpy and Pillow. The same
files come out every time.
"""
import os

import numpy as np
from PIL import Image

SIZE = 256
TEXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'materials', 'textures')
Y, X = np.mgrid[0:SIZE, 0:SIZE] / SIZE


def noise(rng, low, high, slope=1.0, raw=False):
    """Smooth tiling noise in [0, 1] (unless raw), made of waves with low to high periods per side."""
    fy, fx = np.meshgrid(np.fft.fftfreq(SIZE, 1 / SIZE), np.fft.fftfreq(SIZE, 1 / SIZE), indexing='ij')
    f = np.hypot(fx, fy)
    band = np.where((f >= low) & (f <= high), 1 / np.maximum(f, 1) ** slope, 0)
    field = np.fft.ifft2(np.fft.fft2(rng.normal(size=(SIZE, SIZE))) * band).real
    if raw:
        return field
    # Spread the values evenly, so that thresholds mean the same everywhere
    ranks = field.ravel().argsort().argsort().reshape(SIZE, SIZE)
    even = ranks / (SIZE * SIZE - 1)
    normal = (field - field.mean()) / (4 * field.std()) + 0.5
    return np.clip(0.5 * even + 0.5 * normal, 0, 1)


def scatter(rng, count, gap):
    """Points at least gap apart on the tiling square."""
    points = []
    for _ in range(100000):
        p = rng.random(2)
        if all(np.hypot(*np.minimum(abs(p - q), 1 - abs(p - q))) >= gap for q in points):
            points.append(p)
            if len(points) == count:
                break
    return points


def nearest(points):
    """For every pixel: index of the nearest point, and offset to it."""
    dx = np.stack([(X - p[0] + 0.5) % 1 - 0.5 for p in points])
    dy = np.stack([(Y - p[1] + 0.5) % 1 - 0.5 for p in points])
    index = np.hypot(dx, dy).argmin(axis=0)[None]
    return index[0], np.take_along_axis(dx, index, 0)[0], np.take_along_axis(dy, index, 0)[0]


def cracks(points, bend):
    """Plates around the points. Returns how far the edge of the plate is, and the plate."""
    away = np.sort(np.stack([np.hypot((X + bend[0] - p[0] + 0.5) % 1 - 0.5, (Y + bend[1] - p[1] + 0.5) % 1 - 0.5)
                             for p in points]), axis=0)
    first = np.stack([np.hypot((X + bend[0] - p[0] + 0.5) % 1 - 0.5, (Y + bend[1] - p[1] + 0.5) % 1 - 0.5)
                      for p in points]).argmin(axis=0)
    return away[1] - away[0], first


def save(name, *channels):
    data = np.stack([np.clip(np.rint(c * 255), 0, 255) for c in channels], axis=-1).astype(np.uint8)
    Image.fromarray(data, 'RGBA' if len(channels) == 4 else 'RGB').save(os.path.join(TEXTURES, name), optimize=True)


def main():
    # Water: slope of the waves in red and green, web of light on the bottom in blue
    rng = np.random.default_rng(1)
    height = noise(rng, 3, 14, 1.6)
    sx = np.roll(height, -1, 1) - np.roll(height, 1, 1)
    sy = np.roll(height, -1, 0) - np.roll(height, 1, 0)
    scale = 0.5 / np.percentile(np.hypot(sx, sy), 99.5)
    web = 1 - np.minimum(1, abs(noise(rng, 3, 9, 1.2) - 0.5) / 0.16)
    save('WaterWaves.png', 0.5 + sx * scale, 0.5 + sy * scale, web)

    # Lava crust: glow of the cracks between the plates in red, shade of the rock in green
    rng = np.random.default_rng(2)
    bend = [0.05 * (noise(rng, 3, 9, 1.5) - 0.5) + 0.03 * (noise(rng, 10, 40, 1.2) - 0.5) for _ in range(2)]
    big, plate = cracks(scatter(rng, 26, 0.13), bend)
    small, _ = cracks(scatter(rng, 120, 0.06), bend)
    # Some cracks are wide open, others nearly shut
    open_ = noise(rng, 2, 6, 1.5)
    glow = np.exp(-big / (0.004 + 0.030 * open_ ** 2)) + 0.45 * open_ * np.exp(-small / 0.006)
    shade = 0.45 * noise(rng, 20, 90, 0.8) + 0.35 * noise(rng, 5, 20, 1.2) + 0.2 * rng.random(26)[plate]
    save('LavaCrust.png', np.clip(glow, 0, 1), shade, open_)

    # Lava currents: speed in red and green, gas bubbles in blue (1 at the centre, 0 at the edge),
    # when each one bursts in alpha
    stream = noise(rng, 1, 4, 2.0, raw=True)
    vx = np.roll(stream, -1, 0) - np.roll(stream, 1, 0)
    vy = np.roll(stream, 1, 1) - np.roll(stream, -1, 1)
    scale = 0.5 / np.hypot(vx, vy).max()
    points = scatter(rng, 20, 0.15)
    radius = rng.uniform(0.025, 0.05, len(points))
    index, dx, dy = nearest(points)
    save('LavaFlow.png', 0.5 + vx * scale, 0.5 + vy * scale,
         np.maximum(0, 1 - np.hypot(dx, dy) / radius[index]), rng.permutation(len(points))[index] / len(points))

    # Gold and gems: four pointed stars in red, when each one lights up in green, noise in blue
    rng = np.random.default_rng(3)
    points = scatter(rng, 26, 0.13)
    size = rng.uniform(0.6, 1.0, len(points))
    index, dx, dy = nearest(points)
    dx, dy = abs(dx) / size[index], abs(dy) / size[index]
    star = np.exp(-(dx ** 2 + dy ** 2) / 0.0005)
    star += 0.75 * (np.exp(-dx / 0.008 - dy / 0.045) + np.exp(-dy / 0.008 - dx / 0.045))
    save('Glints.png', np.clip(star, 0, 1) * (np.maximum(dx, dy) < 0.12),
         rng.permutation(len(points))[index] / len(points), noise(rng, 2, 6, 1.5))

    # Ring on the water, around a creature that wades: a crest, with a fainter one inside
    r = 2 * np.hypot(X - 0.5 + 0.5 / SIZE, Y - 0.5 + 0.5 / SIZE)
    crest = np.exp(-((r - 0.84) / 0.085) ** 2) + 0.4 * np.exp(-((r - 0.48) / 0.08) ** 2)
    trough = 0.45 * np.exp(-((r - 0.65) / 0.07) ** 2)
    shade = 0.1 + 0.9 * crest / (crest + trough + 0.001)
    save('WaterRipple.png', shade, shade, shade, np.clip(np.maximum(crest, trough), 0, 1) * np.clip((1 - r) / 0.08, 0, 1))


if __name__ == '__main__':
    main()
