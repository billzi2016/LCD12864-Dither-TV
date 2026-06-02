#!/usr/bin/env python3
"""
将输入视频预处理成适合 Serial_Version 使用的 npz 文件。

设计原则：
1. ffmpeg 负责按原视频比例缩放，并把空白区域补成白边。
2. ffmpeg 在预处理阶段直接做 2 色抖动。
3. Python 负责做最后一步黑白落点，并生成 u8g2 可用的 1024 字节帧缓冲布局。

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
    parser = argparse.ArgumentParser(description="预处理视频并导出 u8g2 帧缓冲 npz。")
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
    """
    构造 ffmpeg 命令。

    这里把“按比例缩放 + 白边补齐 + 抖动”明确放到 ffmpeg 阶段处理：
    - scale 使用 force_original_aspect_ratio=decrease，保证不拉伸
    - pad 把不足的区域补成白色
    - palettegen/paletteuse 把图像量化成 2 色，并启用 Atkinson 抖动
    - format=gray 把结果重新转成单通道灰度，方便 Python 侧做最终落点
    """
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
    """从 ffmpeg stdout 中读取一个完整灰度帧。"""
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


def gray_frame_to_u8g2_buffer(gray_frame: np.ndarray, threshold: int) -> np.ndarray:
    """
    把 128x64 灰度帧转成 u8g2 native buffer layout。

    重要说明：
    - 这里虽然 ffmpeg 已经做过 2 色抖动，但仍保留一次阈值落点
    - 这样可以把最终像素稳定收敛成明确的黑/白
    - 对于 LCD12864 / u8g2，这里用 bit=1 表示“点亮像素”，即黑点
    - 白边区域会自然变成 0，因此不需要后续再单独处理白边

    u8g2 的全缓冲布局可以理解为：
    - 每 8 行像素为一页（page）
    - 同一页中，按 x 从左到右存 128 个字节
    - 每个字节的 bit0~bit7 对应当前 x 列的 8 个纵向像素
    """
    if gray_frame.shape != (HEIGHT, WIDTH):
        raise ValueError(f"灰度帧尺寸错误，期望 {(HEIGHT, WIDTH)}，实际 {gray_frame.shape}")

    is_black = gray_frame < threshold
    buffer = np.zeros(U8G2_FRAME_BYTES, dtype=np.uint8)

    for page in range(HEIGHT // 8):
        page_slice = is_black[page * 8 : (page + 1) * 8, :]
        page_offset = page * WIDTH

        # 把当前 page 的 8 行压到 128 个字节里。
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
    """调用 ffmpeg 逐帧读取灰度视频，并转换成 u8g2 帧缓冲数组。"""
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
        frame_buffer = gray_frame_to_u8g2_buffer(gray_frame, threshold)
        frames.append(frame_buffer)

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

    # 这里把 metadata 也一起写进 npz，后面播放脚本可以做基本校验。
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
