# LCD12864 Dither TV

本项目规划了两个完全独立的 `Dither TV` 播放版本，硬件核心都是：

- `Arduino Mega 2560`
- `LCD12864`
- `u8g2`

两个版本分别是：

- [Serial_Version](./Serial_Version)：电脑通过串口实时送帧
- [SD_Version](./SD_Version)：帧数据写入 SD 卡，按按钮后本地播放

## 统一规则

- LCD 全屏输出固定为 `128x64`
- 预处理阶段保持原视频比例缩放并居中
- 空白区域在预处理阶段补白
- `ffmpeg` 预处理阶段加入 2 色抖动
- Python 侧保留阈值 `128` 作为最终黑白落点
- 不做局部差分传输
- 不做边缘增强
- 两个版本的 `LCD12864` 接线保持一致
- 两个版本目录之间不共用文件

## 版本差异

### Serial_Version

- 依赖电脑 Python 脚本
- 预处理结果保存为 `npz compressed`
- 播放前由 `input()` 等待用户按回车
- 通过串口以二进制帧发送到 Mega

### SD_Version

- 依赖 SD 卡模块
- 依赖开始播放按钮
- 上电后等待按钮按下
- 从 SD 卡顺序读取帧并播放

## 版本边界

两个版本会存在重复脚本和重复 Arduino 代码，这个重复是刻意保留的。

规则如下：

- `Serial_Version` 不引用 `SD_Version` 的文件
- `SD_Version` 不引用 `Serial_Version` 的文件
- 两边即使逻辑相同，也分别维护各自版本
- 这样后续改串口协议或 SD 播放逻辑时，不会互相带出副作用

## 目录规划

```text
LCD12864-Bad-Apple/
├── README.md
├── PRD.md
├── Serial_Version/
└── SD_Version/
```

更详细的文件树、协议和接线要求见 [PRD.md](./PRD.md)。
