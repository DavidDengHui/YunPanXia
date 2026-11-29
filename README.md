# 云盘侠 YunPanXia

云盘侠是一款面向 Windows 的网盘分享下载工具。粘贴分享链接即可识别来源、列出文件并选择下载；需要登录时会自动打开浏览器完成授权。下载前按需创建临时转存文件夹，完成后自动清理，不触碰网盘回收站。

当前版本：**v1.0.0**

- GitHub：<https://github.com/DavidDengHui/YunPanXia>
- Gitee：<https://gitee.com/DavidDengHui/YunPanXia>
- GitHub Release：<https://github.com/DavidDengHui/YunPanXia/releases/tag/v1.0.0>
- Gitee Release：<https://gitee.com/DavidDengHui/YunPanXia/releases/tag/v1.0.0>

## 下载

| 版本 | 文件 | 体积 | 适用场景 |
|---|---|---:|---|
| 轻量版 | `YunPanXia-Lite.exe` | 11.14 MiB | 已安装 Edge、Chrome 或其他 Chromium 内核浏览器 |
| 完整版 | `YunPanXia.exe` | 123.42 MiB | 希望内置登录浏览器，不依赖系统浏览器 |
| 安装版 | `YunPanXia_Setup_1.0.0.exe` | 85.01 MiB | 内置 QtWebEngine，提供安装、桌面快捷方式和卸载入口 |

GitHub 反代下载：

- 轻量版：<https://cdn.gh-proxy.org/https://github.com/DavidDengHui/YunPanXia/releases/download/v1.0.0/YunPanXia-Lite.exe>
- 完整版：<https://cdn.gh-proxy.org/https://github.com/DavidDengHui/YunPanXia/releases/download/v1.0.0/YunPanXia.exe>
- 安装版：<https://cdn.gh-proxy.org/https://github.com/DavidDengHui/YunPanXia/releases/download/v1.0.0/YunPanXia_Setup_1.0.0.exe>

SHA-256：

```text
YunPanXia-Lite.exe
5eec27ffe2b753c8fc49d867bc4aa0437db63ac7fcf3dbf08cdf7b54aafdfd36

YunPanXia.exe
4b5c5b9c40313502faf7ed35fc2cac47bd29ce17eaf500015a110e503a7d64e8

YunPanXia_Setup_1.0.0.exe
b6e819c52666e43e7a9d028e2e9e5aff694c6bf56cbe7665474545fe89bf429e
```

Gitee Release 受单个附件 100 MB 限制，`YunPanXia.exe` 分为 `YunPanXia.exe.001` 和 `YunPanXia.exe.002`，并附带 `merge-yunpanxia.cmd` 合并脚本；合并后的 SHA-256 与上面的完整版一致。`YunPanXia_Setup_1.0.0.exe` 未超过限制，可直接下载。

最终用户不需要安装 Python 或运行依赖，直接运行 EXE 即可。

## 支持的来源

| 来源 | 列目录 | 下载 | 说明 |
|---|---|---|---|
| 阿里云盘 | 是 | 是 | 转存临时文件夹后获取直链，完成后自动清理 |
| 夸克网盘 | 是 | 是 | 支持提取码；下载需要登录 |
| 蓝奏云 | 是 | 是 | 支持匿名分享、文件与文件夹 |
| 123 云盘 | 是 | 是 | 部分文件下载需要登录 |
| 天翼云盘 | 是 | 是 | 登录后转存并获取直链 |
| 115 网盘 | 是 | 是 | 需要登录，支持扫码 |
| 百度网盘 | 是 | 是 | 支持提取码、文件夹递归与多任务下载 |
| UC 网盘 | 是 | 是 | 下载需要登录 |
| 迅雷云盘 | 是 | 是 | 列目录可匿名，下载需要登录 |
| 移动云盘 | 是 | 是 | 支持加密分享接口，下载通常需要登录 |
| 联通云盘 | 部分 | 部分 | 接口受限时会明确提示 |
| OneDrive | 是 | 是 | 支持公开分享链接 |
| GitHub | 是 | 是 | 仓库归档与最新 Release 附件，默认使用 `cdn.gh-proxy.org` |
| Gitee | 是 | 是 | 仓库归档与最新 Release 附件 |

> 各平台接口可能随官方改版变化。如果某个来源失效，请附上分享类型、脱敏后的错误日志和版本号提交 Issue。

## 使用方法

1. 运行 `YunPanXia_Setup_1.0.0.exe` 安装，或双击运行 `YunPanXia-Lite.exe`、`YunPanXia.exe`。
2. 粘贴网盘分享链接或 GitHub/Gitee 仓库地址，程序会自动识别来源并列出内容。
3. 链接自带提取码时会自动填入，也可以手动输入。
4. 勾选需要下载的文件或文件夹，选择保存位置后开始下载。
5. 需要登录时，在自动打开的浏览器窗口中完成扫码或账号登录，程序会继续解析与下载。

轻量版调用系统 Edge/Chrome 的远程调试通道读取登录状态；完整版与安装版使用内置 QtWebEngine。所有版本都会把登录态保存在本机 `%APPDATA%\YunPanXia`，不会上传到服务器。

## 用户数据

- 配置与登录凭据：`%APPDATA%\YunPanXia\config.json`
- 浏览器登录态：`%APPDATA%\YunPanXia\web-profile`
- 默认下载目录：系统“下载”文件夹，可在程序内修改

`config.json` 含有 Cookie、Token 等敏感信息，**不要外传，也不要提交到 Git**。仓库中的 `config.example.json` 仅包含空值示例。

## 从源码编译

### 环境要求

- Windows 10 / 11 x64
- Python 3.12 x64（推荐与本项目发布构建一致）
- PowerShell 5.1 或 Windows PowerShell 7
- 至少 4 GB 可用磁盘空间
- 首次安装依赖需要联网

### 1. 获取源码

```powershell
git clone https://github.com/DavidDengHui/YunPanXia.git
cd YunPanXia
```

也可以从 Gitee 克隆：

```powershell
git clone https://gitee.com/DavidDengHui/YunPanXia.git
cd YunPanXia
```

### 2. 创建虚拟环境并安装依赖

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果 PowerShell 禁止运行激活脚本，可只在当前会话临时放行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. 一键构建轻量版与完整版

在项目根目录执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

构建产物：

```text
dist-lite\YunPanXia-Lite.exe
dist-onefile\YunPanXia.exe
```

只构建其中一个版本：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -LiteOnly
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -FullOnly
```

如果 Python 不在 `PATH` 中，可以通过环境变量指定解释器：

```powershell
$env:PYTHON = "D:\Software\mitmproxy\Scripts\python.exe"
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

### 4. 构建内置浏览器的安装版

安装 [Inno Setup 6](https://jrsoftware.org/isinfo.php) 后，在项目根目录执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -Setup
```

该命令会使用完整版 PyInstaller 配置生成目录程序，保留 QtWebEngine 运行时，再编译安装包：

```text
dist-small\YunPanXia\YunPanXia.exe
installer\YunPanXia_Setup_1.0.0.exe
```

如果 Inno Setup 安装在非标准位置，可设置 `ISCC` 环境变量：

```powershell
$env:ISCC = "D:\Tools\Inno Setup 6\ISCC.exe"
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -Setup
```

### 5. 手动执行等价构建命令

生成图标：

```powershell
python make_icon.py
```

完整版，内置 QtWebEngine：

```powershell
python -m PyInstaller --noconfirm --clean `
  --distpath dist-onefile --workpath build-onefile `
  build-ypx/YunPanXia-onefile.spec
```

轻量版，不打包 QtWebEngine：

```powershell
python -m PyInstaller --noconfirm --clean `
  --distpath dist-lite --workpath build-lite `
  build-ypx/YunPanXia-lite.spec
```

安装版使用的目录版，包含完整 QtWebEngine 运行时：

```powershell
python -m PyInstaller --noconfirm --clean `
  --distpath dist-small --workpath build-small `
  build-ypx/YunPanXia.spec
```

目录版产物位于 `dist-small\YunPanXia\`。安装 Inno Setup 6 后，可执行：

```powershell
& "C:\Program Files\Inno Setup 6\ISCC.exe" installer.iss
```

### 6. 校验构建产物

```powershell
Get-FileHash .\dist-lite\YunPanXia-Lite.exe -Algorithm SHA256
Get-FileHash .\dist-onefile\YunPanXia.exe -Algorithm SHA256
Get-FileHash .\installer\YunPanXia_Setup_1.0.0.exe -Algorithm SHA256
```

发布构建应得到：

```text
YunPanXia-Lite.exe          11678639 bytes
YunPanXia.exe              129412043 bytes
YunPanXia_Setup_1.0.0.exe   89142349 bytes
```

## 运行离线测试

```powershell
python -m unittest test_download_fixes.py test_baidu.py -v
```

这些测试使用模拟响应，不需要真实网盘账号，也不会访问私人分享。

## 项目结构

```text
.
├── aliyun_dl.py          # Tkinter 主界面、下载调度、浏览器启动
├── browser_helper.py     # QtWebEngine 登录浏览器宿主
├── cdp_browser.py        # Chromium CDP 客户端与系统浏览器检测
├── aliyun_core.py        # 阿里云盘接口
├── quark_core.py         # 夸克网盘接口
├── baidu_core.py         # 百度网盘接口
├── cloud189_core.py      # 天翼云盘接口
├── u115_core.py          # 115 网盘接口
├── lanzou_core.py        # 蓝奏云接口
├── pan123_core.py        # 123 云盘接口
├── uc_core.py            # UC 网盘接口
├── xunlei_core.py        # 迅雷云盘接口
├── mcloud_core.py        # 移动云盘接口
├── wopan_core.py         # 联通云盘接口
├── onedrive_core.py      # OneDrive 分享接口
├── git_core.py           # GitHub / Gitee 仓库与 Release 下载
├── aes_lite.py           # 纯 Python AES 实现
├── build-ypx/            # PyInstaller 打包配置
├── assets/               # 图标与界面资源
├── test_*.py             # 离线测试
├── build.ps1             # 一键构建脚本
└── requirements.txt      # 固定版本的构建依赖
```

## 打包说明

- 完整版与安装版保留 QtWebEngine 运行所需的核心 DLL、插件、语言包和 TLS 后端。
- 轻量版排除 `PySide6`、`shiboken6` 和内置浏览器宿主，运行时调用系统 Chromium。
- 安装版使用目录程序加 Inno Setup 压缩，提供安装、桌面快捷方式和卸载入口。
- 两个单文件版本都启用 PyInstaller 字节码优化与 UPX 压缩。
- 两个单文件版本都显式使用 Python 自带的 OpenSSL DLL，避免打包后出现 TLS 版本冲突。
- PyInstaller 单文件程序首次启动时会解压到临时目录，因此完整版首次启动可能稍慢。

## 发布新版本

1. 更新代码并运行离线测试。
2. 执行 `build.ps1` 重新生成两个单文件 EXE。
3. 执行 `build.ps1 -Setup` 生成内置浏览器的安装包。
4. 核对文件大小与 SHA-256。
5. 提交代码并创建版本标签，例如 `v1.0.1`。
6. 推送标签到 GitHub 和 Gitee。
7. 在两个平台分别创建同名 Release，上传 `YunPanXia-Lite.exe`、`YunPanXia.exe` 与 `YunPanXia_Setup_<版本>.exe`。
8. 更新 README 中的版本号、文件大小和 SHA-256。

## 使用边界

本项目仅应用于下载你拥有或明确获授权访问的分享内容。请遵守各网盘服务条款；不要使用本工具绕过付费限制、访问权限或平台安全机制。部分网盘的登录与下载接口由公开行为分析实现，平台改版后可能需要同步维护。
