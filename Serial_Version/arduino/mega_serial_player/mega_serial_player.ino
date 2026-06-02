#include <Arduino.h>
#include <U8g2lib.h>
#include <string.h>

// 串口版核心约定：
// 1. 上位机每次固定发送 1024 字节
// 2. 这 1024 字节已经是 u8g2 可直接刷新的缓冲布局
// 3. 下位机收满一帧后直接 sendBuffer()
// 4. 刷新完成后回传 0x01

static constexpr uint32_t SERIAL_BAUD = 1000000;
static constexpr size_t FRAME_BYTES = 1024;
static constexpr uint8_t ACK_OK = 0x01;
static constexpr uint8_t ACK_FAIL = 0x00;
static constexpr unsigned long PARTIAL_FRAME_TIMEOUT_MS = 200;

// 固定的 1024 字节 RAM 缓冲区。
// 这块缓冲区会直接交给 u8g2 当内部帧缓冲使用，避免二次拷贝。
static uint8_t framebuf[FRAME_BYTES];

// ST7920 128x64，8080 并口模式。
// 根据 u8g2 官方定义：
// - RW 直接接地
// - CS 不使用，因此传 U8X8_PIN_NONE
// - RS 对应 dc
// - E 对应 enable
U8G2_ST7920_128X64_F_8080 u8g2(
  U8G2_R0,
  30, 31, 32, 33, 34, 35, 36, 37,
  24,
  U8X8_PIN_NONE,
  22,
  25
);

static size_t receivedBytes = 0;
static unsigned long lastByteMillis = 0;

static void clearFrameBuffer() {
  memset(framebuf, 0, sizeof(framebuf));
}

static void showCurrentFrame() {
  // framebuf 已经是 u8g2 的原生缓冲布局，因此这里不需要 drawXBM。
  // 直接把当前缓冲送到 LCD 即可。
  u8g2.sendBuffer();
}

static void resetPartialFrameIfTimeout() {
  if (receivedBytes == 0) {
    return;
  }

  if (millis() - lastByteMillis > PARTIAL_FRAME_TIMEOUT_MS) {
    // 如果一帧在中途卡住太久，直接丢弃这帧。
    // 这样上位机至少能收到失败信号，而不会永远一起卡死。
    receivedBytes = 0;
    Serial.write(ACK_FAIL);
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);

  clearFrameBuffer();

  u8g2.begin();
  u8g2.setBufferPtr(framebuf);

  // 上电后先清屏一次，保证 LCD 起始状态明确。
  showCurrentFrame();
}

void loop() {
  resetPartialFrameIfTimeout();

  while (Serial.available() > 0 && receivedBytes < FRAME_BYTES) {
    int value = Serial.read();
    if (value < 0) {
      break;
    }

    framebuf[receivedBytes++] = static_cast<uint8_t>(value);
    lastByteMillis = millis();
  }

  if (receivedBytes == FRAME_BYTES) {
    showCurrentFrame();
    Serial.write(ACK_OK);
    receivedBytes = 0;
  }
}
