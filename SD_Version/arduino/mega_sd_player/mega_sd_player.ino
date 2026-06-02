#include <Arduino.h>
#include <SPI.h>
#include <SD.h>
#include <U8g2lib.h>
#include <string.h>

// SD 版核心约定：
// 1. SD 根目录只有一个 frames.bin
// 2. 文件中所有帧顺序拼接，每帧固定 1024 字节
// 3. 程序不做精确定时，读一帧刷一帧
// 4. 所有帧播放完后自动回到第一帧循环

static constexpr uint8_t BUTTON_PIN = 26;
static constexpr uint8_t SD_CS_PIN = 53;
static constexpr size_t FRAME_BYTES = 1024;
static constexpr unsigned long BUTTON_DEBOUNCE_MS = 30;
static constexpr char FRAME_FILE_NAME[] = "frames.bin";

static uint8_t framebuf[FRAME_BYTES];

U8G2_ST7920_128X64_F_8080 u8g2(
  U8G2_R0,
  30, 31, 32, 33, 34, 35, 36, 37,
  24,
  U8X8_PIN_NONE,
  22,
  25
);

static File frameFile;
static bool isPlaying = false;
static bool lastButtonReading = HIGH;
static bool stableButtonState = HIGH;
static unsigned long lastDebounceMillis = 0;
static uint32_t totalFrames = 0;

static void clearFrameBuffer() {
  memset(framebuf, 0, sizeof(framebuf));
}

static void showCurrentFrame() {
  u8g2.sendBuffer();
}

static bool openFrameFile() {
  if (frameFile) {
    frameFile.close();
  }

  frameFile = SD.open(FRAME_FILE_NAME, FILE_READ);
  if (!frameFile) {
    return false;
  }

  totalFrames = static_cast<uint32_t>(frameFile.size() / FRAME_BYTES);
  if (totalFrames == 0) {
    frameFile.close();
    return false;
  }

  frameFile.seek(0);
  return true;
}

static void rewindFrames() {
  if (frameFile) {
    frameFile.seek(0);
  }
}

static bool readNextFrame() {
  if (!frameFile) {
    return false;
  }

  int bytesRead = frameFile.read(framebuf, FRAME_BYTES);
  if (bytesRead == static_cast<int>(FRAME_BYTES)) {
    return true;
  }

  // 读到文件尾后立刻回绕，然后继续播放。
  rewindFrames();
  bytesRead = frameFile.read(framebuf, FRAME_BYTES);
  return bytesRead == static_cast<int>(FRAME_BYTES);
}

static bool detectButtonPress() {
  bool reading = digitalRead(BUTTON_PIN);

  if (reading != lastButtonReading) {
    lastDebounceMillis = millis();
    lastButtonReading = reading;
  }

  if (millis() - lastDebounceMillis > BUTTON_DEBOUNCE_MS) {
    if (reading != stableButtonState) {
      stableButtonState = reading;
      if (stableButtonState == LOW) {
        return true;
      }
    }
  }

  return false;
}

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);

  clearFrameBuffer();

  u8g2.begin();
  u8g2.setBufferPtr(framebuf);
  showCurrentFrame();

  if (!SD.begin(SD_CS_PIN)) {
    Serial.println(F("SD 初始化失败。"));
    return;
  }

  if (!openFrameFile()) {
    Serial.println(F("无法打开 frames.bin，或文件为空。"));
    return;
  }

  Serial.print(F("frames.bin 已打开，总帧数："));
  Serial.println(totalFrames);
}

void loop() {
  if (!frameFile) {
    return;
  }

  if (!isPlaying) {
    if (detectButtonPress()) {
      rewindFrames();
      isPlaying = true;
      Serial.println(F("检测到按钮按下，开始播放。"));
    }
    return;
  }

  if (readNextFrame()) {
    // 这 1024 字节已经是 u8g2 的原生缓冲，不需要再次转换。
    showCurrentFrame();
  } else {
    // 如果回绕后仍然无法读取，说明 SD 文件有问题，停止播放。
    isPlaying = false;
    Serial.println(F("读取 frames.bin 失败，已停止播放。"));
  }
}
