# 按键语音与 TTS

## 设计范围

阶段四使用一次性按键录音，不持续监听麦克风，也没有唤醒词：

```text
输入 /voice 并回车
  → 开始录音
  → 再按一次 Enter
  → 停止录音
  → Faster Whisper 转写
  → 简繁规范化与置信度校验
  → IntentRouter
  → 文字结果
  → 可选 Windows SAPI 播报
```

全局 `Ctrl + Alt + J` 快捷键将在系统托盘/桌面体验阶段实现。当前 CLI 方案不注册全局键盘钩子，不需要管理员权限。

## 启用语音输入

复制环境变量示例：

```powershell
Copy-Item .env.example .env
```

修改 `.env`：

```dotenv
JARVIS_SPEECH_ENABLED=true
JARVIS_WHISPER_MODEL=small
JARVIS_WHISPER_DEVICE=cpu
```

启动 Jarvis 后：

```text
Jarvis > /voice
Jarvis：录音已开始，请说话。
按 Enter 停止录音 >
Jarvis 识别：现在几点
Jarvis：现在是 10:30:00。
```

也可以输入 `voice` 或 `语音`。

## Whisper 模型

默认使用 `small`，首次语音识别时才下载，缓存目录为：

```text
data/models/whisper/
```

该目录已被 Git 忽略。需要快速验证时可使用：

```dotenv
JARVIS_WHISPER_MODEL=tiny
```

默认使用 `CPU + int8`，这是 Windows 上无需额外 CUDA Runtime 的稳定配置。模型会在录音期间由后台线程预加载，以覆盖一部分首次冷启动时间；按 Enter 后会显示“正在转写”提示。

如果明确安装了与 CTranslate2 兼容的 CUDA 12 cuBLAS/cuDNN，可将设备改成 `cuda`。仅检测到 NVIDIA 显卡并不代表 CUDA 动态库完整，不建议盲目使用 `auto`。

可在 `config/settings.yaml` 中配置：

- `device`: `auto`、`cpu` 或 `cuda`
- `compute_type`
- `language`
- `microphone_device`
- 最短/最长录音时间
- 语言概率和平均 log probability 阈值

查看输入设备：

```powershell
.\.venv\Scripts\python.exe -c "import sounddevice as sd; print(sd.query_devices())"
```

`microphone_device` 可以填写设备编号或设备名称。

## 中文规范化

Whisper 有时会返回繁体中文。例如“现在几点”可能转写为“現在幾點”。转写结果会通过本地 OpenCC 转为简体，再进入现有规则路由，避免为语音单独复制一套规则。

## 启用 TTS

```dotenv
JARVIS_TTS_ENABLED=true
```

当前 Provider 为 Windows SAPI，使用系统已安装语音。可在配置中调整：

```yaml
tts:
  enabled: true
  provider: windows_sapi
  rate: 0
  volume: 100
```

TTS 失败不会丢失文字回答，也不会终止 CLI。

## 安全与隐私

- 音频只保存在内存中，不写入 WAV 或数据库。
- 最长只保留配置时长内的样本。
- 空白、过短、低置信度或语言不确定的录音不会执行指令。
- 转写后仍经过 Pydantic 输入校验、IntentRouter、SkillRegistry 和 SafetyGuard。
- 高风险操作仍要求用户输入完整短语“确认执行”。
- 麦克风、模型或 TTS 不可用时自动保留文字模式。
