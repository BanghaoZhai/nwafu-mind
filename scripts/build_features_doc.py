#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates 科研助手_不同功能的实现.docx in C:\\Users\\bhz\\Desktop\\知识库软件调研,
documenting the architecture and implementation of all implemented features (F01-F12).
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
OUT_PATH = os.path.join(TARGET_DIR, "科研助手_不同功能的实现.docx")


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


def add_feature_card(doc, fid, title, components, goal, flow, config_impl, usage_notes):
    add_h2(doc, f"{fid}  {title}")
    add_styled_table(
        doc,
        ["设计维度", "实现说明"],
        [
            ["涉及组件 / 文件", components],
            ["功能目标", goal],
            ["核心实现原理与链路", flow],
            ["关键配置与代码要点", config_impl],
            ["使用方式与边界说明", usage_notes],
        ],
        col_widths_cm=[3.4, 13.6],
    )


def main():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.9)
        sec.bottom_margin = Cm(1.9)
        sec.left_margin = Cm(2.0)
        sec.right_margin = Cm(2.0)

    # Header
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_after = Pt(4)
    style_run(p_org.add_run("西北农林科技大学 · 课题组 AI 科研知识库"), size=13, bold=True, color=(30, 64, 128))

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(6)
    style_run(p_title.add_run("「科研助手」（mind.nwafu.edu.cn）\n不同功能的实现方式"), size=17, bold=True, color=(15, 23, 42))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(12)
    style_run(
        p_sub.add_run("文档定位：专项记录各项业务与安全功能的设计原理与技术实现（持续扩充）  |  当前更新：2026 年 12 月 25 日"),
        size=9.5,
        color=(100, 116, 139),
    )

    # Overview table
    add_h1(doc, "一、已实现功能清单总览（F01～F12）")
    add_styled_table(
        doc,
        ["编号", "功能模块", "核心技术栈", "当前状态"],
        [
            ["F01", "本地大模型推理与显卡稳态运行", "Ollama + RTX 4090 (150W) + cgroupfs", "已上线"],
            ["F02", "多模态文档与科研图片智能分流解析", "doc-router + Apache Tika 3.4 + qwen2.5vl:7b", "已上线"],
            ["F03", "音频与视频本地语音转写入库", "Open WebUI Faster-Whisper + hf-mirror", "已上线"],
            ["F04", "中文/跨语言向量化与知识库 RAG 检索", "Ollama bge-m3 + Open WebUI RAG", "已上线"],
            ["F05", "免费零 API Key 本地联网搜索", "SearXNG（360搜索 XPath / Crossref / arXiv / PubMed / GitHub）", "已上线"],
            ["F06", "外部商业大模型 API 双轨灵活接入", "Open WebUI OpenAI 兼容连接开关", "已上线"],
            ["F07", "前置零侵入安全登录、强密码与可开关数盾 OTP 2FA 网关", "Nginx realip + auth_request + FastAPI auth-gateway v2.1 + HTTP 长轮询", "已上线 (V2.1)"],
            ["F08", "模型最小权限授权、四层网络隔离与容器加固", "Open WebUI AccessGrants + Docker 隔离网 + Digest 锁定", "已上线 (V2.0)"],
            ["F09", "本地主力模型开机自动预热与显存永久常驻", "OLLAMA_KEEP_ALIVE=-1 + systemd 开机预热 & 30 分钟自愈定时器", "已上线"],
            ["F10", "统一本地模型入口、幕后多模态识图与图片版 PPT / 扫描 PDF 融合流水线", "Open WebUI Filter (vision_bridge_14b) + doc-router v2.0 + Ollama q8_0 三模型显存同驻", "已上线"],
            ["F11", "群晖 NAS 只读双通道接入与网页选文件/整文件夹一键导入知识库", "自研 nas-bridge v1.0.1（FastAPI + SQLite + 流式 5 GB 传输）+ Nginx /_nas/ 鉴权代理", "已上线"],
            ["F12", "20TB 独立数据盘初始化挂载与全栈持久化存储平滑迁移", "GPT + ext4 (-m 1) + /etc/fstab UUID 挂载 (/data/lab-ai) + rsync 两段式零损迁移", "已上线"],
        ],
        col_widths_cm=[1.5, 5.5, 7.3, 2.7],
    )

    # Detailed Feature Cards
    add_h1(doc, "二、各项核心功能实现详解")

    add_feature_card(
        doc,
        "F01",
        "本地大模型推理与显卡稳态运行",
        "ollama 容器（v0.40.22）；宿主机 /etc/systemd/system/nvidia-lab-tuning.service；/etc/docker/daemon.json",
        "在课题组内网离线运行大语言模型与视觉模型，兼顾科研问答质量、高响应速度与 Dell T7910 硬件长期零重启稳定运行。",
        "1) 三模型角色分工：\n   • qwen2.5:14b（约 15 GB 显存，32K 上下文）：日常主力科研问答、论文润色、代码与知识库 RAG 综合回答；\n   • qwen2.5vl:7b（视觉多模态）：配合 doc-router 识别科研图表、公式与实验装置照片，也可用于多模态对话；\n   • bge-m3:latest（约 689 MB 显存）：专用于知识库切片向量嵌入（不用于直接对话）。\n2) 显存永久常驻机制：设置 OLLAMA_KEEP_ALIVE=-1 与 OLLAMA_MAX_LOADED_MODELS=3，配合 F09 开机自动预热，彻底消除机械 RAID 盘冷加载等待。\n3) 硬件与过夜稳定性保障：systemd 开机服务在 Docker 启动前将 4090 锁在持久模式 + Default 计算模式 + 150W 功耗墙；Docker 采用 native.cgroupdriver=cgroupfs，彻底免疫系统过夜自动更新触发的 GPU 掉卡。",
        "• docker-compose.yml（ollama）：OLLAMA_KEEP_ALIVE=-1、OLLAMA_MAX_LOADED_MODELS=3、deploy GPU reservation；\n• /etc/systemd/system/nvidia-lab-tuning.service：nvidia-smi -pm 1 / -c DEFAULT / -pl 150；\n• /etc/docker/daemon.json：\"exec-opts\": [\"native.cgroupdriver=cgroupfs\"]。",
        "日常问答直接选「Qwen2.5 14B（本地）」（已按 F10 统一合并多模态识图、图片版 PPT 与扫描 PDF 能力，后台自动协同 qwen2.5vl:7b 与 bge-m3，前端已隐藏辅助模型免切换）。",
    )

    add_feature_card(
        doc,
        "F02",
        "多模态文档与科研图片智能分流解析",
        "doc-router（自研 FastAPI 服务 ~/lab-ai/doc-router/router.py）；tika（Apache Tika 3.4.0.0）；ollama（qwen2.5vl:7b）；open-webui",
        "解决单一解析器无法兼顾“常规 Office/PDF 文档高保真抽字”与“科研图片/曲线/公式深度语义理解”的痛点，实现上传即自动路由解析。",
        "用户上传文件 → Open WebUI 异步调用外部加载器 PUT http://doc-router:8000/process（携带 Bearer 密钥、Content-Type 与 URL 编码的 X-Filename）：\n• 【图片分支】若 MIME 为 image/* 或后缀属于 .png/.jpg/.jpeg/.webp/.bmp/.gif → Base64 编码后调用本地 ollama/v1/chat/completions（qwen2.5vl:7b），使用科研知识库专用 Prompt 提取中英文文字、表格、LaTeX 公式、实验曲线趋势与架构关系；\n• 【文档分支】其他文档（.pdf/.docx/.pptx/.xlsx/.txt/.md 等）→ 转发至本地 Apache Tika（PUT http://tika:9998/tika），带 Accept: text/plain; charset=utf-8 并强制以 UTF-8 解码原始字节流，彻底杜绝中文乱码。\n最终统一封装为 {\"page_content\": text, \"metadata\": {\"source\": filename}} 返回给 Open WebUI 切片入库。",
        "• open-webui：CONTENT_EXTRACTION_ENGINE=external、EXTERNAL_DOCUMENT_LOADER_URL=http://doc-router:8000、EXTERNAL_DOCUMENT_LOADER_API_KEY=${ROUTER_API_KEY}；\n• doc-router：fail-closed 校验 32 字节强随机 ROUTER_API_KEY（hmac.compare_digest）、流式校验请求体上限 5 GB（超限返 413）、独立镜像锁定依赖版本；Tika 堆内存配置为 -Xmx8g。",
        "• 权限加密 PDF（打开不需密码、仅禁复制/打印）：Tika 可直接提取文本并向量化；\n• 带打开密码的加密 PDF：当前无法直接解密解析，待与老师确认是否启用自动解密扩展（见文末预留区）。",
    )

    add_feature_card(
        doc,
        "F03",
        "音频与视频本地语音转文字入库",
        "open-webui 内置 Faster-Whisper 引擎；HF_ENDPOINT 国内镜像配置",
        "支持课题组上传组会录音、讲座音频及 .mp4 实验/汇报视频，全离线自动转写为文字并沉淀至知识库检索。",
        "上传音视频文件 → Open WebUI 命中 AUDIO_STT_SUPPORTED_CONTENT_TYPES（audio/*,video/*）→ 跳过文本提取器，直接调用本地 Faster-Whisper（依托容器 GPU/CPU）完成语音识别转写 → 输出文本参与切片与 bge-m3 向量化。",
        "• docker-compose.yml 与 webui.db：AUDIO_STT_ENGINE=（空值代表本地 Whisper）、AUDIO_STT_SUPPORTED_CONTENT_TYPES=audio/*,video/*、HF_ENDPOINT=https://hf-mirror.com。",
        "100% 本地转写不上传任何外部语音云；支持常见 .mp3/.wav/.m4a/.mp4/.webm 格式（单文件上限已统一放宽至 5 GB，大视频推荐经群晖 /_nas/ 后台流式导入绕开校方外层反代限制）。",
    )

    add_feature_card(
        doc,
        "F04",
        "中文/跨语言向量化与课题组知识库 RAG 检索",
        "open-webui RAG 模块；ollama（bge-m3:latest）",
        "将课题组沉淀的论文、实验记录、PPT、图表说明与音视频转写稿构建为可语义检索的私有知识库，回答时自动引用原始资料。",
        "文件经 F02/F03 解析出纯文本后 → Open WebUI 自动切分为语义块 → 批量调用本地 Ollama 的 bge-m3 模型生成高维向量 → 存入 ~/lab-ai/owui-data 持久化向量库；提问时用户通过“#”引用知识库或直接上传附件，系统用 bge-m3 对问题编码召回相关片段，拼入上下文交由 qwen2.5:14b 综合生成带引用的中文回答。",
        "• docker-compose.yml 与 webui.db：RAG_EMBEDDING_ENGINE=ollama、RAG_EMBEDDING_MODEL=bge-m3；\n• 数据持久化挂载：./owui-data:/app/backend/data。",
        "bge-m3 同时支持中文、英文及中英混合跨语言召回（例如用中文提问直接检索英文 PDF 论文段落），数据全程留在课题组服务器本地。",
    )

    add_feature_card(
        doc,
        "F05",
        "免费零 API Key 本地联网搜索",
        "searxng 容器（2024.11.26）；~/lab-ai/searxng/settings.yml；open-webui",
        "在不购买商业搜索 API 的前提下，让本地大模型按需联网获取最新新闻、公开技术资料与学术论文（arXiv/PubMed/GitHub）。",
        "用户在聊天框下方主动点亮「联网搜索」开关并提问 → Open WebUI 请求内网 http://searxng:8080/search?q=<query>&format=json → SearXNG 并发聚合国内直连可达的 5 个搜索引擎结果并返回前 5 条摘要与链接 → Open WebUI 抓取网页正文并交给本地 qwen2.5:14b 综合回答、附带参考链接。",
        "• searxng/settings.yml：屏蔽 Google/DuckDuckGo 及触发中文软反爬蜜罐的 Bing，改用 SearXNG 内置 xpath 引擎直连 360 搜索（www.so.com，取真实 @data-mdurl 原始链接，weight 2.0，default_lang: zh-CN），配合 crossref（0.8）、arxiv（0.6）、pubmed、github，超时 6s，开启 json 输出与 64 位随机 secret_key；\n• open-webui：ENABLE_RAG_WEB_SEARCH=True、RAG_WEB_SEARCH_ENGINE=searxng、SEARXNG_QUERY_URL=http://searxng:8080/search?q=<query>、RAG_WEB_SEARCH_RESULT_COUNT=5。",
        "默认关闭（日常分析课题组涉密文档时保持关闭，100% 纯离线）；仅在需要查公开新资讯或前沿论文时点亮开关，避免将涉密内容写入检索词。",
    )

    add_feature_card(
        doc,
        "F06",
        "外部商业大模型 API 双轨灵活接入",
        "open-webui（ENABLE_OPENAI_API=True 与管理面板外部连接）",
        "允许课题组按需挂载 DeepSeek 等外部 OpenAI 兼容 API，形成“涉密/内部资料走本地 4090 模型 + 公开复杂任务可选云端旗舰模型”的双轨能力。",
        "开启 Open WebUI 的 OpenAI 协议兼容层后，管理员可在 Web 界面「管理员面板 → 设置 → 外部连接」中随时填入第三方 API Base URL（如 https://api.deepseek.com/v1）和 API Key，无需改代码或重启容器即可刷新出云端模型列表；且因关闭了 BYPASS_MODEL_ACCESS_CONTROL，管理员还可精确控制哪些成员可使用付费外部模型。",
        "• docker-compose.yml：ENABLE_OPENAI_API=True；\n• open-webui 接入 egress-net 允许对外发起 HTTPS API 请求（其余后端 AI 容器均隔离在纯内网 ai-net）。",
        "未填写外部 API Key 时完全不影响本地模型使用；填写后可按模型粒度配置用户访问权限防止费用滥用。",
    )

    add_feature_card(
        doc,
        "F07",
        "前置零侵入安全登录、强密码与数盾 OTP 2FA 网关",
        "nginx（~/lab-ai/nginx/default.conf）；auth-gateway（~/lab-ai/auth-gateway/app.py、static/app.css、static/app.js）；~/lab-ai/auth-data/auth.db",
        "满足学校信息化管理处针对校外可访问系统的强制安全合规要求，同时零侵入保护 Open WebUI 既有知识库数据与前端路由。",
        "1) 全局防绕过入口：仅 nginx 暴露 3000 端口，open-webui 回收至纯内网 8080 且关闭原生登录/注册表单；除 /_gateway/ 路径外，所有请求经 auth_request /_gateway/verify 鉴权，失败时浏览器相对跳转 302 /_gateway/login、API 返回 401；鉴权通过后 Nginx 强覆写 X-User-Email / X-User-Name（URL 编码中文名）并清空全部伪造头。\n2) 多重认证流程：图形验证码（Pillow 离线生成、单次有效）+ 签名 CSRF Token + Argon2id 强密码校验 → 签发 5 分钟临时令牌 → 强制 RFC 6238 TOTP 动态口令校验（发行方 NWAFU-Mind，未绑定用户自动展示二维码，已绑定用户校验 6 位码并记录 last_totp_step 防重放）→ 联动 Open WebUI 内部 /api/v1/auths/signin 签发会话 token。\n3) 全套合规与审计：5 条强密码前后端双重校验；改密强制校验 TOTP；注册限定 @nwafu.edu.cn 与单 IP 每日 5 次且默认待审核（管理员在 /_gateway/admin 审批、建号、重置密码/2FA、查看日志）；(IP+账号) 组合锁定 + 渐进延迟防爆破防定向 DoS；登录/注册统一响应防账号枚举；SQLite audit_logs + stdout JSON 审计日志；拦截 POST /api/v1/auths/signout 同步销毁网关与 Open WebUI 双端会话防自动重登。",
        "• 网关前缀严格使用 /_gateway/（避开 Open WebUI /auth）；\n• 样式/脚本全外置至 /_gateway/static/ 配合无 unsafe-inline 严格 CSP；\n• 补齐 X-Download-Options、X-Permitted-Cross-Domain-Policies、X-Content-Type-Options、X-Frame-Options、Referrer-Policy、HTTPS 条件 HSTS 与 Nginx limit_req / limit_conn 120（基于 ngx_http_realip_module 递归还原两跳校方反代 172.27.0.0/24、210.27.83.0/24 后的真实客户端 IP）；\n• 双协议与反代流式兼容：absolute_redirect off + 相对跳转 + COOKIE_SECURE_MODE + open-webui 启用 ENABLE_WEBSOCKET_SUPPORT=false（自动改用 Socket.IO HTTP 长轮询，兼容不透传 WebSocket 的学校统一反代网关）；\n• TOTP 2FA 总开关（v2.1.0 新增）：通过环境变量 REQUIRE_TOTP 控制（代码默认 true 保持合规优先）；设为 false 时登录、改密、会话校验与管理后台自动跳过数盾 OTP 步骤（仍完整保留强密码、图形验证码、CSRF、防爆破锁定、@nwafu.edu.cn 校内域限制与管理员审批），且数据库 auth.db 中全部既有用户的 32 位 Base32 密钥与绑定状态完整保留，随时改回 REQUIRE_TOTP=true 并重建 auth-gateway 即可秒级恢复强制 2FA。",
        "• 登录入口：/_gateway/login\n• 注册入口：/_gateway/register\n• 改密入口：/_gateway/password\n• 管理员后台：/_gateway/admin（仅网关管理员可进，含用户审批、重置密码/2FA、解封、审计日志及当前 REQUIRE_TOTP 开关状态提示）\n• 【2FA 一键开关方法】：在服务器 ~/lab-ai/.env 中修改 REQUIRE_TOTP=false（关闭数盾 2FA）或 REQUIRE_TOTP=true（恢复强制数盾 2FA），执行 docker compose up -d auth-gateway && docker exec nginx nginx -s reload 即刻生效，零数据丢失；\n• 【重要】双层管理员提权说明：Open WebUI 管理员（控制模型/知识库/界面设置）可直接在网页「管理员面板 → 用户」里点击切换；而安全网关管理员（控制 /_gateway/admin 审批与账号管理）出于防网页误提权考虑，网页后台不提供将已有普通用户改为网关管理员的按钮，须在服务器 172.16.0.167 上通过非 root 容器内命令修改 auth.db（避免宿主机 root 直接操作破坏 uid 1000 属主），命令为：\n  docker exec auth-gateway python3 -c \"import sqlite3,time; c=sqlite3.connect('/data/auth.db'); c.execute(\\\"UPDATE users SET role='admin', updated_at=? WHERE lower(email)='目标邮箱'\\\", (int(time.time()),)); c.commit()\"\n  执行后实时生效（无需重启容器或让用户重新登录）；降权只需将 role='admin' 改为 role='user'。",
    )

    add_feature_card(
        doc,
        "F08",
        "模型最小权限授权、四层网络隔离与供应链加固",
        "docker-compose.yml；webui.db（model / access_grant 表）；auth-gateway / doc-router Dockerfile 与 requirements.txt",
        "消除权限过度放宽、容器横向渗透与镜像版本漂移等供应链风险，达到高校代码审计 V2.0 生产加固基线。",
        "1) 模型最小权限：关闭 BYPASS_MODEL_ACCESS_CONTROL=false 与 ENABLE_SIGNUP=false；在 webui.db 显式注册基础本地模型（qwen2.5:14b、qwen2.5vl:7b）并在 access_grant 表授予 user:* 只读权限，确保普通成员可正常用基础模型，同时未来接入私有知识库或收费 API 模型时默认受权限保护。\n2) 四层网络隔离：拆分 edge-net（仅 nginx 对外）、auth-net（internal，连接 nginx/auth-gateway/open-webui）、ai-net（internal，连接 open-webui/ollama/tika/doc-router/searxng）、egress-net（仅 open-webui 与 searxng 出网），nginx 无法触达后端 AI 与解析容器。\n3) 供应链与运行时加固：全部 6 个基础镜像锁定不可变 @sha256 摘要；doc-router 改独立构建镜像锁定依赖版本；auth-gateway、doc-router、nginx 全面启用非 root 用户、read_only: true + tmpfs、cap_drop: [ALL]、no-new-privileges:true 及全栈 7 容器 healthcheck。",
        "• docker-compose.yml：全镜像 @sha256:... 摘要、4 个自定义 networks、cap_drop/read_only/healthcheck；\n• webui.db：model 表 + access_grant 表显式授权。",
        "后续若新增本地模型或外部 API 模型供全体成员使用，管理员在 Open WebUI「管理员面板 → 设置 → 模型」中为其勾选公开读权限或指定用户组即可。",
    )

    add_feature_card(
        doc,
        "F09",
        "本地主力模型开机自动预热、CUDA 图预编译与显存永久常驻",
        "docker-compose.yml（ollama）；宿主机 /usr/local/bin/lab-ollama-warmup.sh；/etc/systemd/system/lab-ollama-warmup.service 与 .timer",
        "彻底消除服务器重启后或隔夜闲置后首位师生提问本地大模型（qwen2.5:14b）时，因机械 RAID 盘冷读取权重（~110s）与首次 CUDA 计算图编译（~56s）导致的 2～3 分钟无响应卡顿，实现全天候 0.02 秒首字秒回。",
        "1) 永久常驻不卸载：将 ollama 容器环境变量设为 OLLAMA_KEEP_ALIVE=-1（永不超时自动卸载）与 OLLAMA_MAX_LOADED_MODELS=3（确保 qwen2.5:14b 约 15 GB + bge-m3 约 689 MB 常驻仅占 ~16.1 GB / 24 GB，仍预留 ~8 GB 空间供临时图片识别加载 qwen2.5vl:7b，且空载待机功耗仅 ~23W）。\n2) 开机后台静默全链预热（权重 + CUDA 图）：systemd 服务 lab-ollama-warmup.service 排在 docker.service 与 nvidia-lab-tuning.service 之后异步执行（不阻塞 SSH 与 Web 启动），待 ollama 容器就绪后通过容器内 Bash TCP 直接调用 Ollama HTTP API：\n   • 对 qwen2.5:14b 发送 1-token 真实预热请求（prompt=\"hi\", num_predict=1, keep_alive=-1），一步同时完成 49/49 层权重加载入显存与首次 CUDA Compute Graph 预编译（若仅发空 prompt 则会把 56s 首次图编译留给第一位用户）；\n   • 对 bge-m3:latest 发送 /api/embed 预热请求（keep_alive=-1），保障知识库检索同样秒级响应。\n3) 30 分钟幂等自愈巡检：配套 lab-ollama-warmup.timer 每 30 分钟检查一次 ollama ps；若两模型均已显示 Forever 则在 <0.8 秒内直接跳过（零开销），若因容器单独重启导致显存被清空则自动补拉回显存。",
        "• docker-compose.yml（ollama）：OLLAMA_KEEP_ALIVE=-1、OLLAMA_MAX_LOADED_MODELS=3；\n• /usr/local/bin/lab-ollama-warmup.sh：先查 ollama ps 是否已有 Forever 标记实现幂等跳过，再调用 /api/generate（num_predict=1, keep_alive=-1）与 /api/embed（keep_alive=-1）；\n• /etc/systemd/system/lab-ollama-warmup.service：After=docker.service nvidia-lab-tuning.service，Type=oneshot，TimeoutStartSec=420；\n• /etc/systemd/system/lab-ollama-warmup.timer：OnBootSec=2min、OnUnitActiveSec=30min。",
        "• 实测稳态指标：常驻后 qwen2.5:14b 显存加载耗时 1.5 ms、首字 Prefill 耗时 17～19 ms（400～788 tok/s）、生成速度 38～50 tok/s，20 字问答全程仅 0.42 秒；\n• 查看预热日志：journalctl -u lab-ollama-warmup.service -n 20；\n• 查看当前常驻状态：docker exec ollama ollama ps（正常应见 qwen2.5:14b 与 bge-m3:latest 均为 100% GPU 且 UNTIL=Forever）。",
    )

    add_feature_card(
        doc,
        "F10",
        "统一本地模型入口、幕后多模态识图与图片版 PPT / 扫描 PDF 融合流水线",
        "Open WebUI Filter（vision_bridge_14b）；doc-router v2.0.0（~/lab-ai/doc-router/router.py、requirements.txt）；docker-compose.yml（ollama q8_0 KV Cache）；/usr/local/bin/lab-ollama-warmup.sh",
        "对外仅暴露「Qwen2.5 14B（本地）」一个本地模型（隐藏 VL-7B 与 bge-m3，外部 DeepSeek 照常保留），师生在 14B 下无需来回切换模型即可直接发图片、传图片版 PPT 和扫描版 PDF，同时消除 24 GB 显存模型互踢卡顿。",
        "1) 24 GB 显存三模型同时常驻（消除切换卡顿）：\n   • 为 ollama 启用 OLLAMA_FLASH_ATTENTION=1 与 OLLAMA_KV_CACHE_TYPE=q8_0，配合后台视觉调用锁定原生 /api/chat + options.num_ctx=4096 + keep_alive=-1；\n   • 更新开机预热脚本 lab-ollama-warmup.sh 依次预热 3 个模型，实测同时常驻 RTX 4090：qwen2.5:14b（32K，12 GB）+ qwen2.5vl:7b（4K，5.3 GB）+ bge-m3（8K，689 MB），合计仅占 20.1 / 24.5 GB 显存、100% GPU、Forever，彻底杜绝识图时踢掉 14B 反复读机械盘的 1～2 分钟等待。\n2) 对话框直接发图/粘贴截图透明桥接（Open WebUI Filter）：\n   • 创建并启用过滤器 vision_bridge_14b，仅绑定至 qwen2.5:14b（不影响 DeepSeek），同时开启 qwen2.5:14b 的 vision/file_upload/web_search 能力；\n   • 当用户发图或 Ctrl+V 粘贴截图时，inlet 钩子在 Open WebUI 完成图片 base64 转换后截获图片，经 Pillow 缩放到 <=1600px、按 SHA-256 做 128 条 LRU 内存缓存（多轮追问免重复识图），静默调用常驻显存的 qwen2.5vl:7b 提取全部文字、表格、LaTeX 公式与图表结论，替换原图块后无缝送入 Qwen2.5 14B 深度推理回答，并在界面实时推送中文进度提示。\n3) 图片版 PPT 与扫描版 PDF 全栈升级（doc-router v2.0.0）：\n   • .pptx（python-pptx）：按页提取文本框、表格与演讲者备注，递归抽取页内嵌入图片，自动跳过 <150px 小图标及跨页出现 >=3 次的模板校徽/背景图（SHA-256 去重），每张核心幻灯片图送 qwen2.5vl:7b 识图（单文件上限 40 张防超时），按页码合并输出；\n   • .pdf（PyMuPDF / fitz）：逐页提取原生文字，单页文字 <40 字时自动判定为扫描/纯图页，按 150 DPI 渲染并送 qwen2.5vl:7b 逐页识图（单文件上限 30 页），文字页秒提零开销；加密 PDF 返回明确 422 提示；异常自动降级 Apache Tika。\n4) 前端极简模型列表：\n   • 将 qwen2.5:14b 改名为「Qwen2.5 14B（本地）」并保持 legacy 确定性联网模式；将 qwen2.5vl:7b 与 bge-m3:latest 设为 is_active=False 在前端下拉框完全隐藏（普通用户仅见 14B，管理员见 14B + 外部 DeepSeek）。",
        "• docker-compose.yml（ollama）：OLLAMA_FLASH_ATTENTION=1、OLLAMA_KV_CACHE_TYPE=q8_0；\n• docker-compose.yml（doc-router）：image: lab-doc-router:2.0.0、VISION_API_URL=http://ollama:11434/api/chat、VISION_NUM_CTX=4096、ROUTER_MAX_VISION_IMAGES=40、ROUTER_MAX_VISION_PAGES=30；\n• doc-router/requirements.txt：锁定 Pillow==11.3.0、python-pptx==1.0.2、PyMuPDF==1.26.7（与既有非 root/只读/cap_drop ALL/fail-closed 密钥校验保持一致）；\n• Open WebUI：函数表新增 vision_bridge_14b（is_active=True, is_global=False），绑定于 qwen2.5:14b 的 meta.filterIds。",
        "• 全链路实测耗时：14B 直接发图首次识图+分析仅 2.31 秒，多轮追问命中缓存仅 0.35 秒，纯文字快聊 0.14 秒；扫描版 PDF 单页识别 2.18 秒；2 页纯图 PPT（含忽略 80×80 小图）完整识别 20.58 秒；全测完毕 3 个模型依然稳居 100% GPU / Forever，4090 功耗稳守 112W / 150W 红线。\n• 使用方式：师生全程只选「Qwen2.5 14B（本地）」，无论发文字、贴截图、传图片版 PPT 还是扫描版 PDF（对话框或知识库均可）均一步直达，无需切换模型。",
    )

    add_feature_card(
        doc,
        "F11",
        "群晖 NAS 只读双通道接入与网页选文件/整文件夹一键导入知识库",
        "nas-bridge 容器（自研 lab-nas-bridge:1.0.0，~/lab-ai/nas-bridge/app.py、static/nas.css、static/nas.js）；~/lab-ai/nas-data/nas_sync.db；nginx（~/lab-ai/nginx/default.conf /_nas/ 路由）；docker-compose.yml；.env",
        "打通课题组群晖 NAS（Datahub-01，DS1825neo+，DSM 7.4.1，内网 172.16.0.171 / QuickConnect Datahub-01）与 167 科研助手，实现“NAS 统一存资料、科研助手直接浏览勾选单个文件或整文件夹一键导入解析入库”，免去先下载再二次上传的繁琐流程，同时严格保障 NAS 原始文件只读安全。",
        "1) 独立隔离架构与安全复用：\n   • 新增独立微服务 nas-bridge（8002/tcp 仅 Docker 内网监听，无宿主机暴露端口），跨 auth-net（对接 nginx 与 open-webui）和 egress-net（访问群晖），完全不破坏 auth-gateway 纯内网隔离与 V2.0 安全基线；\n   • Nginx 新增 location = /_nas 与 location ^~ /_nas/，复用 auth_request /_gateway/verify 统一登录与 2FA 会话，强制覆写 X-User-Email / X-User-Name / X-Auth-Role 并清空伪造头，配套严格零内联脚本 CSP 与签名 HMAC CSRF 校验。\n2) 双通道自动选路 + 代码级强制只读：\n   • SynologyReadOnlyClient 每次建链先以 1.2 秒快速探测内网直连 http://172.16.0.171:5000；若因机房交换机端口隔离超时则自动降级走群晖官方 HTTPS 443 中继 https://datahub-01.cn5.quickconnect.cn（实测 0.48s 连通）；一旦未来机房放通 167→171 内网，零配置自动升回千兆直连；\n   • 代码层硬编码白名单仅允许调用 SYNO.FileStation.List 与 SYNO.FileStation.Download，并校验共享白名单（Owner、Students、Teachers、项目组）与路径穿越拦截，物理杜绝任何写、改、删 NAS 操作。\n3) 整文件夹递归导入、保留子目录结构与增量去重：\n   • 网页端（/_nas/）支持切换/新建目标 Open WebUI 知识库、逐级浏览共享目录、关键词筛选、批量勾选文件或整文件夹一键提交后台异步导入任务，并实时轮询进度条与逐文件明细（支持中途取消）；\n   • 后台任务从 NAS 拉取字节流 → 调用 Open WebUI POST /api/v1/files/?process=true 自动触发 doc-router v2.0.0（含图片版 PPT/扫描 PDF 视觉解析）与 bge-m3 向量化 → 按需递归调用 /api/v1/knowledge/{id}/dirs/create 在知识库内 1:1 还原 NAS 多级子目录 → 绑定入库并写入 SQLite 台账（nas_sync.db，记录 kb_id + nas_path + size + mtime）；二次导入未变动文件自动跳过，页面实时标注“未导入 / 已导入 / NAS 有更新”。\n4) 默认仅管理员可见、一行切换全员可用：\n   • 鉴权同时识别网关管理员（翟邦浩）与 Open WebUI 管理员（刘斌老师），普通成员访问返回友好 403 提示；后续如需向课题组全员开放，仅需将 .env 中 NAS_ALLOW_ALL_USERS 改为 true 并重启 nas-bridge 即可。",
        "• docker-compose.yml（nas-bridge）：image: lab-nas-bridge:1.0.1（基础镜像 python@sha256 锁定），networks: [auth-net, egress-net]，volumes: [./nas-data:/data]（属主 uid 1000），read_only: true + tmpfs: [/tmp]（63 GB，流式下载落地后即删，大文件传输内存占用 <20 MB）+ cap_drop: [ALL] + no-new-privileges:true + healthcheck；\n• ~/lab-ai/.env（chmod 600）：NAS_LAN_URL、NAS_QC_URL、NAS_USER、NAS_PASS、NAS_ALLOWED_SHARES=Owner,Students,Teachers,项目组、NAS_ALLOW_ALL_USERS=false、NAS_MAX_FILE_BYTES=5368709120（5 GB）、NAS_MAX_FILES_PER_JOB=200、NAS_CSRF_SECRET；\n• 全链路 5 GB 联动：Nginx client_max_body_size 5G + client_body_timeout/proxy_read_timeout/proxy_send_timeout 1800s + proxy_request_buffering off；doc-router ROUTER_MAX_UPLOAD_BYTES=5368709120；tika JAVA_TOOL_OPTIONS=-Xmx8g；nas-bridge 流式传输 + 1800s 解析等待上限。\n• nginx/default.conf：location ^~ /_nas/ 启用 auth_request /_gateway/verify + limit_conn 60 + 严格 CSP + proxy_read_timeout 300s，@error401 增加 _nas/api 匹配返回 JSON 401。",
        "• 访问地址：登录科研助手后直接点击页面顶部蓝色快捷入口「群晖 NAS 资料导入（管理员）」或直接打开 https://mind.nwafu.edu.cn/_nas/（免二次登录），支持新建/选择知识库、勾选单个文件或整文件夹一键导入；\n• 顶部快捷入口栏：已在 Open WebUI ui.banners（lab-quick-links-v1，dismissible=false）配置全局快捷条，链接均附带 target=\"_blank\" rel=\"noopener\" data-sveltekit-reload（防止 SvelteKit SPA 路由拦截导致 404），一键直达 /_nas/、/_gateway/password 与 /_gateway/admin（横幅对全员可见，但管理入口由后台强制 403 鉴权保护）；\n• 全链路实测：整目录导入 /项目组/【1】肉牛项目/4.项目材料/个人任务划分.docx 全程仅 3.63 秒，自动在 Open WebUI 知识库内生成三级子目录，二次导入 100% 自动跳过；未登录/伪造头均被拦截（302/401），普通账号 403，翟邦浩与刘斌老师均正常使用（且两位均已具备 Open WebUI + 安全网关双层管理员权限）；8/8 容器全部 healthy，宿主机仍仅暴露 22/3000 端口；\n• 进阶安全建议（可选）：当前受 DSM 7.4 外部建号接口限制（Noise 加密会话），暂用 .env 凭据配合代码层强制只读运行；可在群晖 DSM 网页端“控制面板 → 用户与群组”花 30 秒新建仅对 4 个共享有只读权限的专用账号 lab_ai_ro，随后 5 秒替换 .env 中 NAS_USER/NAS_PASS 实现“代码+NAS 双重只读隔离”。",
    )

    add_feature_card(
        doc,
        "F12",
        "20TB 独立数据盘初始化挂载与全栈持久化存储平滑迁移",
        "宿主机 /dev/sda1（希捷 20TB Exos X20，卷标 lab-ai-data）；/etc/fstab；/data/lab-ai/{ollama-data,owui-data,auth-data,nas-data}；docker-compose.yml",
        "将模型权重、知识库原始文件与向量库、安全网关及 NAS 台账从 1.8 TB 系统盘彻底解耦至独立的 20 TB 企业级数据盘（可用 18 TB），满足未来多年海量科研论文、图片 PPT 与高清会议视频沉淀，同时保障系统盘空间充裕、重装系统不丢数据。",
        "1) 硬件 WWN 精准锁定与规范分区格式化：\n   • 通过盘体 WWN 标识精准锁定新增 20 TB 希捷 Exos X20（清理旧 RAID 元数据残留），使用 parted 新建 GPT 分区表并全盘格式化为 ext4（-m 1 将 root 保留比例由默认 5% 降为 1%，多释放约 720 GB 可用空间，卷标 lab-ai-data）；\n   • 通过分区 UUID 写入 /etc/fstab（挂载点 /data，参数 defaults,noatime,nofail：防盘符漂移、降低小文件写放大，且极端断盘不卡死宿主机启动）。\n2) 两段式在线预同步 + 短暂停服零损切换：\n   • 第一阶段在服务在线时使用 rsync -aH 预复制绝大部分静态模型与附件数据至 /data/lab-ai/；\n   • 第二阶段短暂停服后做增量封口同步，确保 auth-data 与 nas-data 保持 uid 1000:1000 属主，对 webui.db / auth.db / nas_sync.db 全部执行 SQLite PRAGMA integrity_check 确认 ok；\n   • 更新 docker-compose.yml 四个数据卷路径为 /data/lab-ai/* 并拉起全栈；原 1.8 TB 系统盘旧目录暂更名为 *.bak.pre-20t 保留作安全回滚副本。",
        "• /etc/fstab：UUID=<分区UUID> /data ext4 defaults,noatime,nofail 0 2；\n• docker-compose.yml：四个持久化目录均指向 /data/lab-ai/{ollama-data,owui-data,auth-data,nas-data}；\n• 权限基线：/data/lab-ai/auth-data 与 /data/lab-ai/nas-data 保持 1000:1000 属主与 750 权限。",
        "• 迁移后验证：df -h /data 显示 18 TB 可用空间；8/8 容器全部 Up (healthy)；RTX 4090 三模型 100% GPU / Forever 正常加载（20.0 / 24.5 GB，150W 红线完好）；\n• 运维注意：容器运行期间严禁卸载或格式化 /data；稳定运行数日后可删除 ~/lab-ai/*.bak.pre-20t 释放系统盘约 17.2 GB 空间。",
    )

    # Future expansion placeholder
    add_h1(doc, "三、规划与待扩展功能预留区")
    add_para(
        doc,
        "• 【可选增强 — F11 演进】群晖 NAS 定时增量同步与内网千兆直连切换：若机房放通 167→171 端口，nas-bridge 将零配置自动提速至千兆局域网直连；如需对指定目录配置每日自动增量入库，可直接在 nas-bridge 中追加定时调度。\n"
        "• 【待确认 — F13 候选】带打开密码（User Password）的加密 PDF 解析与向量化支持：待与老师确认文件密码特征后落地。\n"
        "• 后续凡是在「科研助手」上新增或改造的功能模块，均将按 F13、F14……顺序持续追加归档于本文档。",
    )

    doc.save(OUT_PATH)
    print(f"Generated DOCX: {OUT_PATH} ({os.path.getsize(OUT_PATH)} bytes)")


if __name__ == "__main__":
    main()
