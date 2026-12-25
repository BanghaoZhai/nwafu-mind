# 科研助手（NWAFU Mind）

西北农林科技大学课题组私有化 **AI 科研知识库与多模态问答平台**（`https://mind.nwafu.edu.cn`）全栈部署源码、安全加固配置与完整运维文档库。

> **隐私与安全声明**：本仓库已完成严格脱敏，**不包含**任何真实密码、TOTP 密钥、API Key、数据库或私有运维凭据。所有密钥均通过本地 `.env` 注入（参见 [`.env.example`](.env.example)）。

---

## 核心特性

- **统一本地多模态入口（`Qwen2.5 14B（本地）`）**：对外仅暴露 1 个本地主力模型，后台由 Open WebUI 过滤器 `vision_bridge_14b` + `doc-router v2.0.0` 自动协同 `qwen2.5vl:7b` 与 `bge-m3`，支持直接发图/粘贴截图、图片版 PPT、扫描版 PDF、Word/Excel、音视频（本地 Faster-Whisper）全格式解析入库。
- **24 GB 显存三模型永久常驻**：启用 Ollama `Flash Attention` + `q8_0 KV Cache`，让 `qwen2.5:14b`（32K）、`qwen2.5vl:7b`（4K）与 `bge-m3`（8K）同时常驻 RTX 4090 显存（约 `20.1 / 24.5 GB`），配套开机静默预热与 30 分钟幂等自愈定时器，告别机械盘冷启动。
- **高校等保/漏扫合规前置网关**：Nginx + 自研 `auth-gateway` v2.1（5 条强密码校验、离线图形验证码、可开关 RFC 6238 数盾 OTP 2FA `REQUIRE_TOTP`、防重放、防爆破锁定、签名 CSRF、审计日志、四层 Docker 网络隔离、全镜像 `@sha256` 摘要锁定），已通过校方代码审计 V2.0 全项复测。
- **免费零 API Key 本地联网搜索**：自建 `SearXNG`（360 搜索 XPath + Crossref / arXiv / PubMed / GitHub），配合 `legacy` 确定性工具调用与摘要直喂模式，10 秒内返回实时中文搜索引用；同时支持挂载 DeepSeek 等外部商业模型双轨使用。
- **群晖 NAS 只读双通道接入（`/_nas/`）**：自研 `nas-bridge` 微服务，自动探测千兆内网直连 / QuickConnect HTTPS 降级，代码层硬限制只读，支持网页选单文件或整文件夹一键导入 Open WebUI 知识库、1:1 保留多级子目录、自动去重与 `5 GB` 低内存流式传输。
- **大容量独立存储与底层硬件稳态**：Docker `cgroupfs` 驱动防过夜掉 GPU、RTX 4090 `150W` 功耗墙稳态守护、20 TB 独立数据盘持久化挂载至 `/data/lab-ai`。

---

## 系统架构（8 容器 + 4 层隔离网络）

```mermaid
flowchart LR
    User["师生浏览器 (HTTPS)"] --> Campus["校方统一反代网关"]
    Campus --> Nginx["nginx (唯一宿主机端口 :3000)"]
    Nginx -->|"auth_request /_gateway/*"| Auth["auth-gateway (强密码+2FA)"]
    Nginx -->|"/_nas/*"| NasB["nas-bridge (群晖只读导入)"]
    Nginx -->|"/"| OWUI["open-webui (科研助手主界面)"]
    NasB -->|"内部 API"| OWUI
    NasB -->|"只读 List/Download"| Synology["群晖 NAS (Datahub-01)"]
    OWUI -->|"文档/PPT/PDF/图片"| Router["doc-router v2.0"]
    Router --> Tika["Apache Tika (-Xmx8g)"]
    Router -->|"视觉识图"| Ollama["Ollama (RTX 4090 三模型常驻)"]
    OWUI -->|"推理/嵌入/识图过滤器"| Ollama
    OWUI -->|"联网搜索"| SearXNG["SearXNG"]
```

| 容器 | 镜像 / 版本 | 所属网络 | 核心职责 |
| :--- | :--- | :--- | :--- |
| `nginx` | `nginx:1.27.3-alpine` (`@sha256`) | `edge-net`, `auth-net` | 唯一宿主机入口 `3000->80`，真实 IP 还原、分路由限流、CSP/HSTS、`auth_request` 鉴权与身份头防伪造 |
| `auth-gateway` | `lab-auth-gateway:2.1.0` | `auth-net` (internal) | 强密码、离线验证码、可开关数盾 OTP 2FA（`REQUIRE_TOTP`）、会话与审计后台 (`/_gateway/*`) |
| `nas-bridge` | `lab-nas-bridge:1.0.1` | `auth-net`, `egress-net` | 群晖 NAS 只读浏览与整文件夹一键流式导入知识库 (`/_nas/*`，上限 `5 GB`) |
| `open-webui` | `open-webui:v0.14.0` (`@sha256`) | `auth-net`, `ai-net`, `egress-net` | 对话、RAG 知识库、Whisper 语音转写、`vision_bridge_14b` 过滤器与外部 API 接入 |
| `ollama` | `ollama:v0.40.22` (`@sha256`) | `ai-net` (internal) | 本地 GPU 推理，三模型 `q8_0` 永久常驻 RTX 4090 显存 |
| `doc-router` | `lab-doc-router:2.0.0` | `ai-net` (internal) | 图片、图片版 PPTX、扫描版 PDF 视觉识别与 Tika 智能分流（上限 `5 GB`） |
| `tika` | `apache/tika:3.4.0.0` (`@sha256`) | `ai-net` (internal) | 常规 Office / 文本类文档高保真文字提取 (`-Xmx8g`) |
| `searxng` | `searxng:2024.11.26` (`@sha256`) | `ai-net`, `egress-net` | 免费本地联网搜索聚合（360 搜索 + 学术/代码源） |

---

## 核心文档导航（在线直阅 + Word 版下载）

| 文档 | GitHub 在线阅读 (Markdown) | Word 下载版 (`.docx`) | 定位 |
| :--- | :--- | :--- | :--- |
| **从 0 完整部署手册** | [`docs/DEPLOY.md`](docs/DEPLOY.md) | [`docs/word/科研助手_从0完整部署手册.docx`](docs/word/科研助手_从0完整部署手册.docx) | 纯净复现 SOP（含宿主机初始化、容器拉起、模型预热、验收清单） |
| **不同功能的实现（F01～F12）** | [`docs/FEATURES.md`](docs/FEATURES.md) | [`docs/word/科研助手_不同功能的实现.docx`](docs/word/科研助手_不同功能的实现.docx) | 12 项核心业务与安全模块的技术架构与实现详解 |
| **排障与加固全记录（P01～P26）** | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) | [`docs/word/科研助手_部署安全加固与运维排障全记录.docx`](docs/word/科研助手_部署安全加固与运维排障全记录.docx) | 26 个真实踩坑与报错的根因分析与彻底修复方案 |

---

## 目录结构

```text
.
├── docker-compose.yml          # 8 容器生产编排（4 层隔离网络 + Digest 锁定）
├── .env.example                # 脱敏环境变量模板
├── nginx/default.conf          # Nginx 入口反代与安全加固配置
├── auth-gateway/               # 前置登录与 2FA 网关源码
├── doc-router/                 # 多模态文档分流解析器 v2.0 源码
├── nas-bridge/                 # 群晖 NAS 只读导入服务 v1.0.1 源码
├── open-webui/                 # 幕后多模态识图过滤器 vision_bridge_14b.py
├── searxng/settings.yml        # 本地免费联网搜索配置（secret_key 已脱敏）
├── host-systemd/               # 宿主机 cgroupfs、GPU 150W、预热定时器、SSH/ICMP 及一键借卡指令 lab-ai
├── scripts/                    # 文档生成与 Word -> GitHub Markdown 自动同步脚本
└── docs/                       # 在线 Markdown 文档与同步导出的 Word 文档
```

---

## 一键启停与 4090 借卡跑实验（`lab-ai`）

服务器已安装 `/usr/local/bin/lab-ai`（源码见 [`host-systemd/lab-ai`](host-systemd/lab-ai)），便于课题组夜间借用 RTX 4090 跑训练实验：

```bash
lab-ai status    # 查看 8 容器、预热定时器、4090 显存/功耗与常驻模型
lab-ai gpu-off   # 停预热定时器 + 停 ollama 释放全部显存（不限制实验功耗；网页与 DeepSeek 照常可用）
lab-ai gpu-on    # 实验结束后恢复本地 3 模型常驻（自动防 OOM 检测 + 自动重锁 150W + 预热）
lab-ai stop      # 暂停全部 8 容器（保留数据，不限制实验功耗）
lab-ai start     # 一键恢复全部 8 容器（自动重锁 150W + 预热 3 模型）
```

---

## 文档与仓库同步维护

本机修改桌面三份 Word 文档或更新服务器源码后，执行以下命令即可一键完成 `Word → Markdown` 转换与脱敏检查：

```powershell
python scripts/sync_docs_to_md.py
git status
git add -A && git commit -m "docs/feat: ..." && git push
```
