#!/usr/bin/env python3
"""
将输入视频预处理成适合 SD_Version 使用的 npz 文件。

虽然这个脚本和 Serial_Version 的预处理逻辑相近，
但本项目明确要求两个版本彼此独立，因此这里单独保留一份。

输出结果：
- npz 中的 frames 形状固定为 (N, 1024)
- 每一帧都是 uint8
- 每一帧都已经是 u8g2 native buffer layout
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np


WIDTH = 128
HEIGHT = 64
FPS = 24
THRESHOLD = 128
GRAY_FRAME_BYTES = WIDTH * HEIGHT
U8G2_FRAME_BYTES = WIDTH * HEIGHT // 8


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="预处理视频并导出 SD 版 u8g2 帧缓冲 npz。")
    parser.add_argument("--input", required=True, help="输入视频路径。")
    parser.add_argument("--output", required=True, help="输出 npz 路径。")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg 可执行文件路径。")
    parser.add_argument("--fps", type=int, default=FPS, help="目标帧率，默认 24。")
    parser.add_argument(
        "--threshold",
        type=int,
        default=THRESHOLD,
        help="二值化阈值，默认 128。",
    )
    return parser.parse_args()


def build_ffmpeg_command(ffmpeg_bin: str, input_path: str, fps: int) -> list[str]:
    # 补白和抖动逻辑统一在 ffmpeg 阶段完成。
    vf = (
        f"fps={fps},"
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:white,"
        "split[a][b];"
        "[a]palettegen=max_colors=2:reserve_transparent=0:stats_mode=single[p];"
        "[b][p]paletteuse=dither=atkinson,new=1,format=gray"
    )
    return [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        input_path,
        "-filter_complex",
        vf,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "gray",
        "-",
    ]


def read_exact(stream, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


def gray_frame_to_u8g2_buffer(gray_frame: np.ndarray, threshold: int) -> np.ndarray:
    # ffmpeg 已经做过 2 色抖动，这里再做一次阈值落点，把最终像素稳定成黑/白。
    # bit=1 代表屏上绘制黑点；白边区域会自然保持为 0。
    is_black = gray_frame < threshold
    buffer = np.zeros(U8G2_FRAME_BYTES, dtype=np.uint8)

    for page in range(HEIGHT // 8):
        page_slice = is_black[page * 8 : (page + 1) * 8, :]
        page_offset = page * WIDTH
        for bit in range(8):
            buffer[page_offset : page_offset + WIDTH] |= (
                page_slice[bit].astype(np.uint8) << bit
            )

    return buffer


def preprocess_video(
    ffmpeg_bin: str,
    input_path: str,
    fps: int,
    threshold: int,
) -> np.ndarray:
    command = build_ffmpeg_command(ffmpeg_bin, input_path, fps)

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"找不到 ffmpeg：{ffmpeg_bin}") from exc

    assert process.stdout is not None
    frames: list[np.ndarray] = []

    while True:
        raw = read_exact(process.stdout, GRAY_FRAME_BYTES)
        if not raw:
            break
        if len(raw) != GRAY_FRAME_BYTES:
            process.kill()
            raise RuntimeError("ffmpeg 输出了不完整帧，预处理终止。")

        gray_frame = np.frombuffer(raw, dtype=np.uint8).reshape((HEIGHT, WIDTH))
        frames.append(gray_frame_to_u8g2_buffer(gray_frame, threshold))

    stderr = process.stderr.read().decode("utf-8", errors="replace") if process.stderr else ""
    return_code = process.wait()
    if return_code != 0:
        raise RuntimeError(f"ffmpeg 执行失败，退出码 {return_code}：\n{stderr}")

    if not frames:
        raise RuntimeError("没有从视频中解析出任何帧。")

    return np.stack(frames, axis=0)


def main() -> int:
    args = parse_args()
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    frames = preprocess_video(
        ffmpeg_bin=args.ffmpeg,
        input_path=args.input,
        fps=args.fps,
        threshold=args.threshold,
    )

    np.savez_compressed(
        output_path,
        frames=frames,
        fps=np.array(args.fps, dtype=np.int32),
        threshold=np.array(args.threshold, dtype=np.int32),
        width=np.array(WIDTH, dtype=np.int32),
        height=np.array(HEIGHT, dtype=np.int32),
        frame_count=np.array(frames.shape[0], dtype=np.int32),
    )

    print(f"预处理完成：{output_path}")
    print(f"总帧数：{frames.shape[0]}")
    print(f"单帧字节数：{frames.shape[1]}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{exc}", file=sys.stderr)
        raise SystemExit(1)
