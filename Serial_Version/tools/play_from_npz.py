#!/usr/bin/env python3
"""
从 npz 中读取 u8g2 帧缓冲，并通过串口逐帧发送到 Mega 2560。

协议非常简单：
- 上位机固定发送 1024 字节
- 下位机显示完成后回传 0x01
- 如果回传不是 0x01，或超时没有收到回包，则直接报错退出
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import serial


FRAME_BYTES = 1024
ACK_OK = b"\x01"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从 npz 播放 Dither TV 到 Mega 2560。")
    parser.add_argument("--input", required=True, help="输入 npz 路径。")
    parser.add_argument("--port", required=True, help="串口设备名。")
    parser.add_argument("--baud", type=int, default=1_000_000, help="串口波特率。")
    parser.add_argument(
        "--timeout",
        type=float,
        default=2.0,
        help="等待 ACK 的超时时间，单位秒。",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="播放完成后循环播放。",
    )
    return parser.parse_args()


def load_frames(npz_path: Path) -> np.ndarray:
    """从 npz 中读取 frames，并做最基本的尺寸校验。"""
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


def send_frame(ser: serial.Serial, frame: np.ndarray, timeout: float) -> None:
    """
    发送一帧并等待 ACK。

    这里不做复杂协议，不做帧头，不做 CRC。
    发送端和接收端都严格依赖“固定 1024 字节 + 0x01 回包”的约定。
    """
    payload = frame.tobytes()
    if len(payload) != FRAME_BYTES:
        raise ValueError(f"发送帧长度错误，期望 {FRAME_BYTES}，实际 {len(payload)}")

    ser.write(payload)
    ser.flush()

    start = time.monotonic()
    while True:
        ack = ser.read(1)
        if ack:
            if ack == ACK_OK:
                return
            raise RuntimeError(f"收到异常 ACK：{ack.hex()}")
        if time.monotonic() - start > timeout:
            raise TimeoutError("等待下位机 ACK 超时。")


def main() -> int:
    args = parse_args()
    frames = load_frames(Path(args.input))

    # 打开串口后，Mega 2560 通常会复位一次，因此这里给它留一点启动时间。
    with serial.Serial(args.port, args.baud, timeout=0.1, write_timeout=args.timeout) as ser:
        time.sleep(2.0)
        ser.reset_input_buffer()
        ser.reset_output_buffer()

        input("按 Enter 立即开始播放...")

        total = frames.shape[0]
        loop_count = 0

        while True:
            for index, frame in enumerate(frames, start=1):
                send_frame(ser, frame, args.timeout)

                # 只做很轻的进度输出，避免刷屏太厉害。
                if index == 1 or index % 100 == 0 or index == total:
                    print(
                        f"正在播放：第 {index}/{total} 帧"
                        + (f"，循环第 {loop_count + 1} 轮" if args.loop else ""),
                        end="\r",
                        flush=True,
                    )

            print()
            if not args.loop:
                break
            loop_count += 1

    print("播放结束。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{exc}", file=sys.stderr)
        raise SystemExit(1)
