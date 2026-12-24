#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates a comprehensive troubleshooting & operations handbook (.docx) covering
all 18 real issues encountered during deployment, security hardening, and demos of
NWAFU Mind (科研助手) on 172.16.0.167, saved to C:\\Users\\bhz\\Desktop\\知识库软件调研.
"""
import os
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

TARGET_DIR = r"C:\Users\bhz\Desktop\知识库软件调研"
os.makedirs(TARGET_DIR, exist_ok=True)
OUT_PATH = os.path.join(TARGET_DIR, "科研助手_部署安全加固与运维排障全记录.docx")


def set_cell_bg(cell, hex_color):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=75, bottom=75, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def style_run(run, size=10, bold=False, color=None, font_name="微软雅黑"):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def add_h1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(15)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    style_run(r, size=13.5, bold=True, color=(15, 45, 92))
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="4" w:color="1D4ED8"/></w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)
    return p


def add_h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    style_run(r, size=11, bold=True, color=(30, 64, 128))
    return p


def add_para(doc, text, bold_prefix="", space_after=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.22
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        style_run(rb, size=9.8, bold=True, color=(15, 23, 42))
    r = p.add_run(text)
    style_run(r, size=9.8, bold=False, color=(51, 65, 85))
    return p


def add_code_block(doc, code_text):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color="94A3B8")
    cell = tbl.rows[0].cells[0]
    set_cell_bg(cell, "F1F5F9")
    set_cell_margins(cell, 80, 80, 120, 120)
    cell.width = Cm(17.0)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.12
    r = p.add_run(code_text.strip("\n"))
    style_run(r, size=8.5, bold=False, color=(15, 23, 42), font_name="Consolas")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_styled_table(doc, headers, rows, col_widths_cm=None):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        set_cell_bg(cell, "1E3A5F")
        set_cell_margins(cell, 80, 80, 95, 95)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        style_run(r, size=9.2, bold=True, color=(255, 255, 255))
    for i, row in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row):
            cell = tbl.rows[i + 1].cells[j]
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 65, 65, 95, 95)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            style_run(r, size=8.8, bold=(j == 0), color=(30, 41, 59))
    if col_widths_cm:
        for row in tbl.rows:
            for j, w in enumerate(col_widths_cm):
                row.cells[j].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return tbl


def add_issue_card(doc, pid, title, severity, stage, symptom, root_cause, solution, verification):
    add_h2(doc, f"{pid}  {title}  [{severity} | {stage}]")
    add_styled_table(
        doc,
        ["排查维度", "详细记录"],
        [
            ["现象与原始报错", symptom],
            ["根本原因分析", root_cause],
            ["解决措施与变更", solution],
            ["复验结果与防复发", verification],
        ],
        col_widths_cm=[3.2, 13.8],
    )


def main():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.9)
        sec.bottom_margin = Cm(1.9)
        sec.left_margin = Cm(2.0)
        sec.right_margin = Cm(2.0)

    # Cover Header
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_after = Pt(4)
    style_run(p_org.add_run("西北农林科技大学 · 课题组 AI 科研知识库"), size=13, bold=True, color=(30, 64, 128))

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(6)
    style_run(p_title.add_run("「科研助手」（mind.nwafu.edu.cn）\n部署、安全加固与运维排障全记录"), size=17, bold=True, color=(15, 23, 42))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(12)
    style_run(
        p_sub.add_run("记录周期：2026 年 12 月 15 日 ～ 2026 年 12 月 24 日  |  服务器：172.16.0.167  |  共归档 26 项真实问题"),
        size=9.8,
        color=(100, 116, 139),
    )

    # Server & Stack Baseline
    add_styled_table(
        doc,
        ["环境项", "当前基线配置"],
        [
            ["宿主机硬件", "Dell Precision Tower 7910，2× Xeon E5-2650 v3（40 线程），125 GiB 内存，1.8 TB PERC H330 机械 RAID（ROTA=1），1× NVIDIA GeForce RTX 4090（24 GB 显存，永久限功 150W）"],
            ["操作系统与容器平台", "Ubuntu 22.04.5 LTS（内核 5.15.0-208-generic），Docker 29.1.3（CgroupDriver=cgroupfs），Docker Compose 2.40.3，OpenSSH_8.9p1 Ubuntu-3ubuntu0.18"],
            ["核心部署目录", "/home/robin/lab-ai（含 docker-compose.yml、.env、auth-gateway/、doc-router/、nginx/、searxng/、owui-data/、auth-data/、ollama-data/）"],
            ["运行容器栈（7 容器）", "nginx（1.27.3-alpine，唯一暴露 0.0.0.0:3000->80）、auth-gateway（2.0.0）、open-webui（v0.14.0）、ollama（v0.40.22，载有 qwen2.5:14b / qwen2.5vl:7b / bge-m3）、doc-router（1.0.0）、tika（3.4.0.0）、searxng（2024.11.26）"],
            ["重要配置文件备份", "~/.bashrc.bak.lab-ai；~/lab-ai/docker-compose.yml.bak.pre-gateway / .pre-ws / .pre-warmup / .pre-nginx-dir；~/lab-ai/nginx/default.conf.bak.pre-r01 / .pre-static-fix / .pre-csp-data；~/lab-ai/owui-data/webui.db.bak.pre-gateway；/etc/ssh/sshd_config.bak.pre-hardening；/etc/docker/daemon.json.bak.pre-cgroupfs；/etc/nvidia-container-runtime/config.toml.bak.pre-nocgroups"],
        ],
        col_widths_cm=[3.8, 13.2],
    )

    # Master Index Table
    add_h1(doc, "问题总览索引（P01～P26，按时间与模块分类）")
    index_rows = [
        ["P01", "基础环境", "中", "~/.bashrc 残留失效本地代理 127.0.0.1:7890 导致联网失败", "已解决"],
        ["P02", "基础环境", "中", "国内镜像源限速/卡死（7 KB/s）与模型拉取降速", "已解决"],
        ["P03", "基础环境", "中", "Open WebUI 启动卡死（huggingface.co Network is unreachable）", "已解决"],
        ["P04", "网络访问", "中", "校园网 / aTrust 阻断 3000 端口，浏览器直连无法打开", "已解决"],
        ["P05", "硬件稳定性", "严重", "对话触发 Dell T7910 电源 OCP 硬重启（Timeout, server not responding）", "已根治"],
        ["P06", "硬件稳定性", "高", "开机启动顺序导致 ollama 回退 CPU 且 systemd 报 ordering cycle", "已根治"],
        ["P07", "硬件稳定性", "严重", "Ubuntu 夜间自动更新触发 daemon-reload 致容器丢 GPU（NVML Unknown Error）退化为 100% CPU", "已根治"],
        ["P08", "性能优化", "低", "机械 RAID 盘首次冷加载 15GB 模型耗时 ~100s 触发超时", "已缓解"],
        ["P09", "多模态 RAG", "高", "Apache Tika 3.4.0 中文文档提取全文乱码（iso-8859-1）", "已解决"],
        ["P10", "多模态 RAG", "低", "上传 .mp4 视频未走本地 Faster-Whisper 转写", "已解决"],
        ["P11", "联网搜索", "中", "SearXNG 境外引擎不可达超时与中英文排序失衡", "已解决"],
        ["P12", "网关集成", "中", "webui.db root 属主报 readonly database 及 PersistentConfig 覆盖环境变量", "已解决"],
        ["P13", "网关集成", "高", "带网关 Cookie 访 /api/v1/auths/ 报 401 及退出后自动重登", "已解决"],
        ["P14", "网关集成", "高", "普通用户对话报 400 Model not found（model_unregistered）及异步文件上传时序", "已解决"],
        ["P15", "网关集成", "中", "Nginx ^~ 掩盖正则限流、tika 健康检查缺 wget、Python 3.11 f-string 嵌套引号", "已解决"],
        ["P16", "SSH 安全", "高", "sshd_config 缺 Include 未生效；加固后 Windows SSH 报 Corrupted MAC on input", "已解决"],
        ["P17", "审计与漏扫", "中", "信息处代码审计 11 项（MIND-01～11）及 Web 漏扫 8 类问题集中整改", "已解决"],
        ["P18", "主机漏扫", "高", "22 端口 OpenSSH 8.9p1 版本号误报、DH 算法（CVE-2002-20001）与 ICMP 时间戳", "已处置"],
        ["P19", "联网搜索", "高", "开启联网搜索仍只引用知识库（Bing 国内版软反爬蜜罐截断中文长词返回“西北地区”）", "已解决"],
        ["P20", "域名上线", "高", "通过 mind.nwafu.edu.cn 登录后报 500: Internal Error，刷新几次恢复（反代未配真实 IP + limit_conn 30 误杀 256 次前端 JS 分块）", "已解决"],
        ["P21", "域名上线", "高", "域名下提问仅思考 4 秒却卡顿十余秒无流式输出（校方反代 proxy-app-03 剥离 WebSocket 升级头致 350/350 次 400）", "已解决"],
        ["P22", "域名上线", "严重", "流式对话期间全站间歇性报 504 持续整 5 分钟（HTTP 长轮询按 1 token/次轮询达 ~90～130 req/s 触发学校反代 300s 防 CC 熔断）", "已解决"],
        ["P23", "域名上线", "高", "MacBook Safari 首次登录瞬间并发拉取 187 个 JS/CSS 块叠加 Docker 单文件挂载 Inode 失效，命中旧 limit_conn 120 报 429 致前端 500", "已根治"],
        ["P24", "联网搜索", "高", "本地 Qwen2.5 14B 开启联网搜索却不触发搜索直接反问（v0.14.0 默认原生 FC 注入 6346 token 25+ 工具淹没 14B 模型）", "已解决"],
        ["P25", "网关集成", "高", "对话框内无法上传图片测试多模态（Nginx CSP connect-src 缺少 data: blob: 拦截前端 fetch(\"data:image/...\")）", "已解决"],
        ["P26", "移动端 PWA", "高", "iPhone Safari 主屏幕 PWA 反复纯白屏且连带浏览器打不开（172 个 /_app/immutable/ 冷加载撞破学校外层网关防 CC 5 分钟封 IP + 删图标清缓存死循环）", "已缓解 / 待校方放行"],
    ]
    add_styled_table(
        doc,
        ["编号", "所属阶段", "级别", "问题核心摘要", "状态"],
        index_rows,
        col_widths_cm=[1.4, 2.2, 1.3, 10.1, 2.0],
    )

    # Chapter 1
    add_h1(doc, "第一章：基础环境、网络与镜像拉取问题（P01～P04）")
    add_issue_card(
        doc, "P01", "宿主机 ~/.bashrc 残留失效本地代理导致联网失败", "中", "基础环境",
        "登录服务器执行 curl / apt / pip / 拉取资源时频繁连接失败或超时，环境变量中存在 http_proxy=http://127.0.0.1:7890、https_proxy=http://127.0.0.1:7890，但本机 7890 端口并未运行代理服务。",
        "此前用户在服务器配置过本地代理并写入 ~/.bashrc，后续停掉代理软件后环境变量仍持续生效，导致所有走系统代理的 CLI 请求全部打向关闭的 127.0.0.1:7890。",
        "备份原文件为 ~/.bashrc.bak.lab-ai，注释掉 ~/.bashrc 中所有 127.0.0.1:7890 代理导出行，并检查确认 /etc/environment 及 Docker systemd 环境无残留失效代理。",
        "重新打开终端环境检查代理变量为空，apt、pip（清华源）、Docker 拉取均恢复直连。",
    )
    add_issue_card(
        doc, "P02", "国内 Docker 镜像源限速卡死与大模型下载降速", "中", "基础环境",
        "1) 使用 ghcr.nju.edu.cn 拉取 Open WebUI 镜像时速度骤降至 7 KB/s；使用 Cloudflare 套壳源（docker.1ms.run、docker.1panel.live、docker.xuanyuan.me）拉取大层时限速在 10～120 KB/s。\n2) Ollama 官方源拉取 bge-m3 过程中速率跌至 ~230～307 KB/s。",
        "高校镜像与部分免费公益 Docker 代理源对单连接大 Blob（数 GB 镜像层）实施了严格限速或上游回源阻塞。",
        "1) 实测优选镜像源：/etc/docker/daemon.json 配置 DaoCloud（https://docker.m.daocloud.io）与 max-concurrent-downloads: 6；nginx:alpine 与 searxng:latest 改走华为云 SWR（swr.cn-north-4.myhuaweicloud.com/ddn-k8s/...，实测 ~15 MB/s），open-webui 与 ollama 走 DaoCloud（ghcr.m.daocloud.io / docker.m.daocloud.io）。\n2) Python 依赖统一指定清华 PyPI 源（https://pypi.tuna.tsinghua.edu.cn/simple，实测 41 MB/s）。\n3) Ollama 利用本地分片断点续传并结合国内镜像顺利拉完 bge-m3、qwen2.5vl:7b、qwen2.5:14b。",
        "全部 6 个基础镜像完成本地缓存并在 V2 阶段锁定不可变 @sha256 摘要，后续重建容器不再依赖外网重拉。",
    )
    add_issue_card(
        doc, "P03", "Open WebUI 初始化卡死（无法连接 huggingface.co）", "中", "基础环境",
        "Open WebUI 容器启动后长期停留在初始化阶段，3000 端口无响应；容器日志报错连接 huggingface.co 失败：Network is unreachable / ConnectTimeoutError。",
        "Open WebUI 启动及启用本地语音转写（Faster-Whisper）/ 分词器时会尝试从 huggingface.co 下载模型或配置，而校园网服务器无法直连 huggingface.co。",
        "在 docker-compose.yml 的 open-webui 环境变量中追加 HF_ENDPOINT=https://hf-mirror.com，将全部 HuggingFace 请求指向国内镜像站，随后重建容器。",
        "重启后 Open WebUI 顺利完成初始化并响应 HTTP 200（/health 返回 {\"status\":true}），内置 Faster-Whisper 下载模型链路畅通。",
    )
    add_issue_card(
        doc, "P04", "校园网 / aTrust 阻断 3000 端口导致浏览器无法直连", "中", "网络访问",
        "用户在宿舍/校园网环境（含连接 aTrust）浏览器访问 http://172.16.0.167:3000 一直超时打不开，同网段室友同样无法打开；但 22 端口 SSH 可以正常连上。",
        "宿主机 ufw 为 inactive 且 0.0.0.0:3000 正常监听（本地 curl http://127.0.0.1:3000 返回 200），说明阻断发生在学校边界策略 / aTrust 访问控制列表——当前仅对 172.16.0.167 放行了 22 端口，未对普通客户端放行 3000 端口。",
        "1) 域名上线前的过渡/演示方案：利用已放行的 22 端口建立加密本地端口转发：\n   ssh -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 3000:127.0.0.1:3000 robin@172.16.0.167\n   随后在本机浏览器打开 http://127.0.0.1:3000。\n2) 长期正式方案：向学校信息处申请域名 https://mind.nwafu.edu.cn，由学校统一反向代理网关直接回源至内网 172.16.0.167:3000，师生无需连接 aTrust 即可直连访问。",
        "SSH 隧道演示稳定可用；安全合规改造已全部通过，待域名解析生效即可无缝切换。",
    )

    # Chapter 2
    add_h1(doc, "第二章：硬件供电、显卡与运行时稳定性问题（P05～P08）")
    add_issue_card(
        doc, "P05", "【严重】向本地模型发消息触发整机硬重启（Dell T7910 电源 OCP）", "严重", "硬件稳定性",
        "1) 在 Open WebUI 选 qwen2.5:14b 发送 \"hello\" 后网页一直在转圈，紧接着点击设置-文档一片空白，随后 SSH 终端直接报错断开：\n   Timeout, server 172.16.0.167 not responding.\n2) 重新检查服务器发现 last reboot 与 journalctl --list-boots 记录了 23:46:22、00:02:17 两次整机硬重启；降功至 250W 后短句测试通过，但从 Open WebUI 发真实对话时 00:20 再次触发整机掉电重启！",
        "重启前系统日志无任何关机指令、Kernel Panic 或 OOM 报错，在正常秒级戛然而止——典型的硬件电源过流保护（OCP）瞬时硬断电：\n1) 服务器为 2015 年 Dell Precision Tower 7910 双路工作站，12V 电源采用多路分流限流设计（单路 12V 保护阈值约 18A ≈ 216W）；\n2) RTX 4090 默认功耗墙高达 450W（微秒级瞬时峰值更高）；\n3) 首次限功至 250W 时，单条短句 decode 实测仅 196W 未越线，但 Open WebUI 真实对话会同时触发主对话长 System Prompt Prefill + 自动生成标题/标签/追问并发，Tensor Core 满载瞬间拉升功耗冲破 216W 触发电源 OCP 断电！",
        "将 RTX 4090 硬件功耗上限永久下调至硬件允许的最低安全值 150W（远低于单路 216W 保护线），同时开启持久模式与默认计算模式，固化为系统服务 /etc/systemd/system/nvidia-lab-tuning.service：\n• nvidia-smi -pm 1\n• nvidia-smi -c DEFAULT\n• nvidia-smi -pl 150",
        "在 150W 限功下执行严苛重载压测：\n• 2075 tokens 长提示词 Prefill + 200 tokens 解码：Prefill 1259 tok/s，Decode 35.7 tok/s，实测功耗 117W / 150W，温度 46°C；\n• 流式对话 + 自动生成标题 + bge-m3 向量化三路并发压测：100% 稳过，零掉电重启。\n此后再未发生过一次硬件重启（⚠️ 切勿人为调高 150W 限功值）。",
    )
    add_issue_card(
        doc, "P06", "开机启动顺序致 ollama 回退 CPU 及 systemd 循环依赖", "高", "硬件稳定性",
        "1) 服务器硬重启恢复后测试推理，发现显卡显存仅占 1 MiB、推理速度仅 7.2 tok/s、宿主机 CPU load 飙升至 12.47（回退纯 CPU）。\n2) dmesg 报错：\n   systemd[1]: docker.service: Found ordering cycle on nvidia-lab-tuning.service/start\n   systemd[1]: docker.service: Job nvidia-lab-tuning.service/start deleted to break ordering cycle",
        "1) 初始版 nvidia-lab-tuning.service 同时写了 After=multi-user.target 与 Before=docker.service，而 docker.service 本身隶属于 multi-user.target，构成 systemd 死循环依赖，导致开机时 systemd 直接丢弃了 nvidia-lab-tuning.service！\n2) Docker 容器拉起早于显卡持久模式就绪，导致 ollama 初始化未发现 GPU 而回退 CPU。",
        "修正 /etc/systemd/system/nvidia-lab-tuning.service 的 Unit 依赖为：\n   After=nvidia-persistenced.service\n   Before=docker.service\n   WantedBy=multi-user.target\n执行 systemctl daemon-reload && systemctl enable nvidia-lab-tuning.service。",
        "使用 systemd-analyze verify 核验已无任何 ordering cycle 报错；开机后确保先完成 150W 限功与显卡持久模式再启动 Docker 容器。",
    )
    add_issue_card(
        doc, "P07", "【演示现场故障】Ubuntu 夜间自动更新致容器丢 GPU（NVML Unknown Error）退化为 100% CPU", "严重", "硬件稳定性",
        "1) 12 月 18 日早上给老师演示时，向本地 qwen2.5:14b 提问长达 3 分钟无任何回答；\n2) 排查发现 ollama ps 显示 qwen2.5:14b 运行在 100% CPU，4090 显存占用 1 MiB，CPU 正以 31 tok/s 慢爬 6204 tokens 的 RAG 上下文；\n3) 在 ollama 容器内执行 nvidia-smi 报错：\n   Failed to initialize NVML: Unknown Error\n4) 首次尝试按旧方案修改 /etc/nvidia-container-runtime/config.toml 为 no-cgroups = true 后重建容器，结果连全新 docker run --gpus all 也同样报 NVML Unknown Error！",
        "1) 根因：排查 /var/log/apt/history.log 发现当日 06:43 Ubuntu unattended-upgrades 自动升级了 rsync 等包并触发 systemctl daemon-reload。Ubuntu 22.04 + Docker 默认 systemd cgroup v2 驱动存在著名缺陷——systemd daemon-reload 会清空运行中容器的 eBPF 设备 cgroup 白名单，剥夺容器访问 /dev/nvidia* 的权限，导致次日重新加载模型时 NVML 初始化失败并静默回退到 CPU！\n2) 二次踩坑根因：在 cgroup v2 环境下，设置 no-cgroups = true 会让 nvidia-container-cli 跳过设备白名单注入，导致新容器同样无法访问 GPU 设备节点。",
        "1) 立即恢复 /etc/nvidia-container-runtime/config.toml 为 #no-cgroups = false 并重建 ollama 恢复现场演示；\n2) 演示结束后实施彻底根治方案：在 /etc/docker/daemon.json 中追加：\n   \"exec-opts\": [\"native.cgroupdriver=cgroupfs\"]\n   重启 docker.service 使 Docker 脱离 systemd cgroup 托管（改为独立 cgroupfs 管理容器设备白名单），彻底免疫 systemd daemon-reload 刷新。",
        "现场实测压测验证：\n• docker info 确认 CgroupDriver=cgroupfs；\n• 手动执行 sudo systemctl daemon-reload 模拟夜间自动更新；\n• 重载后立即执行 docker exec ollama nvidia-smi 正常识别 RTX 4090（150.00 W）；\n• qwen2.5:14b 实测 100% GPU（显存 15058 MiB），7/7 容器全部 healthy。",
    )
    add_issue_card(
        doc, "P08", "机械 RAID 盘冷加载 15GB 模型耗时长引发接口超时", "低", "性能优化",
        "全部 7 个容器刚重启后立即发起首次对话，自动化测试脚本（90 秒超时）报 TimeoutError: timed out，但查看 ollama 日志发现该请求实际在 1m40s 后返回了 200 OK。",
        "服务器系统盘为 PERC H330 机械硬盘 RAID（ROTA=1，顺序读约 150 MB/s），全栈重启并发读盘时从磁盘冷加载 15GB 的 qwen2.5:14b 权重耗时约 90～100 秒；而模型加载进显存后的对话响应仅需 1～2 秒。",
        "1) 在 docker-compose.yml 中将 ollama 的 OLLAMA_KEEP_ALIVE 调大为 60m（默认仅 5m），避免日常间隔提问反复冷加载；\n2) Nginx 配置 proxy_read_timeout 600s 防止冷加载期间反代提前断连；\n3) 建议重要演示前 5 分钟先发一句“你好”预热模型进 4090 显存。",
        "模型驻留显存期间首字响应 <1 秒，连续 1 小时内免冷加载。",
    )

    # Chapter 3
    add_h1(doc, "第三章：多模态知识库 RAG 与本地联网搜索问题（P09～P11、P19、P24）")
    add_issue_card(
        doc, "P09", "Apache Tika 3.4.0 中文文档提取乱码", "高", "多模态 RAG",
        "通过 doc-router 上传包含中文正文的 .docx 文档至 Tika 3.4.0 解析，返回的 page_content 全部呈现拉丁乱码（如 Ã¦ÂµÂÃ¨Â¯Â），导致中文知识库检索彻底失效。",
        "Apache Tika 3.4.0 内置 Jetty 12 服务端：当客户端请求头仅发送 Accept: text/plain 而未显式指定 charset 时，Tika 响应体实际发出的仍是 UTF-8 字节流，但 HTTP 响应头被 Jetty 标为 content-type: text/plain;charset=iso-8859-1；httpx 的 resp.text 轻信响应头按 ISO-8859-1 解码导致中文全乱码。",
        "修改 doc-router/router.py：\n1) 向 Tika 发送请求头改为 headers={\"Accept\": \"text/plain; charset=utf-8\"}；\n2) 解码改为强制按 UTF-8 解析原始字节流：text = resp.content.decode(\"utf-8\", errors=\"replace\").strip()。",
        "使用包含中文内容的真实 .docx 文件经 Open WebUI → doc-router → Tika 端到端上传测试，提取中文完整无乱码。",
    )
    add_issue_card(
        doc, "P10", "Open WebUI v0.14.0 上传 .mp4 视频未走本地语音转写", "低", "多模态 RAG",
        "检查 Open WebUI v0.14.0 配置发现，上传 .mp4 会议/实验录像时不会被路由至本地 Faster-Whisper 进行音轨语音转文字，导致视频文件进入空文本提取。",
        "Open WebUI 默认 audio.stt.supported_content_types 仅包含 audio/* 与 video/webm，未覆盖最常见的 video/mp4 格式。",
        "在 docker-compose.yml 环境变量中配置 AUDIO_STT_ENGINE=（启用本地 Faster-Whisper）与 AUDIO_STT_SUPPORTED_CONTENT_TYPES=audio/*,video/*，并同步持久化写入 webui.db。",
        "全部常见音频及 .mp4/.mov/.webm 视频文件上传均可自动走本地 Whisper 语音转写并入库检索。",
    )
    add_issue_card(
        doc, "P11", "本地免费联网搜索（SearXNG）境外引擎超时与结果权重失衡", "中", "联网搜索",
        "部署 SearXNG 接入 Open WebUI 联网搜索时，默认启用的 Google、DuckDuckGo、Wikipedia 等境外搜索引擎在国内校园网环境不可达，每次检索均拖慢至超时，且中文提问容易被纯英文 arXiv 条目挤占前排。",
        "SearXNG 默认开启了数十个全球引擎，其中大量境外站点在服务器网络环境下连接超时；同时中文日常新闻与英文学术论文默认权重相同。",
        "在 ~/lab-ai/searxng/settings.yml 中通过 keep_only 屏蔽全部不可达境外引擎，仅保留服务器实测直连稳定的 5 个引擎并微调权重与 5 秒超时：\n• bing（weight: 1.5）、bing news（中文与常规检索）\n• arxiv（weight: 0.6）、pubmed、github（科研与学术检索）\n同步在 Open WebUI 配置 SEARXNG_QUERY_URL=http://searxng:8080/search?q=<query>。",
        "实测中文时事（如诺贝尔奖）精准命中中科院官网等中文信源，英文学术词（如 Qwen2.5-VL）精准返回 arXiv 论文原文链接，零外部 API 费用。",
    )
    add_issue_card(
        doc, "P19", "开启联网搜索仍只引用知识库（Bing 国内版软反爬蜜罐截断中文词）", "高", "联网搜索",
        "在 Open WebUI 开启联网搜索并向 DeepSeek 提问“西北农林科技大学 信息工程学院 刘斌 教授 教师简介”，展开「已联网搜索」工具输出发现返回的竟全是《西北地区（中国内陆区域）_百度百科》《西北旅游攻略》等无关内容，导致模型放弃联网结果、只能回头引用本地知识库文件。",
        "容器内直连复现确认：微软必应国内版（cn.bing.com）对无浏览器 Cookie/JS 令牌的服务器请求启用了“软反爬蜜罐”——不返回 403 或验证码，而是静默将中文长查询词截断为前两个字（如“西北”），返回 HTTP 200 的无关百科垃圾结果，骗过了 SearXNG 解析器；同时 arxiv 短时高频请求也出现 too many requests。",
        "修改 ~/lab-ai/searxng/settings.yml（保留既有生产 secret_key）：\n1) 彻底移除触发软反爬蜜罐的 bing 与 bing news 引擎；\n2) 利用 SearXNG 内置 xpath 引擎接入国内直连稳定、且直接提供真实原始 URL（@data-mdurl）的 360 搜索（www.so.com，weight: 2.0，default_lang: zh-CN）；\n3) 学术引擎扩充为 crossref（weight: 0.8）+ arxiv（0.6）+ pubmed + github，并重启 searxng。",
        "通过 Open WebUI 内部 search_searxng() 复测完全相同的提问：\n• “西北农林科技大学 信息工程学院 刘斌 教授 教师简介”第 1 条直接精准命中西农信息工程学院官方教师主页（https://cie.nwsuaf.edu.cn/szdw/js/2014110093/index.htm）；\n• “2026 诺贝尔物理学奖”与“Qwen2.5-VL technical report”均精准返回真实中文新闻与论文链接。",
    )
    add_issue_card(
        doc, "P24", "本地 Qwen2.5 14B 开启「联网搜索」却完全不触发搜索（原生工具调用淹没 + 网页抓取慢）", "高", "联网搜索",
        "2026-12-20 20:29 刘斌老师在手机端选中“Qwen2.5 14B（主力科研问答）”并明确打开了底部的「联网搜索」开关，提问“西北农林科技大学刘斌”，但模型未触发任何搜索（SearXNG 日志 0 次请求，界面无「已联网搜索」标记），直接反问“您想了解关于西北农林科技大学刘斌教授的哪些信息呢？”。",
        "排查 Open WebUI v0.14.0 源码（utils/middleware.py:2718-2720）与 Ollama 日志查明两层原因：\n1) 默认原生 Function Calling 跳过强制联网搜索：Open WebUI v0.14.0 默认对所有模型启用 Native Function Calling（非 legacy 模式），此时即使前端打开「联网搜索」，middleware.py 也会跳过确定性的 chat_web_search_handler()，改为向模型注入 25+ 个英文内置工具（用户目录、笔记、日历、记忆、子代理、user_input、search_web 等，总计高达 6,346 tokens！），完全交由模型自行决定是否调用 search_web；本地 14B 模型面对 6,346 tokens 冗长英文工具定义和简短中文人名，直接忽略了 search_web 改为反问用户，且每次普通对话也白白浪费 ~2 秒 prefill；\n2) 默认强制搜索链路慢：传统 RAG 联网搜索模式默认开启 web_loader 逐个抓取 15 个目标网页正文再向量化入库，遇到国内失效或 GBK 网页时会拖慢至 ~35～42 秒。",
        "零停机通过 Open WebUI 管理员 API 更新并同步写入 docker-compose.yml：\n1) 将本地模型 qwen2.5:14b 与 qwen2.5vl:7b 的 params.function_calling 设为 \"legacy\"：只要用户打开「联网搜索」开关，无论提问多简短都 100% 强制触发 SearXNG 检索并附来源引用，同时彻底去除每次对话 6,346 tokens 的冗余英文工具开销；外部 DeepSeek 强推理模型继续保留原生工具调用；\n2) 在 webui.db 与 docker-compose.yml 同步启用 BYPASS_WEB_SEARCH_WEB_LOADER=true 与 BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL=true：强制联网搜索直接使用 SearXNG 返回的高质量标题+摘要+原始链接直入 32K 上下文，免去死链抓取超时与临时向量化等待（不影响 DeepSeek 原生 search_web/fetch_url 工具）。",
        "以刘斌老师账号（liubin0929@nwafu.edu.cn）做 3 项端到端实测全部通过：\n• 复现原问题“西北农林科技大学刘斌”+ 联网搜索 ON：9.81 秒返回详实介绍并附 15 个真实网页链接来源；\n• 普通对话（联网搜索 OFF）：响应提速至 0.37 秒；\n• 知识库 RAG（挂载 #测试知识库）：7.70 秒准确命中并输出带 [3][8] 引用的知识库内容。",
    )

    # Chapter 4
    add_h1(doc, "第四章：安全认证网关集成与 Open WebUI 适配问题（P12～P15、P25）")
    add_issue_card(
        doc, "P12", "webui.db 只读权限报错及 PersistentConfig 覆盖环境变量", "中", "网关集成",
        "1) 用普通用户 robin 运行 Python 更新 ~/lab-ai/owui-data/webui.db 报错：\n   sqlite3.OperationalError: attempt to write a readonly database\n2) 仅修改 docker-compose.yml 中的 ENABLE_LOGIN_FORM=false、ENABLE_SIGNUP 等环境变量重启后，Open WebUI 界面行为未按预期切换。",
        "1) webui.db 由以 root 运行的 open-webui 容器创建，宿主机文件属主为 root:root；\n2) Open WebUI v0.14.0 的 PersistentConfig 机制在首次初始化后将配置落入 SQLite config 键值表（如 ui.enable_login_form、ui.default_user_role），后续重启时数据库值优先级高于环境变量。",
        "先停止 open-webui 避免 SQLite 锁竞争，再通过 sudo python3 同步更新 webui.db 的 config 表对应键（ui.enable_login_form=false、ui.enable_signup=false、ui.default_user_role=\"user\"、ui.enable_password_change_form=false 及 rag.external_document_loader_api_key），随后重启容器。",
        "配置持久化生效且与环境变量严格一致，重启容器不会漂移。",
    )
    add_issue_card(
        doc, "P13", "携带网关 Cookie 访问 /api/v1/auths/ 报 401 及退出自动重登问题", "高", "网关集成",
        "1) 完成网关密码 + TOTP 登录并获得有效 _gw_session Cookie 后，访问 /_gateway/admin 返回 200，但经 Nginx（auth_request 返回 200 且注入 X-User-Email）访问 Open WebUI 的 GET /api/v1/auths/ 仍返回 401 Unauthorized。\n2) 既有管理员中文姓名“翟邦浩”直接放入 HTTP Header 存在编码风险。\n3) 点击 Open WebUI 原生“退出登录”若未同步销毁网关会话，刷新页面会被自动重登。",
        "阅读 Open WebUI v0.14.0 源码（routers/auths.py）查明：\n1) 启用 WEBUI_AUTH_TRUSTED_EMAIL_HEADER 后，Open WebUI 仅在 POST /api/v1/auths/signin 中校验可信请求头并签发内部 JWT token Cookie；GET /api/v1/auths/ 等接口必须携带该 token Cookie 且校验其与 X-User-Email 一致；\n2) Open WebUI 对 X-User-Name 自动执行 urllib.parse.unquote(..., encoding='utf-8')；\n3) Open WebUI 登出接口 POST /api/v1/auths/signout 支持返回 redirect_url 引导前端跳转。",
        "1) auth-gateway 在 TOTP 验证通过后，内部直接请求 http://open-webui:8080/api/v1/auths/signin（携带 X-User-Email 与 URL 编码后的 X-User-Name），将签发的 Open WebUI token Cookie 与 _gw_session 一并安全下发；\n2) Nginx 拦截 POST /api/v1/auths/signout 转发至 auth-gateway 内部登出接口，同步销毁 auth.db 会话、向 Open WebUI 吊销内部 token、清空全部认证 Cookie 并返回 redirect_url: /_gateway/login?msg=logout。",
        "管理员（bhz@nwafu.edu.cn / 翟邦浩 / admin）与普通用户登录后立即访问 /api/v1/auths/ 均返回 200，中文名完整继承；退出登录后复用旧 Cookie 访问返回 302/401，彻底杜绝自动重登。",
    )
    add_issue_card(
        doc, "P14", "普通用户调用本地模型报 400 Model not found 及文件异步解析时序问题", "高", "网关集成",
        "1) 使用普通用户（role=user，如 audit_test@nwafu.local）调用 POST /api/chat/completions 对话 qwen2.5:14b 时返回 HTTP 400 Bad Request；open-webui 日志记录：\n   WARNING | check_model_access:529 - Model access denied: model_id='qwen2.5:14b' reason=model_unregistered\n2) 测试脚本上传 .docx 至 POST /api/v1/files/ 后立刻读取响应 data.content 为空并立即删除文件，导致日志报 Error processing file。",
        "1) Open WebUI v0.14.0 默认开启模型访问控制：管理员默认绕过检查，而普通用户无法访问未在 model 表注册且未授予 read 权限的 Ollama 基础模型；\n2) Open WebUI v0.14.0 的文件上传解析为异步后台任务，POST 返回 200 时仅入队尚未解析完毕。",
        "1) 初期排查阶段曾以 BYPASS_MODEL_ACCESS_CONTROL=True 验证链路；随后按代码审计 MIND-05 最小权限要求，改为彻底关闭 BYPASS_MODEL_ACCESS_CONTROL=false 与 ENABLE_SIGNUP=false，并在 webui.db 的 model 与 access_grant 表中显式注册并仅向 user:* 授予 qwen2.5:14b、qwen2.5vl:7b 的 read 权限（既保障普通成员可用，又防止未来私有/收费模型越权）；\n2) 自动化测试增加对 GET /api/v1/files/{id} 的状态轮询，确认解析完成后再校验中文正文并清理测试文件。",
        "在 BYPASS_MODEL_ACCESS_CONTROL=false 与 ENABLE_SIGNUP=false 严格模式下，普通用户流式对话 qwen2.5:14b 返回 200 OK，原生 /api/v1/auths/signup 返回 403，中文 .docx 上传解析正文 100% 完整。",
    )
    add_issue_card(
        doc, "P15", "Nginx 路由优先级、tika 健康检查与 Python 3.11 语法细节踩坑", "中", "网关集成",
        "1) V2 加固时发现 Nginx 若写 location ^~ /_gateway/ 会阻断后续正则限流块 location ~ ^/_gateway/(login|totp|password)$ 匹配；\n2) 为 tika 添加基于 wget 的 healthcheck 后状态一直停留在 health: starting（镜像内无 wget/curl）；\n3) auth-gateway 编写过程出现 Python 3.11 不支持的嵌套同引号 f-string（PEP 701 为 3.12 特性）及 PowerShell 5.1 长命令行/双引号转义报错。",
        "1) Nginx 匹配优先级中 ^~ 前缀匹配会中止正则 location 匹配；\n2) apache/tika:3.4.0.0 为极简 JRE 镜像，仅含 bash 与 java；\n3) 宿主机容器运行 Python 3.11.18，f-string 表达式内不可嵌套反斜杠或同类型引号。",
        "1) Nginx 改为普通前缀 location /_gateway/，确保精确匹配（=）与正则限流匹配（~）正确优先命中；\n2) tika 的 healthcheck 改用纯 Bash 内置 TCP 探测：bash -c 'exec 3<>/dev/tcp/127.0.0.1/9998 && printf \"GET /tika HTTP/1.0\\r\\n\\r\\n\" >&3 && head -n1 <&3 | grep -q 200'；\n3) 全部 Python 源码上传前均通过 ast.parse 与目标机 python3 -m py_compile 双重编译校验。",
        "nginx -t 校验通过且限流生效；全部 7/7 容器（含 tika）均稳定显示 Up (healthy)。",
    )
    add_issue_card(
        doc, "P25", "对话框内无法上传图片测试多模态（Nginx CSP connect-src 拦截浏览器本地 data: URI）", "高", "网关集成",
        "2026-12-20 21:08 用户在桌面 Chrome 浏览器测试多模态模型（qwen2.5vl:7b）时，在对话框里选择/粘贴图片完全无反应、无法上传；排查 Nginx 与 Open WebUI 日志发现服务端收到 0 次 POST /api/v1/files/ 请求（而同期普通 .pptx / .pdf 文件上传返回 200 OK）。",
        "排查 Open WebUI v0.14.0 前端编译代码（D8frdpU6.js 的 inputFilesHandler 图片分支）精确定位：\n1) 普通文档（.pptx / .pdf）直接调用 POST /api/v1/files/；而图片文件（.png / .jpg / .webp 等）会先经 FileReader.readAsDataURL() 转为 data:image/...;base64,...，随后调用浏览器内置 fetch(\"data:image/...\") 转成 Blob 再发起上传；\n2) V2.0 安全加固时在 Nginx 的 Open WebUI 路由上配置了 Content-Security-Policy，其中 connect-src 仅写了 'self' ws: wss:（缺少 data: 和 blob:），导致 Chrome 浏览器在发起 fetch(\"data:image/...\") 时直接按 CSP 违规静默拦截并中断，上传请求根本没有发出！",
        "修改 ~/lab-ai/nginx/default.conf（原文件备份为 default.conf.bak.pre-csp-data），在 Open WebUI 的两个路由块（location ~ ^/(_app|static|assets)/ 与 location /）中将 connect-src 调整为：\n   connect-src 'self' data: blob: ws: wss:;\n（仅允许浏览器内存本地的 data:/blob: URI，依然严格封禁一切外部域名，且 /_gateway/ 登录与管理页继续维持零妥协的严格 CSP）。随后执行 docker exec nginx nginx -t && docker exec nginx nginx -s reload 热生效。",
        "1) nginx -T 确认 Open WebUI 路由已下发 connect-src 'self' data: blob: ws: wss:，/_gateway/ 严格 CSP 未受影响；\n2) 端到端实测通过 POST /api/v1/files/?process=false 上传测试红图并交由 qwen2.5vl:7b 识别，准确回答“这张图片是红色。”，RTX 4090 稳守 116W / 150W 限功红线；\n3) 提示：因浏览器页面缓存了旧响应头，已打开网页需刷新一次页面（F5）即可立刻恢复图片上传与粘贴。",
    )

    # Chapter 5
    add_h1(doc, "第五章：宿主机 SSH 加固、安全审计与域名上线反代适配（P16～P18、P20～P23）")
    add_issue_card(
        doc, "P16", "SSH 加固未加载及 Windows OpenSSH 8.6 报 Corrupted MAC on input", "高", "SSH 安全",
        "1) 初次写入 /etc/ssh/sshd_config.d/99-lab-hardening.conf 并 reload 后，sshd -T 显示弱 MAC 与 X11Forwarding 均未改变；\n2) 修复 Include 使加固生效后，用户本机 Windows PowerShell 执行 ssh -L 3000:... 连接报错中断：\n   Corrupted MAC on input.\n   ssh_dispatch_run_fatal: Connection to 172.16.0.167 port 22: message authentication code incorrect\n   而 Python Paramiko 连接完全正常！",
        "1) 宿主机 /etc/ssh/sshd_config 历史版本缺少 Include /etc/ssh/sshd_config.d/*.conf 指令，导致 drop-in 文件被忽略；\n2) 使用 ssh -vv 抓包定位真相：加固禁用 chacha20-poly1305 后，Windows 10/11 自带的 OpenSSH_for_Windows_8.6p1 自动顺位协商到 aes128-ctr + umac-128-etm@openssh.com，而 Win32 OpenSSH 8.6 的 umac-128 算法存在已知实现缺陷（Win32-OpenSSH #1944），握手进入加密帧后立刻校验失败！Paramiko 因协商到 hmac-sha2-256 所以未触发。",
        "1) 在 /etc/ssh/sshd_config 顶部追加 Include /etc/ssh/sshd_config.d/*.conf（符合 OpenSSH 首次匹配优先原则）；\n2) 从 /etc/ssh/sshd_config.d/99-lab-hardening.conf 的 MACs 列表中移除有兼容缺陷的 umac-128*，仅保留安全合规且全平台兼容的 SHA-2 系列：\n   MACs hmac-sha2-512-etm@openssh.com,hmac-sha2-256-etm@openssh.com,hmac-sha2-512,hmac-sha2-256\n3) 每次修改均严格执行 sudo sshd -t 验证语法后再 reload，并另起新会话验证连通。",
        "sshd -T 确认弱算法已全部清除；本机 Windows OpenSSH_for_Windows_8.6p1 与 Paramiko 均实测正常登录无报错。",
    )
    add_issue_card(
        doc, "P17", "信息处代码审计 11 项（MIND-01～11）与 Web 漏扫 8 类问题集中整改", "中", "审计与漏扫",
        "1) 代码审计报告（0 严重、0 高危、6 中危、5 低危）：缺少审计日志（MIND-01）、账号锁定可被用于定向 DoS（MIND-02）、XFF/Proto 头未清洗（MIND-03）、开放注册无限流与密钥明文回显（MIND-04）、Open WebUI 权限弱化（MIND-05）、镜像/依赖未锁版本（MIND-06）、doc-router 空密钥可绕过（MIND-07）、改密不校验 2FA（MIND-08）、账号枚举（MIND-09）、管理员身份硬编码与密钥前 8 位展示（MIND-10）、缺 CSRF/CSP/HSTS/POST 登出/limit_req/容器加固（MIND-11）。\n2) Web 漏扫报告（0 高危、1 中危、5 低危、2 信息）：审核期 HTTP 明文传输、密码框缺 autocomplete=\"off\"、登录页缺图形验证码、缺 CSP / X-Download-Options / X-Permitted-Cross-Domain-Policies 响应头。",
        "V1.0 版本优先满足基础 2FA 与强密码闭环，尚未全面覆盖等保审计日志、抗定向 DoS、反向代理信任边界清洗、供应链摘要锁定及精细化浏览器防护头。",
        "全面升级发布 V2.0 安全加固版：\n• 审计日志：SQLite audit_logs 表 + stdout JSON 结构化日志 + 管理后台检索；\n• 防爆破与防 DoS：改为 (IP+账号) 组合锁 15 分钟 + 纯 IP 喷洒锁 + 3 次后渐进延迟；\n• 头清洗：Nginx geo 可信代理白名单覆盖非信任源 XFF/Proto，auth-gateway 仅信任 172.16.0.0/12 取最右非代理跳，COOKIE_SECURE_MODE 默认 always；\n• 验证码与注册：基于 Pillow 实现本地离线图形验证码，注册限 @nwafu.edu.cn 与单 IP 每日 5 次，彻底去除所有密钥明文回显与片段展示，管理员建号/改密强制首次改密；\n• 鉴权与防枚举：改密强制校验 TOTP，登录/注册统一模糊响应 + Dummy Argon2 恒时比对；\n• 供应链与隔离：6 个基础镜像全锁定 @sha256 摘要，doc-router 独立镜像 + fail-closed + hmac.compare_digest + 100MB 限制；拆分为 4 层网络（auth-net / ai-net 设 internal: true），容器全面非 root + 只读 + cap_drop ALL + healthcheck；\n• Web 漏扫项：外置 app.css/app.js 配合无 unsafe-inline 严格 CSP、补齐全部安全响应头与条件 HSTS、全表单加 CSRF Token 与 autocomplete=\"off\"、仅 POST 登出。",
        "24/24 项自动化 POC 与核心知识库回归测试全部通过；已同步生成脱敏 V2.0 源码审计包与 Word 版《漏洞修复报告》提交信息处复测。",
    )
    add_issue_card(
        doc, "P18", "主机漏扫 22 端口 OpenSSH 8.9p1 版本号误报、DH 算法与 ICMP 时间戳", "高", "主机漏扫",
        "主机漏扫报告（172.16.0.167）共报 39 项（严重 2、高危 5、中危 16、低危 13、信息 3），其中 38 项全部集中在 22 端口 OpenSSH + 1 项 ICMP 时间戳（弱口令为 0 个，3000 端口主机层 0 漏洞）：\n• CVE-2002-20001（Diffie-Hellman 密钥交换原理扫描）\n• CVE-1999-0524（ICMP 时间戳检测原理扫描）\n• 34 项按版本号 8.9p1 < 10.6 判定的 OpenSSH CVE。",
        "1) 默认 sshd KexAlgorithms 包含 diffie-hellman-group*，内核默认响应 ICMP Type 13 时间戳探测；\n2) Ubuntu 22.04 LTS 遵循上游主版本号冻结（8.9p1）+ 向后移植（backport）安全补丁机制，当前 openssh-server 1:8.9p1-3ubuntu0.18 已是官方源最新版本，但主机漏扫器仅按 Banner 字符串判定版本导致误报。",
        "1) 在 /etc/ssh/sshd_config.d/99-lab-hardening.conf 中将 KexAlgorithms 收敛为仅保留椭圆曲线算法（curve25519-sha256、ecdh-sha2-nistp256/384/521），彻底移除 diffie-hellman-*；\n2) 新增持久化服务 /etc/systemd/system/lab-icmp-hardening.service，通过 iptables 丢弃入站 ICMP Type 13 与出站 Type 14；\n3) 逐条核对 /usr/share/doc/openssh-server/changelog.Debian.gz，在提交的《漏洞修复报告》中出具官方补丁核验清单（28 项含 CVE-2024-6387 已确认打补丁，5 项 2023 CVE 为客户端侧漏洞或已启用 kex-strict 缓解，1 项最新 CVE-2026-123158 待 Ubuntu 官方出包即升；并备好 22 端口防火墙白名单收敛预案）。",
        "sshd -T 与 iptables -S 确认两项原理扫描漏洞已根治；Windows SSH 登录复测正常。",
    )
    add_issue_card(
        doc, "P20", "域名上线后登录报 500: Internal Error（刷新几次恢复）与全组共享限流桶（R-01）", "高", "域名上线",
        "通过正式域名 https://mind.nwafu.edu.cn 完成 2FA 登录后，浏览器首屏直接显示“500: Internal Error”，连续刷新 2～3 次后页面恢复正常。核查 Nginx 原始日志发现当日已累计产生 256 次 HTTP 429 拦截：\n   limiting connections by zone \"conn_per_ip\", client: 172.27.0.4, request: \"GET /_app/immutable/chunks/*.js HTTP/1.1\" 429",
        "双重叠加原因：\n1) 学校统一反代采用两跳架构（外层 210.27.83.101 → 内层 172.27.0.4 → 本机 3000），由于尚未配置真实客户端 IP 提取，全校所有师生与代理并发连接全部落入同一个 172.27.0.4 的限流桶；\n2) Open WebUI 的 SvelteKit 前端在首次登录冷缓存加载时会通过 HTTP/2 并发请求 60～90 个 /_app/immutable/chunks/*.js 静态模块，远超原 limit_conn conn_per_ip 30 阈值；大量 JS 分块收到 429 后 SvelteKit 渲染兜底报错 500: Internal Error，刷新几次把已成功的模块陆续写入浏览器本地缓存后并发数低于 30 才侥幸恢复。",
        "修改 ~/lab-ai/nginx/default.conf（原文件备份为 default.conf.bak.pre-r01）：\n1) 启用 Nginx 内置 ngx_http_realip_module，配置两跳校方反代信任网段与递归还原：\n   set_real_ip_from 127.0.0.1/32; set_real_ip_from ::1/128;\n   set_real_ip_from 172.27.0.0/24; set_real_ip_from 210.27.83.0/24;\n   real_ip_header X-Forwarded-For; real_ip_recursive on;\n2) 将 geo 校验变量改为 $realip_remote_addr（真实 TCP 对端 IP），防止 realip 改写 $remote_addr 后失效，同时继续拒绝非信任来源伪造 XFF/Proto；向 auth-gateway 与 open-webui 统一传递已清洗的 $remote_addr；\n3) 将基于真实客户端 IP 的并发连接上限由 30 提升至 limit_conn conn_per_ip 120；\n4) 新增含耗时字段（rt=$request_time urt=$upstream_response_time）的 mind_timed 访问日志格式便于后续排障。",
        "nginx -t 并热重载成功；实测验证：\n• 两跳 XFF \"61.150.47.52, 210.27.83.101\" 精准提取真实 IP 61.150.47.52 并自动下发 HSTS 与 Secure Cookie；\n• 客户端伪造 \"9.9.9.9, 10.131.33.189, 210.27.83.101\" 自动忽略 9.9.9.9 锁定 10.131.33.189；\n• 非信任直连源伪造 XFF/Proto 仍完全被忽略；\n• 单真实 IP 60 并发压力测试 60/60 全部返回 200 OK，0 次 429。",
    )
    add_issue_card(
        doc, "P21", "域名下提问思考仅 4 秒却长时间卡顿无流式输出（学校反代不支持 WebSocket）", "高", "域名上线",
        "2026-12-18 18:41 老师经 https://mind.nwafu.edu.cn 提问“西北农林科技大学刘斌”，前台页面长时间转圈无反应、体感极慢；事后在历史记录中却看到 DeepSeek 实际仅思考了 4 秒。核查 Nginx 与 Open WebUI 日志发现 350 次 /ws/socket.io/?EIO=4&transport=websocket 请求 100% 返回 HTTP 400：\n   {\"detail\":\"Invalid WebSocket upgrade request\"}",
        "1) 查阅 webui.db 的 chat_message 精确时间戳证实：DeepSeek-Flash 于 18:41:17.64 开始、18:41:23.58 即已生成完整回答（全程仅 5.94 秒，思考 4 秒 + 输出 2 秒）；\n2) 学校反代网关 proxy-app-03.nwafu.edu.cn（172.27.0.4）在转发回源时剥离了 Upgrade: websocket / Connection: upgrade 请求头（对比此前直连 localhost:3000 隧道可正常返回 101 Switching Protocols）；\n3) Open WebUI v0.14.0 默认 ENABLE_WEBSOCKET_SUPPORT=True 时，前后端均强制只走 transports=['websocket'] 且拒绝 polling（报 400 Invalid transport），导致实时流式推送通道完全中断，浏览器在模型思考和生成期间收不到任何逐字推送，只能干等后台后续任务全部跑完甚至刷新页面后才看到整段答案。",
        "在 ~/lab-ai/docker-compose.yml（原文件备份为 docker-compose.yml.bak.pre-ws）的 open-webui 环境变量中显式追加：\n   - ENABLE_WEBSOCKET_SUPPORT=false\n执行 docker compose up -d open-webui 重建容器并重载 nginx。开启后 Open WebUI 后端 Socket.IO 自动切换为 transports=['polling'], allow_upgrades=False，前端自动读取 /api/config 中 enable_websocket=false 启用纯 HTTP 长轮询推送，完全兼容不支持 WebSocket 升级的学校统一反代网关。",
        "验证 /api/config 返回 enable_websocket=False；GET /ws/socket.io/?EIO=4&transport=polling 返回 200 OK 及有效 Socket.IO sid（upgrades: []）；全部 7 容器保持 Up (healthy)，RTX 4090 稳守 150.00 W。",
    )
    add_issue_card(
        doc, "P22", "HTTP 长轮询流式对话触发学校网关 300 秒防 CC 熔断导致全站间歇性 504", "严重", "域名上线",
        "2026-12-20 19:08 左右师弟在测试「科研助手」对话时，老师同时打开网站显示“504 Gateway Time-out”无法进入，随后师弟刷新页面也报 504，过几分钟再刷新又恢复正常。核查 167 服务器负载仅 0.17、Nginx 自身 0 次 504，但时间线日志精准抓到：\n   *** TRAFFIC GAP OF 300s: 11:08:02 -> 11:13:02 UTC ***（北京时间 19:08:02～19:13:02 整整 300 秒内学校反代 172.27.0.4 未向 167 转发任何请求！）",
        "在 P21 启用 ENABLE_WEBSOCKET_SUPPORT=false 切为 Socket.IO HTTP 长轮询后，Open WebUI 默认 CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=1（每生成 1 个 token 就立即触发 1 次推送）：\n1) 本地 qwen2.5:14b 推理速度达 43 tok/s，师弟同时开了 3 个浏览器标签页，导致 19:07:56～19:07:58 短短 2.4 秒内向同一个接口 GET /ws/socket.io/?EIO=4&transport=polling 连续打出了 220+ 次请求（瞬时峰值 ~90～130 req/s）；\n2) 该高频同 URL 请求风暴触发了学校前端反代网关 / WAF 的防 CC 保护规则，在 19:08:02 直接对回源/访问触发整整 300 秒（5 分钟）熔断封禁，期间老师与师弟均收到学校网关返回的 504；19:13:02 满 300 秒后自动解封恢复；\n3) 此外多标签冷加载还轻微触发了 6 次本机 Nginx limit_conn conn_per_ip 120。",
        "1) 在 ~/lab-ai/docker-compose.yml 的 open-webui 环境变量中追加批量聚合推送参数：\n   - CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=25\n   由 Open WebUI middleware.py 原生将每 25 个流式 token（涵盖正文与思考过程，结束时自动 flush 尾包不丢字）合并为 1 次 Socket.IO 推送，把单标签 HTTP 轮询频率从 43～60 req/s 直降 25 倍至约 1.7～2.4 req/s（约每 0.4～0.5 秒平滑刷出一小段文字），彻底规避学校网关防 CC 阈值；\n2) 将 ~/lab-ai/nginx/default.conf 单真实 IP 并发上限由 limit_conn conn_per_ip 120 放宽至 300 并热重载，彻底消除多标签冷加载偶发 429；\n3) 长期最优建议：如后续联系信息处放开校外访问时，可顺带申请在 proxy-app-03 为 mind.nwafu.edu.cn 开启 WebSocket 透传（Upgrade/Connection），届时切回 ENABLE_WEBSOCKET_SUPPORT=true 即可零轮询请求。",
        "重建 open-webui 并热重载 nginx 后验证：ENABLE_WEBSOCKET_SUPPORT=false 与 CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=25 均已生效，7/7 容器 Up (healthy)，qwen2.5:14b 与 bge-m3 保持 100% GPU / Forever，经 https://mind.nwafu.edu.cn/_gateway/login 实测 0.31s 返回 HTTP 200。",
    )
    add_issue_card(
        doc, "P23", "MacBook Safari 登录后仍报 500（Docker 单文件挂载 Inode 失效 + 静态 JS/CSS 187 并发触发 429）", "高", "域名上线",
        "2026-12-20 19:25 老师在 MacBook Safari（10.115.235.136）通过密码与数盾 OTP 2FA 登录 https://mind.nwafu.edu.cn 后，页面仍弹出“500: Internal Error”，连续多次普通刷新（19:25:48～19:25:54）均持续报 500。排查发现 auth-gateway 与 open-webui 全程 0 次 500，但 Nginx 在 11:25:42 UTC 一秒内产生了 16 条 429 报错：\n   limiting connections by zone \"conn_per_ip\", client: 10.115.235.136, request: \"GET /_app/immutable/chunks/CGlShfa4.js HTTP/1.1\" 429",
        "三层根因叠加：\n1) Docker 单文件挂载 Inode 失效陷阱（直接诱因）：docker-compose.yml 原采用单文件绑定挂载 ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro；在 P22 宿主机重写 default.conf 调大 limit_conn 至 300 时生成了新 Inode（17863245），但运行中 nginx 容器仍钉在 12 月 18 日旧 Inode（17863131），导致 nginx -s reload 静默重载了旧的 limit_conn conn_per_ip 120 配置；\n2) 前端冷启动并发过高（架构缺陷）：MacBook Safari 通过 HTTP/2 首次进入 Open WebUI 时，1 秒内瞬间并发发起了 187 个 /_app/immutable/chunks/*.js 与 .css 静态资源请求，直接撞破 120 阈值导致 16 个核心 JS/CSS 模块被拒（429）；即使调到 300，若同实验室多人共用同一 Wi-Fi NAT IP 同时冷加载仍可能撞线；\n3) Safari 缓存了失败的 ES 模块：后续普通刷新时 Safari 仅重拉了 3 个 CSS 文件而未重拉已失败的 13 个 JS 模块，导致 SvelteKit 路由挂载持续抛出 500: Internal Error。",
        "1) 彻底免除静态前端资源的 limit_conn 限流（同时不降低任何安全性）：修改 ~/lab-ai/nginx/default.conf（备份为 default.conf.bak.pre-static-fix），移除 server {} 层全局 limit_conn，改为精细化按路由限流：\n   • 新增 location ~ ^/(_app|static|assets)/：保留 auth_request /_gateway/verify 强制鉴权、完整安全头与 CSP、proxy_buffering on，完全不施加 limit_conn，彻底杜绝任何浏览器冷加载或同 NAT 多人访问触发静态分块 429；\n   • 内部子请求 location = /_gateway/verify 不再继承 limit_conn；\n   • 敏感与动态路由保持严格防爆破与防 DoS：/_gateway/register（limit_req + limit_conn 20）、/_gateway/(login|totp|password)（limit_req + limit_conn 30）、/_gateway/（limit_conn 60）、动态 location /（limit_conn 300）。\n2) 根治 Docker 单文件挂载 Inode 失步：修改 docker-compose.yml（备份为 docker-compose.yml.bak.pre-nginx-dir），将 nginx 卷挂载改为目录挂载 ./nginx:/etc/nginx/conf.d:ro（仅加载 *.conf，自动忽略 .bak 备份），并执行 docker compose up -d --force-recreate nginx。\n3) 客户端清缓存指引：通知已命中过旧 429 的 Safari 用户按 Option+Command+R 强制清缓存刷新（或开无痕窗口），即可立即秒开。",
        "验证结果：\n• stat 核验宿主机与容器内 /etc/nginx/conf.d/default.conf Inode 完全一致（均为 17863245），nginx -T 确认新分路由配置生效；\n• 250 并发压测 /_app/version.json 仅耗时 0.32s 全部完成，429=0、500=0，且未登录请求 250/250 被 auth_request 精准拦截返回 401；\n• 登录口防爆破复测（45 并发打 /_gateway/login）返回 30×200 + 15×429，安全防护零回退；\n• 全部 7/7 容器 Up (healthy)，https://mind.nwafu.edu.cn/_gateway/login 正常返回 200（含 CSP + HSTS）。",
    )
    add_issue_card(
        doc, "P26", "iPhone Safari 主屏幕 PWA 反复纯白屏且连带浏览器打不开（校方防 CC ~175 突发封禁）", "高", "移动端 PWA",
        "2026-12-24 下午在 iPhone Safari 登录 https://mind.nwafu.edu.cn 并“添加到主屏幕”生成 PWA 后，点开桌面图标始终停在纯白页面无任何内容，紧接着切回 Safari 浏览器也打不开网站（但服务器 172.16.0.167 8/8 容器全程 healthy，其他终端访问全部 200 OK）。比对 Nginx 原始日志抓到两部外网手机一模一样的截断时间线：\n• 华为手机（36.45.51.79）：11:50:39～40 首次冷加载 2 秒发 177 次请求 → 随后整整 5 分 12 秒无任何包到达服务器 → 11:55:52 刷新仅补拉 18 次即成功进入；\n• iPhone（113.201.75.1）：14:42、14:47、14:57、15:16 共 4 次开 PWA 均完整下载 172 个 /_app/immutable/*（200 OK）后在 GET /api/config 前瞬间中断，每次中断后至少 5 分钟无包到达。",
        "1) 校方外层反代网关（proxy-app-03）对单 IP 设有约 175 次突发请求的防 CC 规则，命中即临时封禁该 IP 整整 5 分钟；\n2) Open WebUI 初次无缓存冷加载会一口气并发拉取 172 个 /_app/immutable/* 静态 JS/CSS 模块，刚拉完最后几个文件刚好撞破 ~175 红线，紧随其后的 /api/config 被校方网关掐断，导致根组件永远无法移除纯白遮罩 #splash-screen，同时同一手机 IP 下的 Safari 浏览器也被连带封禁 5 分钟；\n3) iOS 主屏幕 PWA 拥有独立沙盒缓存，每次白屏后若删除桌面图标重加会把刚下好的 172 个 immutable JS 缓存全部清空，陷入“冷拉 172 文件 → 撞防 CC 封 5 分钟白屏 → 删图标清缓存 → 再次撞线”的死循环。",
        "1) 客户端立即可用解法（已实测验证）：添加到主屏幕并首次打开登录，若遇白屏【切勿删除桌面图标】，直接划掉后台 PWA 卡片，手机开关一次飞行模式（换 5G IP）或静候 5 分钟，再点开同一个桌面图标即可秒进；此后 172 个文件命中 1 年 immutable 本地缓存，1 年内再也不会触发防 CC。\n2) 源头根治方案：已向学校信息化管理处申请对 mind.nwafu.edu.cn 的 /_app/immutable/ 静态资源豁免防 CC（或将单 IP 突发阈值调高至 400～500 次/10 秒）。",
        "实测验证：iPhone 保留桌面 PWA 图标不删，刷新 IP 后二次打开主屏幕图标立即秒进主界面，与原生 App 体验一致。",
    )

    # Chapter 6: Daily Ops Quick Reference
    add_h1(doc, "第六章：日常运维速查与域名上线收尾清单")
    add_h2(doc, "6.1 常用状态检查与排障命令（SSH 登录 172.16.0.167 后执行）")
    add_code_block(
        doc,
        """# 1. 查看 7 个容器健康状态与端口暴露（正常应全部显示 healthy，仅 nginx 暴露 3000）
docker ps --format "table {{.Names}}\\t{{.Status}}\\t{{.Ports}}"

# 2. 检查显卡功耗墙（必须为 150.00 W）与显存模型加载（必须为 100% GPU）
nvidia-smi
docker exec ollama ollama ps
docker exec ollama nvidia-smi

# 3. 实时查看关键服务日志（按 Ctrl+C 退出；nginx 已内置 rt=总耗时 / urt=后端耗时）
docker logs -f --tail 100 nginx          # 看状态码、真实 IP 与 rt/urt 耗时（有无 400/429/500）
docker logs -f --tail 100 open-webui     # 看 /api/chat/completions 与 Socket.IO 通道状态
docker logs -f --tail 100 ollama         # 看本地模型加载与推理耗时
docker logs -f --tail 100 searxng        # 看联网搜索耗时与外网引擎返回
docker logs -f --tail 100 auth-gateway   # 看登录/2FA/JSON 审计日志

# 4. 重要演示前 5 分钟预热主力模型进 4090 显存（保证秒回）
docker exec ollama ollama run qwen2.5:14b "你好" --keepalive 60m""",
    )

    add_h2(doc, "6.2 域名 https://mind.nwafu.edu.cn 上线收尾状态")
    add_para(
        doc,
        "1) [已完成] 学校反代真实 IP、防误限流与静态资源免限流（R-01 + P20～P23）：已在 nginx/default.conf 信任两跳校方反代网段（172.27.0.0/24、210.27.83.0/24）按真实客户端 IP 限流，并将静态资源 /_app/、/static/、/assets/ 从 limit_conn 中豁免（保留 auth_request 鉴权）、Nginx 改为目录挂载杜绝 Inode 失步；同时启用 ENABLE_WEBSOCKET_SUPPORT=false + CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=25 兼容学校反代与防 CC 规则。\n"
        "2) [待信息处结单后执行] 锁定生产 HTTPS Cookie（COOKIE_SECURE_MODE=always）并禁用/删除复测账号 audit_test@nwafu.local；如需校外免 VPN 直接访问，需由管理员刘斌老师向信息处申请在 proxy-app-03 放开校外访问白名单。",
    )

    p_end = doc.add_paragraph()
    p_end.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_end.paragraph_format.space_before = Pt(14)
    style_run(p_end.add_run("归档日期：2026 年 12 月 24 日  |  状态：mind.nwafu.edu.cn 外网正式上线，全栈 8 容器健康运行（已归档 P01～P26）"), size=9.2, color=(100, 116, 139))

    doc.save(OUT_PATH)
    print(f"Generated DOCX: {OUT_PATH} ({os.path.getsize(OUT_PATH)} bytes)")


if __name__ == "__main__":
    main()
