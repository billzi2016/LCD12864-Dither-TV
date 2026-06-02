# SD_Version

本目录是 SD 卡本地播放版本，链路如下：

```text
视频 -> ffmpeg 缩放补白并抖动 -> Python 落黑白点 -> npz -> 导出 frames.bin -> SD 卡 -> Mega 2560 -> LCD12864
```

## 目录说明

```text
SD_Version/
├── README.md
├── tools/
│   ├── preprocess_to_npz.py
│   ├── export_sd_frames.py
│   └── requirements.txt
└── arduino/
    └── mega_sd_player/
        └── mega_sd_player.ino
```

## 和 Serial_Version 的边界

这两个版本故意看起来很像，这是设计决定，不是整理遗漏。

边界规则：

- `SD_Version` 不 import `Serial_Version` 的任何 Python 文件
- `SD_Version` 不复用 `Serial_Version` 的 Arduino 工程
- `SD_Version` 不依赖电脑串口送帧
- 即使预处理逻辑相同，也在本目录单独保留一份脚本

为什么要这样做：

- 后面调试时不会互相牵连
- 改 SD 版时不会意外影响串口版
- 看目录就能知道每个版本的完整入口

## 依赖

- 电脑需要安装 `ffmpeg`
- Python 依赖见 [tools/requirements.txt](./tools/requirements.txt)
- Arduino 需要安装 `u8g2`
- Arduino 需要安装 `SD`

## 处理规则

- 输出帧固定为 `128x64`
- `ffmpeg` 负责按原视频比例缩放、补白，并生成 2 色抖动结果
- Python 使用阈值 `128` 做最终黑白落点
- Python 直接生成 `u8g2 native buffer layout`
- `npz` 中保存 `(N, 1024)` 的 `uint8` 帧数据
- 最终只导出一个 `frames.bin`

## 使用步骤

1. 先预处理视频：

```bash
python3 tools/preprocess_to_npz.py \
  --input /path/to/input.mp4 \
  --output /path/to/dither_tv_128x64.npz
```

2. 再导出 SD 文件：

```bash
python3 tools/export_sd_frames.py \
  --input /path/to/dither_tv_128x64.npz \
  --output /path/to/frames.bin
```

3. 将 `frames.bin` 拷入 SD 卡根目录

4. 将 Arduino 程序烧录到 `Mega 2560`

5. 上电后按下播放按钮，程序开始循环刷新

## 播放行为

- 不做精确定时控帧
- 读一帧就刷一帧
- 所有帧读完后回到开头继续循环
- 实际播放速度由 `SD` 读取、`u8g2` 刷新和 LCD 响应速度决定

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

### SD 模块接线表

```text
Mega 2560                SD Module
------------------------------------------
5V / 3.3V  -----------> VCC   (按模块要求)
GND         -----------> GND
D50         -----------> MISO
D51         -----------> MOSI
D52         -----------> SCK
D53         -----------> CS
```

### 按钮接线表

```text
Mega 2560                Button
------------------------------------------
D26         -----------> 一端
GND         -----------> 另一端
```

### 接线说明

- `PSB` 固定接 `5V`，强制工作在并口模式
- `RW` 固定接 `GND`，这里只写不读
- `RST` 接 `D25`
- `RS` 接 `D22`
- `E` 接 `D24`
- `DB0~DB7` 接 `D30~D37`
- `SD` 使用硬件 SPI，即 `D50~D53`
- 播放按钮使用 `D26`，并配置 `INPUT_PULLUP`
