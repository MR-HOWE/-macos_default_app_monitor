# macOS LaunchServices Monitor (macos_default_app_monitor)

## 项目目标
该项目的目标是监控 macOS 系统中的**默认应用程序关联更改**。
当我们通过“访达 (Finder)”修改某个文件后缀的默认打开方式（例如把 `.txt` 文件的默认打开应用从文本编辑改为 Safari）时，该程序能第一时间在后台捕获到该修改，并通过屏幕右上角的系统通知告知用户具体的变动情况。

## 基本技术方案

本项目使用轻量级的 Python 脚本实现后台静默监控。核心技术点包括：

1. **配置读取与比对 (`plistlib`)**
   - 监控的核心目标是用户的 LaunchServices 偏好设置文件，路径为：`~/Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist`。
   - 使用原生的 `plistlib` 库读取和解析该二进制 Plist 文件，并提取其中的 `LSHandlers` 列表（记录着文件类型/URL 协议到应用程序的关联映射）。
   - 在内存中保持一份最新快照，每次文件变动时，找出 `ADDED` (新增), `REMOVED` (移除) 和 `CHANGED` (覆盖替换) 的项，并转换为直观的格式（如 `plain-text: textedit ➔ safari`）。

2. **原子文件监控 (`watchdog`)**
   - macOS 在更新偏好设置文件时通常采用“原子写入”策略（写入临时文件后覆写原文件）。
   - 由于这种机制会导致常规的 `FileModifiedEvent` 丢失，本项目采用了 `watchdog` 库的 **`PollingObserver`** 结合自定义的 `on_any_event`，忽略底层事件类型的差异（创建、移动等），只要目标文件的 inode 或修改时间发生变化，即触发比对逻辑。
   - 脚本中包含了大小写不敏感的比对机制（解决底层文件名为全小写 `com.apple.launchservices.secure.plist` 的问题）以及事件防抖机制（Debounce）。

3. **系统通知联动 (`terminal-notifier`)**
   - 抛弃简单的命令行打印，使用 Homebrew 安装的第三方工具 `terminal-notifier` 发送原生的 macOS 右上角横幅通知，并附带提示音。
   - 智能精简通知内容，保证变更能在有限的字数内呈现。
   - 点击该通知即可自动打开详细的日志文件 `changes.log`。

4. **后台常驻服务 (macOS LaunchAgent)**
   - 提供了 LaunchAgent 的 plist 配置文件，通过 `launchctl load` 即可将 Python 监控脚本注册为用户的后台常驻服务。
   - 设置为 `RunAtLoad=true` 和 `KeepAlive=true`，实现开机自启和异常自动重启。

## 启动方式

### 1. 普通启动（手动测试）
直接在终端中运行 Python 脚本。该模式会在前台保持运行，适合平时开发、调试和测试。测试完毕后，在终端按 `Ctrl + C` 即可停止监控。

```bash
/Users/howe/Documents/00-my_doc/agy_project/macos_default_app_monitor/.venv/bin/python /Users/howe/Documents/00-my_doc/agy_project/macos_default_app_monitor/macos_default_app_monitor.py
```

### 2. 开启自动启动（后台常驻）
通过 macOS 的 LaunchAgent 机制，让程序在每次开机登录时自动在后台静默运行。

**安装并启用自动启动：**
首先，将项目目录下的 `com.user.macos_default_app_monitor.plist` 复制到系统的 LaunchAgents 文件夹中，然后加载该服务：
```bash
cp /Users/howe/Documents/00-my_doc/agy_project/macos_default_app_monitor/com.user.macos_default_app_monitor.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.user.macos_default_app_monitor.plist
```

**停止并禁用自动启动：**
如果需要停止后台运行或禁用自动启动，执行以下命令即可：
```bash
launchctl unload ~/Library/LaunchAgents/com.user.macos_default_app_monitor.plist
rm ~/Library/LaunchAgents/com.user.macos_default_app_monitor.plist
```

## 目录结构

- `macos_default_app_monitor.py`: 核心监控逻辑与通知发送脚本。
- `changes.log`: 所有默认应用关联变更的历史记录文件。
- `service.log` / `service.error.log`: 后台服务运行时的标准输出和错误日志。
- `com.user.macos_default_app_monitor.plist`: 用于开启自启的 LaunchAgent 配置模板文件。
- `.venv/`: 由 `uv` 创建的 Python 虚拟环境，包含了运行所需的 `watchdog` 依赖。

## 环境依赖
- **Python 3.x**
- 包管理器 **uv**
- 系统通知工具: `brew install terminal-notifier`
