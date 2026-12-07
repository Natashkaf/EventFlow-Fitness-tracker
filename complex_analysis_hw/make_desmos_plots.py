# -*- coding: utf-8 -*-
"""Desmos-like plots for TFKP homework."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parent

DESMOS_BLUE = "#2D70B3"
DESMOS_RED = "#C74440"
DESMOS_GREEN = "#388C46"
DESMOS_PURPLE = "#6042A6"
DESMOS_ORANGE = "#FA7E19"
DESMOS_GRAY = "#666666"
GRID = "#D9D9D9"
AXIS = "#222222"


def desmos_axes(ax, xlim, ylim):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.set_facecolor("white")
    ax.figure.patch.set_facecolor("white")
    ax.grid(True, which="major", color=GRID, linewidth=0.9, zorder=0)
    ax.set_axisbelow(True)
    ax.axhline(0, color=AXIS, lw=1.3, zorder=2)
    ax.axvline(0, color=AXIS, lw=1.3, zorder=2)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(colors=DESMOS_GRAY, labelsize=10)
    dx = (xlim[1] - xlim[0]) * 0.03
    dy = (ylim[1] - ylim[0]) * 0.03
    ax.annotate(
        "",
        xy=(xlim[1], 0),
        xytext=(xlim[1] - dx, 0),
        arrowprops=dict(arrowstyle="->", color=AXIS, lw=1.3),
        zorder=3,
    )
    ax.annotate(
        "",
        xy=(0, ylim[1]),
        xytext=(0, ylim[1] - dy),
        arrowprops=dict(arrowstyle="->", color=AXIS, lw=1.3),
        zorder=3,
    )
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.text(xlim[1] - dx * 1.2, -dy * 1.6, "x", fontsize=12, color=AXIS)
    ax.text(dx * 1.2, ylim[1] - dy * 1.8, "y", fontsize=12, color=AXIS)


def plot_region():
    fig, ax = plt.subplots(figsize=(7.2, 5.2), dpi=160)
    desmos_axes(ax, (-0.6, 3.5), (-1.7, 1.3))

    xx = np.linspace(0, 2.999, 500)
    yy = np.linspace(-0.999, -0.001, 400)
    X, Y = np.meshgrid(xx, yy)
    mask = (X - 1) ** 2 + Y**2 > 1
    ax.contourf(
        X,
        Y,
        mask.astype(float),
        levels=[0.5, 1.5],
        colors=[DESMOS_BLUE],
        alpha=0.28,
        zorder=1,
    )

    th = np.linspace(0, 2 * np.pi, 500)
    ax.plot(1 + np.cos(th), np.sin(th), color=DESMOS_BLUE, lw=2.4, ls="--", zorder=4)

    ax.plot([0, 3], [0, 0], color=DESMOS_ORANGE, lw=2.2, ls="--", zorder=3)
    ax.plot([0, 3], [-1, -1], color=DESMOS_ORANGE, lw=2.2, ls="--", zorder=3)
    ax.plot([0, 0], [-1, 0], color=DESMOS_GREEN, lw=2.6, zorder=3)
    ax.plot([3, 3], [-1, 0], color=DESMOS_GREEN, lw=2.2, ls="--", zorder=3)

    for pt in [(0, 0), (3, 0), (0, -1), (3, -1), (1, -1)]:
        ax.plot(*pt, "o", ms=7, mfc="white", mec=DESMOS_ORANGE, mew=1.8, zorder=5)

    ax.text(2.35, -0.48, "D", fontsize=18, color=DESMOS_BLUE, fontweight="bold", style="italic")
    ax.text(1.05, 0.55, r"$|z-1|=1$", fontsize=11, color=DESMOS_BLUE)
    ax.text(3.08, -0.55, r"$x=3$", fontsize=10, color=DESMOS_GREEN)
    ax.text(-0.55, -0.55, r"$x=0$", fontsize=10, color=DESMOS_GREEN)
    ax.text(1.55, -1.22, r"$y=-1$", fontsize=10, color=DESMOS_ORANGE)
    ax.text(1.7, 0.12, r"$y=0$", fontsize=10, color=DESMOS_ORANGE)

    plt.tight_layout()
    fig.savefig(OUT / "region_task6.png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close()


def plot_ellipse():
    fig, ax = plt.subplots(figsize=(6.2, 5.6), dpi=160)
    desmos_axes(ax, (-1.8, 1.8), (-3.6, 3.6))

    t = np.linspace(0, 2 * np.pi, 600)
    ax.plot(np.cos(t), 3 * np.sin(t), color=DESMOS_PURPLE, lw=2.8, zorder=4)

    for pt in [(1, 0), (-1, 0), (0, 3), (0, -3)]:
        ax.plot(*pt, "o", color=DESMOS_PURPLE, ms=7, zorder=5)

    ax.text(1.08, 0.18, "1", fontsize=12, color=DESMOS_PURPLE)
    ax.text(-1.35, 0.18, "-1", fontsize=12, color=DESMOS_PURPLE)
    ax.text(0.12, 3.05, "3", fontsize=12, color=DESMOS_PURPLE)
    ax.text(0.12, -3.35, "-3", fontsize=12, color=DESMOS_PURPLE)
    ax.text(0.35, 1.6, r"$x^2+\dfrac{y^2}{9}=1$", fontsize=13, color=DESMOS_PURPLE)

    plt.tight_layout()
    fig.savefig(OUT / "ellipse_task7.png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close()


def plot_rings():
    fig, ax = plt.subplots(figsize=(6.8, 6.2), dpi=160)
    desmos_axes(ax, (-2.2, 8.5), (-5.2, 5.8))

    z0x, z0y = 3.0, 1.0
    th = np.linspace(0, 2 * np.pi, 500)
    r1, r2 = 1.0, np.sqrt(17)

    ax.fill(
        np.concatenate([z0x + r2 * np.cos(th), z0x + r1 * np.cos(th[::-1])]),
        np.concatenate([z0y + r2 * np.sin(th), z0y + r1 * np.sin(th[::-1])]),
        color=DESMOS_BLUE,
        alpha=0.14,
        zorder=1,
    )

    ax.plot(z0x + r1 * np.cos(th), z0y + r1 * np.sin(th), color=DESMOS_BLUE, lw=2.5, zorder=4)
    ax.plot(z0x + r2 * np.cos(th), z0y + r2 * np.sin(th), color=DESMOS_GREEN, lw=2.5, zorder=4)

    ax.plot([-1], [0], "o", color=DESMOS_RED, ms=9, zorder=6)
    ax.plot([3], [0], "o", color=DESMOS_RED, ms=9, zorder=6)
    ax.plot([z0x], [z0y], "o", color=DESMOS_ORANGE, ms=9, zorder=6)

    ax.text(-1.55, -0.55, "-1", fontsize=12, color=DESMOS_RED)
    ax.text(3.15, -0.55, "3", fontsize=12, color=DESMOS_RED)
    ax.text(3.25, 1.25, r"$z_0$", fontsize=13, color=DESMOS_ORANGE)
    ax.text(3.55, 1.9, r"$|w|=1$", fontsize=11, color=DESMOS_BLUE)
    ax.text(6.2, 3.25, r"$|w|=\sqrt{17}$", fontsize=11, color=DESMOS_GREEN)

    plt.tight_layout()
    fig.savefig(OUT / "rings_task12.png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close()


if __name__ == "__main__":
    plot_region()
    plot_ellipse()
    plot_rings()
    print("ok")
