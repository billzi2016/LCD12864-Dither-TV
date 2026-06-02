# Serial_Version

本目录是串口播放版本，链路如下：

```text
视频 -> ffmpeg 缩放补白并抖动 -> Python 落黑白点 -> npz -> 串口逐帧发送 -> Mega 2560 -> LCD12864
```

## 目录说明

```text
Serial_Version/
├── README.md
├── tools/
│   ├── preprocess_to_npz.py
│   ├── play_from_npz.py
│   └── requirements.txt
└── arduino/
    └── mega_serial_player/
        └── mega_serial_player.ino
```

## 和 SD_Version 的边界

这两个版本故意存在重复文件，这是有意为之，不是忘记抽公共层。

边界规则：

- `Serial_Version` 不 import `SD_Version` 的任何 Python 文件
- `Serial_Version` 不复用 `SD_Version` 的 Arduino 工程
- `Serial_Version` 只负责“电脑实时送帧”这条链路
- 即使预处理逻辑相同，也在本目录单独保留一份脚本

为什么要这样做：

- 串口版调试时不影响 SD 版
- 后续改协议时不需要担心本地播放逻辑
- 每个目录都能单独作为完整项目看待

## 依赖

- 电脑需要安装 `ffmpeg`
- Python 依赖见 [tools/requirements.txt](./tools/requirements.txt)
- Arduino 需要安装 `u8g2`

## 处理规则

- 输出帧固定为 `128x64`
- `ffmpeg` 负责按原视频比例缩放、补白，并生成 2 色抖动结果
- Python 使用阈值 `128` 做最终黑白落点
- Python 直接生成 `u8g2 native buffer layout`
- `npz` 中保存 `(N, 1024)` 的 `uint8` 帧数据

## 使用步骤

1. 先预处理视频：

```bash
python3 tools/preprocess_to_npz.py \
  --input /path/to/input.mp4 \
  --output /path/to/dither_tv_128x64.npz
```

2. 将 Arduino 程序烧录到 `Mega 2560`

3. 串口播放：

```bash
python3 tools/play_from_npz.py \
  --input /path/to/dither_tv_128x64.npz \
  --port /dev/tty.usbmodemXXXX
```

程序会先提示：

```text
按 Enter 立即开始播放...
```

按回车后才开始逐帧发送。

## 通信规则

- 波特率：`1000000`
- 每帧固定发送 `1024` 字节
- 下位机显示完成后回传 `0x01`
- 若等待超时或收到 `0x00`，上位机会报错退出

## 硬件接线

LCD12864 接线以根目录 [PRD.md](../PRD.md) 为准。

### LCD12864 接线表

```text
Mega 2560                LCD12864
------------------------------------------
5V        -------------> VCC / VDD
GND       -------------> GND / VSS

D22       -------------> RS
D24       -------------> E

D30       -------------> DB0
D31       -------------> DB1
D32       -------------> DB2
D33       -------------> DB3
D34       -------------> DB4
D35       -------------> DB5
D36       -------------> DB6
D37       -------------> DB7

D25       -------------> RST
5V        -------------> PSB
GND       -------------> RW
```

### 接线说明

- `PSB` 固定接 `5V`，强制工作在并口模式
- `RW` 固定接 `GND`，这里只写不读
- `RST` 接 `D25`
- `RS` 接 `D22`
- `E` 接 `D24`
- `DB0~DB7` 接 `D30~D37`
