# Windows 桌面窗口与托盘

## 启动

```powershell
.\scripts\setup.ps1
.\scripts\run-desktop.ps1
```

桌面窗口使用 PySide6，CLI 入口 `scripts/run.ps1` 保持可用。两种界面共享 `JarvisRuntime`、IntentRouter、SkillRegistry 和 SafetyGuard。

## 交互

- 在输入框中输入命令，按 Enter 或点击“发送”。
- 点击“开始语音”后才打开麦克风；再次点击“停止并识别”后结束录音。
- 关闭主窗口默认隐藏到系统托盘，不退出后台进程。
- 单击托盘图标或按 `Ctrl + Alt + J` 显示/隐藏窗口。
- 使用托盘菜单中的“退出”显式关闭 Jarvis。
- “设置摘要”显示 LLM、语音、DataSkill、目录等非敏感状态，不显示 API Key。

## 配置

```yaml
desktop:
  minimize_to_tray: true
  start_minimized: false
  global_hotkey_enabled: true
  global_hotkey: Ctrl+Alt+J
```

当前快捷键固定为 `Ctrl + Alt + J`。如果快捷键已被其他程序占用，窗口底部会显示注册失败，但输入框、托盘和 CLI 仍可使用。

## 实现与安全

- 全局快捷键使用 Windows `RegisterHotKey` 和独立消息线程。
- 不使用低级键盘钩子，不记录键盘输入，也不需要管理员权限。
- GUI 后台任务只负责避免界面阻塞；实际命令仍由 DesktopSession 交给 Router 与 Registry。
- HIGH 风险操作由 SafetyGuard 返回确认要求，GUI 使用明确确认对话框后再以 `confirmed=True` 重新进入 Registry。
- 用户文本使用 HTML 转义后显示，不能注入富文本标记。
- 录音仍是一次性 push-to-talk，不持续监听、不保存音频。
- 关闭到托盘不会自动启动录音、LLM 或任何 Skill。
- Qt 显式注册 Windows Microsoft YaHei 系统字体，确保中英文界面和离屏测试可读。

## 无托盘回退

如果系统托盘不可用，或 `minimize_to_tray` 为 `false`，关闭主窗口会直接退出。全局快捷键失败不会影响正常退出。
