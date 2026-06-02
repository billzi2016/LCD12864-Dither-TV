#!/usr/bin/env python3
"""
把 SD_Version 的 npz 导出为单个 frames.bin。

输出文件格式非常简单：
- 所有帧按顺序直接拼接
- 每帧固定 1024 字节
- 不额外生成 meta.txt

Mega 端通过文件总长度 / 1024 推导总帧数。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np


FRAME_BYTES = 1024


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="把 npz 导出为 SD 版 frames.bin。")
    parser.add_argument("--input", required=True, help="输入 npz 路径。")
    parser.add_argument("--output", required=True, help="输出 frames.bin 路径。")
    return parser.parse_args()


def load_frames(npz_path: Path) -> np.ndarray:
    with np.load(npz_path) as data:
        if "frames" not in data:
            raise ValueError("npz 中缺少 frames 数组。")
        frames = data["frames"]

    if frames.ndim != 2:
        raise ValueError(f"frames 维度错误，期望二维数组，实际 {frames.shape}")
    if frames.shape[1] != FRAME_BYTES:
        raise ValueError(f"单帧长度错误，期望 {FRAME_BYTES} 字节，实际 {frames.shape[1]}")
    if frames.dtype != np.uint8:
        frames = frames.astype(np.uint8, copy=False)

    return frames


def main() -> int:
    args = parse_args()
    frames = load_frames(Path(args.input))

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 连续写出所有帧，不带任何额外头信息。
    with output_path.open("wb") as fh:
        fh.write(frames.tobytes(order="C"))

    print(f"导出完成：{output_path}")
    print(f"总帧数：{frames.shape[0]}")
    print(f"总字节数：{frames.shape[0] * FRAME_BYTES}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{exc}", file=sys.stderr)
        raise SystemExit(1)
