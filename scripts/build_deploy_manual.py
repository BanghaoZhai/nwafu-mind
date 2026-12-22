#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates 科研助手_从0完整部署手册.docx in C:\\Users\\bhz\\Desktop\\知识库软件调研.
A crisp, self-contained, production-ready from-zero deployment manual covering
the complete 8-container NWAFU 「科研助手」 stack without troubleshooting clutter
or sensitive credentials.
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
OUT_PATH = os.path.join(TARGET_DIR, "科研助手_从0完整部署手册.docx")


def set_cell_bg(cell, hex_color):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=70, bottom=70, left=105, right=105):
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


def style_run(run, size=9.6, bold=False, color=None, font_name="微软雅黑"):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def add_h1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    style_run(r, size=13, bold=True, color=(15, 45, 92))
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="4" w:color="1D4ED8"/></w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)
    return p


def add_h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(9)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    style_run(r, size=10.6, bold=True, color=(30, 64, 128))
    return p


def add_para(doc, text, bold_prefix="", space_after=3.5):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.2
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        style_run(rb, size=9.5, bold=True, color=(15, 23, 42))
    r = p.add_run(text)
    style_run(r, size=9.5, bold=False, color=(51, 65, 85))
    return p


def add_bullet(doc, bold_prefix, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.45)
    p.paragraph_format.first_line_indent = Cm(-0.32)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.18
    r0 = p.add_run("• ")
    style_run(r0, size=9.4, bold=True, color=(29, 78, 216))
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        style_run(rb, size=9.4, bold=True, color=(15, 23, 42))
    r1 = p.add_run(text)
    style_run(r1, size=9.4, bold=False, color=(51, 65, 85))
    return p


def add_code_box(doc, code_text):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color="CBD5E1")
    cell = tbl.rows[0].cells[0]
    cell.width = Cm(17.0)
    set_cell_bg(cell, "F1F5F9")
    set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.12
    r = p.add_run(code_text.strip())
    r.font.name = "Consolas"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    r.font.size = Pt(8.3)
    r.font.color.rgb = RGBColor(15, 23, 42)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(2)


def add_callout(doc, title, text, bg="EFF6FF", border_color="2563EB"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tblPr = tbl._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="BFDBFE"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="BFDBFE"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="BFDBFE"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)
    cell = tbl.rows[0].cells[0]
    cell.width = Cm(17.0)
    set_cell_bg(cell, bg)
    set_cell_margins(cell, top=75, bottom=75, left=120, right=110)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.18
    rt = p.add_run(title)
    style_run(rt, size=9.2, bold=True, color=(30, 58, 138))
    rb = p.add_run(text)
    style_run(rb, size=9.1, bold=False, color=(30, 41, 59))
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(2)


def add_styled_table(doc, headers, rows, col_widths_cm=None):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        set_cell_bg(cell, "1E3A5F")
        set_cell_margins(cell, 75, 75, 90, 90)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        style_run(r, size=9.0, bold=True, color=(255, 255, 255))
    for i, row in enumerate(rows):
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row):
            cell = tbl.rows[i + 1].cells[j]
            set_cell_bg(cell, bg)
            set_cell_margins(cell, 60, 60, 90, 90)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(val)
            style_run(r, size=8.6, bold=(j == 0), color=(30, 41, 59))
    if col_widths_cm:
        for row in tbl.rows:
            for j, w in enumerate(col_widths_cm):
                row.cells[j].width = Cm(w)
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(2)
    return tbl


def main():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.8)
        sec.bottom_margin = Cm(1.8)
        sec.left_margin = Cm(2.0)
        sec.right_margin = Cm(2.0)

    # Title Banner
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_after = Pt(3)
    style_run(p_org.add_run("西北农林科技大学 · 课题组 AI 科研知识库"), size=12.5, bold=True, color=(30, 64, 128))

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(5)
    style_run(p_title.add_run("「科研助手」（mind.nwafu.edu.cn）\n从 0 完整部署手册"), size=16.5, bold=True, color=(15, 23, 42))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(10)
    style_run(
        p_sub.add_run("版本：正式上线定型版（8 容器 + 20TB 数据盘 + 外网域名）  |  更新日期：2026 年 12 月 21 日"),
        size=9.2,
        color=(100, 116, 139),
    )

    add_callout(
        doc,
        "手册定位：",
        "本文档只保留在新服务器上从 0 到 1 复现「科研助手」所必需的完整操作步骤（按执行顺序编排，去除了历史排障过程与敏感明文密码）。"
        "故障排查详见《部署安全加固与运维排障全记录.docx》，各模块设计原理详见《不同功能的实现.docx》。",
    )

    # =========================================================================
    # Chapter 1
    # =========================================================================
    add_h1(doc, "一、部署前准备与环境规划")

    add_styled_table(
        doc,
        ["规划项", "最低 / 推荐规格", "说明"],
        [
            ["操作系统", "Ubuntu 22.04 LTS（x86_64）", "具备 sudo 权限运维账号（下文以 robin 为例）"],
            ["GPU / 内存", "NVIDIA 24 GB 显存（RTX 4090）+ 64～128 GB 内存", "24 GB 显存配合 q8_0 KV Cache 可同时常驻 3 个本地模型（约 20 GB）"],
            ["存储规划", "系统盘 >=200 GB + 独立大容量数据盘挂载至 /data", "建议将模型、知识库、网关与 NAS 台账全部放入 /data/lab-ai/"],
            ["宿主机端口", "仅对外暴露 22/tcp（SSH）与 3000/tcp（Nginx 唯一入口）", "Open WebUI、Ollama、Tika、doc-router、SearXNG 等全部纯内网隔离"],
            ["部署源码包", "~/lab-ai/ 下的 5 个组件目录 + docker-compose.yml", "含 nginx/、auth-gateway/、doc-router/、nas-bridge/、searxng/"],
            ["域名与反代", "校方统一 HTTPS 网关反代至 http://<服务器IP>:3000", "需获知校方反代出口 IP 网段，用于准确还原客户端真实 IP"],
        ],
        col_widths_cm=[2.6, 6.2, 8.2],
    )

    # =========================================================================
    # Chapter 2
    # =========================================================================
    add_h1(doc, "二、宿主机初始化与底层稳态加固")

    add_h2(doc, "2.1 安装 NVIDIA 驱动、Docker 与 NVIDIA Container Toolkit")
    add_para(doc, "新机安装完 Ubuntu 22.04 后，依次安装基础工具、NVIDIA 驱动、Docker Engine（含 compose 插件）与容器 GPU 支持：")
    add_code_box(
        doc,
        """sudo apt update && sudo apt install -y ca-certificates curl gnupg parted git openssl sqlite3
# 1. 安装 NVIDIA 驱动（完成后建议重启一次，执行 nvidia-smi 确认识别到显卡）
sudo ubuntu-drivers autoinstall

# 2. 安装 Docker Engine 与 Compose 插件（使用清华镜像源）
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://mirrors.tuna.tsinghua.edu.cn/docker-ce/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.gpg] https://mirrors.tuna.tsinghua.edu.cn/docker-ce/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER

# 3. 安装 NVIDIA Container Toolkit 并写入 Docker runtime
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \\
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \\
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt update && sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker""",
    )

    add_h2(doc, "2.2 初始化独立数据盘并创建持久化目录（/data/lab-ai）")
    add_para(doc, "若服务器配有独立大容量数据盘（先用 lsblk -o NAME,SIZE,MODEL,WWN 确认目标盘，切勿选错系统盘），按 GPT + ext4 格式化并以 UUID 持久化挂载至 /data：")
    add_code_box(
        doc,
        """# 假设目标数据盘为 /dev/sda（如盘上曾有旧 RAID 元数据，先执行 sudo mdadm --zero-superblock 清理）
sudo parted -s /dev/sda mklabel gpt
sudo parted -s -a optimal /dev/sda mkpart primary ext4 0% 100%
sudo mkfs.ext4 -m 1 -L lab-ai-data /dev/sda1

# 获取分区 UUID 并写入 /etc/fstab（noatime 降写放大，nofail 防断盘卡死开机）
UUID=$(sudo blkid -s UUID -o value /dev/sda1)
sudo mkdir -p /data
echo "UUID=${UUID} /data ext4 defaults,noatime,nofail 0 2" | sudo tee -a /etc/fstab
sudo mount -a && df -h /data

# 创建 4 个容器持久化目录（auth-data 与 nas-data 必须归属 uid 1000 供非 root 容器读写）
sudo mkdir -p /data/lab-ai/{ollama-data,owui-data,auth-data,nas-data}
sudo chown -R 1000:1000 /data/lab-ai/auth-data /data/lab-ai/nas-data
sudo chmod 750 /data/lab-ai/auth-data /data/lab-ai/nas-data""",
    )

    add_h2(doc, "2.3 配置 Docker cgroupfs 驱动（防 Ubuntu 过夜更新掉 GPU 必配）")
    add_para(doc, "在 /etc/docker/daemon.json 中显式指定 cgroupfs（避免 systemd daemon-reload 刷新容器设备白名单导致 Ollama 掉 GPU），并配置国内镜像源：")
    add_code_box(
        doc,
        """sudo tee /etc/docker/daemon.json > /dev/null <<'EOF'
{
  "exec-opts": ["native.cgroupdriver=cgroupfs"],
  "registry-mirrors": [
    "https://docker.1panel.live",
    "https://docker.m.daocloud.io"
  ],
  "runtimes": {
    "nvidia": {
      "args": [],
      "path": "nvidia-container-runtime"
    }
  }
}
EOF
sudo systemctl daemon-reload && sudo systemctl restart docker
docker info | grep -i "Cgroup Driver"   # 必须输出: Cgroup Driver: cgroupfs""",
    )

    add_h2(doc, "2.4 配置 GPU 持久模式与功耗上限开机自启")
    add_para(doc, "确保显卡常驻持久模式并按服务器电源能力锁定功耗墙（如单路供电受限的 Dell T7910 + RTX 4090 必须锁 150W 防高负载重启；若电源充裕可适当放宽 -pl 数值）：")
    add_code_box(
        doc,
        """sudo tee /etc/systemd/system/nvidia-lab-tuning.service > /dev/null <<'EOF'
[Unit]
Description=NVIDIA GPU Persistence and Power Limit Tuning
After=nvidia-persistenced.service
Before=docker.service

[Service]
Type=oneshot
ExecStart=/usr/bin/nvidia-smi -pm 1
ExecStart=/usr/bin/nvidia-smi -c DEFAULT
ExecStart=/usr/bin/nvidia-smi -pl 150
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now nvidia-lab-tuning.service
nvidia-smi --query-gpu=persistence_mode,compute_mode,power.limit --format=csv""",
    )

    add_h2(doc, "2.5 主机安全加固（通过高校漏扫必配）")
    add_bullet(doc, "SSH 密码学加固：", "在 /etc/ssh/sshd_config.d/99-lab-hardening.conf 中禁用 DH 弱密钥交换与 Root 登录，同时严禁包含 umac-128* MAC（避免 Windows 自带 SSH 客户端断连），保留 AllowTcpForwarding yes 以便隧道运维。")
    add_bullet(doc, "屏蔽 ICMP 时间戳（CVE-1999-0524）：", "创建 systemd 服务持久化丢弃 ICMP Type 13/14 报文。")
    add_code_box(
        doc,
        """# 1. SSH 加固（先 sshd -t 校验再 reload，不中断当前会话）
sudo tee /etc/ssh/sshd_config.d/99-lab-hardening.conf > /dev/null <<'EOF'
PermitRootLogin no
X11Forwarding no
AllowTcpForwarding yes
KexAlgorithms curve25519-sha256,curve25519-sha256@libssh.org,ecdh-sha2-nistp256,ecdh-sha2-nistp384,ecdh-sha2-nistp521
Ciphers chacha20-poly1305@openssh.com,aes256-gcm@openssh.com,aes128-gcm@openssh.com,aes256-ctr,aes192-ctr,aes128-ctr
MACs hmac-sha2-512-etm@openssh.com,hmac-sha2-256-etm@openssh.com,hmac-sha2-512,hmac-sha2-256
EOF
sudo sshd -t && sudo systemctl reload ssh

# 2. 持久化屏蔽 ICMP 时间戳请求/响应
sudo tee /etc/systemd/system/lab-icmp-hardening.service > /dev/null <<'EOF'
[Unit]
Description=Drop ICMP Timestamp Requests and Replies
After=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'iptables -C INPUT -p icmp --icmp-type 13 -j DROP 2>/dev/null || iptables -A INPUT -p icmp --icmp-type 13 -j DROP'
ExecStart=/bin/sh -c 'iptables -C OUTPUT -p icmp --icmp-type 14 -j DROP 2>/dev/null || iptables -A OUTPUT -p icmp --icmp-type 14 -j DROP'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now lab-icmp-hardening.service""",
    )

    # =========================================================================
    # Chapter 3
    # =========================================================================
    add_h1(doc, "三、部署目录、环境变量与核心配置")

    add_h2(doc, "3.1 就位项目代码与目录结构")
    add_para(doc, "将部署源码包解压至 ~/lab-ai（如 /home/robin/lab-ai），确保目录结构如下：")
    add_code_box(
        doc,
        """~/lab-ai/
├── docker-compose.yml       # 8 容器编排 + 4 层隔离网络 + @sha256 镜像摘要锁定
├── .env                     # 敏感密钥与可调开关（chmod 600，绝不外发）
├── nginx/
│   └── default.conf         # 入口反代、真实 IP 还原、分路由限流、CSP 与 /_gateway/、/_nas/ 路由
├── auth-gateway/            # 前置强密码 + 图形验证码 + 数盾 2FA 登录网关（Dockerfile + app.py + static/）
├── doc-router/              # 文档/图片/PPTX/扫描 PDF 智能分流解析器 v2.0（Dockerfile + router.py）
├── nas-bridge/              # 群晖 NAS 只读双通道导入微服务 v1.0.1（Dockerfile + app.py + static/）
└── searxng/
    └── settings.yml         # 免费本地联网搜索配置（360 搜索 XPath + Crossref/arXiv/PubMed/GitHub）""",
    )

    add_h2(doc, "3.2 生成 .env 密钥与环境变量（权限锁定 600）")
    add_code_box(
        doc,
        """cd ~/lab-ai
cat > .env <<EOF
# 内部文档解析器鉴权密钥（32字节强随机）
ROUTER_API_KEY=$(openssl rand -hex 32)
# Cookie Secure 策略：内网 HTTP 调测期用 auto，域名 HTTPS 正式上线后改为 always
COOKIE_SECURE_MODE=auto

# 首次初始化管理员（启动建库后可清空密码行）
ADMIN_INIT_EMAIL=admin@nwafu.edu.cn
ADMIN_INIT_NAME=管理员姓名
ADMIN_INIT_PASSWORD=<符合5条规则的强密码>

# 群晖 NAS 只读导入配置（不需要 NAS 功能时可留空）
NAS_LAN_URL=http://<NAS内网IP>:5000
NAS_QC_URL=https://<QuickConnect中继域名>
NAS_USER=<建议填群晖只读账号如 lab_ai_ro>
NAS_PASS=<对应密码>
NAS_ALLOWED_SHARES=Owner,Students,Teachers,项目组
NAS_ALLOW_ALL_USERS=false
NAS_MAX_FILE_BYTES=5368709120
NAS_MAX_FILES_PER_JOB=200
NAS_CSRF_SECRET=$(openssl rand -hex 32)
EOF
chmod 600 .env""",
    )

    add_h2(doc, "3.3 核对 3 份核心配置中的关键参数")
    add_styled_table(
        doc,
        ["配置文件", "必查核心项（缺一不可）"],
        [
            [
                "docker-compose.yml",
                "1) 4 层网络：edge-net（对外）、auth-net（internal）、ai-net（internal）、egress-net（仅 open-webui/searxng/nas-bridge 出网）；\n"
                "2) 持久化卷全部指向 /data/lab-ai/{ollama-data,owui-data,auth-data,nas-data}；\n"
                "3) nginx 必须使用目录挂载 ./nginx:/etc/nginx/conf.d:ro（杜绝单文件挂载编辑后 Inode 失步）；\n"
                "4) ollama：OLLAMA_KEEP_ALIVE=-1、OLLAMA_MAX_LOADED_MODELS=3、OLLAMA_FLASH_ATTENTION=1、OLLAMA_KV_CACHE_TYPE=q8_0；\n"
                "5) open-webui：WEBUI_NAME=科研助手、WEBUI_AUTH_TRUSTED_EMAIL_HEADER=X-User-Email、X-User-Name、ENABLE_LOGIN_FORM=false、ENABLE_SIGNUP=false、BYPASS_MODEL_ACCESS_CONTROL=false、ENABLE_WEBSOCKET_SUPPORT=false、CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=25、BYPASS_WEB_SEARCH_WEB_LOADER=true、BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL=true；\n"
                "6) doc-router：ROUTER_MAX_UPLOAD_BYTES=5368709120（5 GB）、VISION_NUM_CTX=4096；tika：JAVA_TOOL_OPTIONS=-Xmx8g。",
            ],
            [
                "nginx/default.conf",
                "1) server_tokens off、absolute_redirect off、client_max_body_size 5G、client_body_timeout 1800s；\n"
                "2) set_real_ip_from 与 geo $realip_remote_addr 填入校方反代实际网段（防 IP 限流误伤与伪造 XFF）；\n"
                "3) /_gateway/ 与 /_nas/ 走严格零内联 CSP；Open WebUI 路由 CSP 需放行 connect-src 'self' data: blob: ws: wss:（支持对话框发图）；\n"
                "4) 静态资源 /_app|static|assets/ 与内部 /_gateway/verify 豁免 limit_conn（防浏览器冷加载并发触发 429→500），动态路由 / 与 /_nas/ 按路由分级限流；\n"
                "5) 转发前强制覆写 X-User-Email / X-User-Name 并清空其他身份头；拦截 POST /api/v1/auths/signout 同步注销双端会话。",
            ],
            [
                "searxng/settings.yml",
                "生成 64 位随机 secret_key；search.formats 启用 html 与 json；禁用海外不可达引擎与触发反爬的 Bing，仅启用 360 搜索（xpath）、crossref、arxiv、pubmed、github。",
            ],
        ],
        col_widths_cm=[3.5, 13.5],
    )

    # =========================================================================
    # Chapter 4
    # =========================================================================
    add_h1(doc, "四、启动全栈容器、拉取模型与开机预热")

    add_h2(doc, "4.1 构建并拉起 8 容器全栈")
    add_code_box(
        doc,
        """cd ~/lab-ai
docker compose config --quiet            # 校验编排语法无误
docker compose build                     # 构建 auth-gateway / doc-router / nas-bridge
docker compose up -d                     # 后台启动全部 8 个容器
sleep 15 && docker ps --format 'table {{.Names}}\\t{{.Status}}' | sort""",
    )
    add_para(doc, "确认 8 个容器（nginx、auth-gateway、nas-bridge、open-webui、ollama、doc-router、tika、searxng）全部显示 Up (healthy)。")

    add_h2(doc, "4.2 拉取 3 个本地核心模型")
    add_code_box(
        doc,
        """docker exec ollama ollama pull qwen2.5:14b      # 主力科研问答与综合推理（约 9 GB）
docker exec ollama ollama pull qwen2.5vl:7b     # 幕后视觉识图、图片 PPT 与扫描 PDF 解析（约 6 GB）
docker exec ollama ollama pull bge-m3:latest    # 中英文跨语言知识库向量嵌入（约 1.2 GB）""",
    )

    add_h2(doc, "4.3 部署开机静默预热与 30 分钟显存自愈定时器")
    add_para(doc, "避免服务器重启后首位用户遭遇 2 分钟机械盘冷加载，创建预热脚本并交给 systemd 开机与定时巡检（三模型已在显存时 <1 秒幂等跳过）：")
    add_code_box(
        doc,
        """sudo tee /usr/local/bin/lab-ollama-warmup.sh > /dev/null <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
for _ in $(seq 1 40); do
  docker exec ollama ollama list >/dev/null 2>&1 && break
  sleep 3
done
PS_OUT=$(docker exec ollama ollama ps 2>/dev/null || true)
warm_gen() {
  local m="$1" ctx="$2"
  echo "$PS_OUT" | grep -q "^${m}.*Forever" && return 0
  docker exec ollama bash -c "exec 3<>/dev/tcp/127.0.0.1/11434 && \\
    BODY='{\"model\":\"${m}\",\"prompt\":\"hi\",\"stream\":false,\"keep_alive\":-1,\"options\":{\"num_predict\":1,\"num_ctx\":${ctx}}}' && \\
    printf 'POST /api/generate HTTP/1.1\\r\\nHost: localhost\\r\\nContent-Type: application/json\\r\\nContent-Length: %d\\r\\nConnection: close\\r\\n\\r\\n%s' \\${#BODY} \"\\$BODY\" >&3 && cat <&3 >/dev/null"
}
warm_gen "qwen2.5:14b" 32768
warm_gen "qwen2.5vl:7b" 4096
if ! echo "$PS_OUT" | grep -q "^bge-m3:latest.*Forever"; then
  docker exec ollama bash -c 'exec 3<>/dev/tcp/127.0.0.1/11434 && BODY="{\"model\":\"bge-m3:latest\",\"input\":\"warmup\",\"keep_alive\":-1}" && printf "POST /api/embed HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" ${#BODY} "$BODY" >&3 && cat <&3 >/dev/null'
fi
EOF
sudo chmod +x /usr/local/bin/lab-ollama-warmup.sh

sudo tee /etc/systemd/system/lab-ollama-warmup.service > /dev/null <<'EOF'
[Unit]
Description=Warm up Ollama models into RTX 4090 VRAM
After=docker.service nvidia-lab-tuning.service

[Service]
Type=oneshot
TimeoutStartSec=420
ExecStart=/usr/local/bin/lab-ollama-warmup.sh
EOF

sudo tee /etc/systemd/system/lab-ollama-warmup.timer > /dev/null <<'EOF'
[Unit]
Description=Periodic idempotent check for Ollama VRAM residency

[Timer]
OnBootSec=2min
OnUnitActiveSec=30min

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now lab-ollama-warmup.timer
sudo systemctl start lab-ollama-warmup.service
docker exec ollama ollama ps   # 确认 3 个模型均为 100% GPU 且 UNTIL=Forever""",
    )

    # =========================================================================
    # Chapter 5
    # =========================================================================
    add_h1(doc, "五、Open WebUI 业务初始化配置")
    add_para(doc, "容器就绪后，通过本地 SSH 隧道（ssh -L 3000:127.0.0.1:3000 robin@<服务器IP>）或内网打开 http://127.0.0.1:3000，按顺序完成 5 项界面初始化：")

    add_bullet(doc, "1. 首次登录与数盾 2FA 绑定：", "用 .env 中预置的管理员账号登录 /_gateway/login，使用微信小程序「数盾OTP」扫码绑定动态口令，自动进入 Open WebUI 并成为首位超级管理员。")
    add_bullet(doc, "2. 部署幕后多模态识图过滤器（vision_bridge_14b）：", "进入「管理员面板 → 函数 → + 新建函数」，粘贴 vision_bridge_14b 过滤器源码（截获对话图片 → Pillow 缩放 + SHA-256 LRU 缓存 → 调常驻显存的 qwen2.5vl:7b 提取文字/表格/公式 → 喂给 14B 回答），启用但保持“非全局”，仅绑定至 qwen2.5:14b。")
    add_bullet(doc, "3. 统一本地模型入口与权限：", "进入「管理员面板 → 设置 → 模型」：① 将 qwen2.5:14b 改名为「Qwen2.5 14B（本地）」，勾选 Vision、File Upload、Web Search，高级参数将 Function Calling 设为 legacy（保证开联网 100% 触发搜索），绑定 vision_bridge_14b，并勾选公开只读授权；② 将 qwen2.5vl:7b 与 bge-m3:latest 关闭启用开关（前端隐藏，后台照常被 doc-router / 过滤器 / RAG 调用）。")
    add_bullet(doc, "4. 挂载外部商业模型（可选）：", "进入「管理员面板 → 设置 → 外部连接」，填入 DeepSeek 等 OpenAI 兼容 API URL 与 API Key，并按需为指定用户组授权。")
    add_bullet(doc, "5. 添加第二位双层管理员（如课题组老师）：", "让老师先在 /_gateway/register 注册并由管理员在 /_gateway/admin 审批通过；登录后，在 Open WebUI「管理员面板 → 用户」将其设为管理员，并在服务器执行下方单行命令将其同步升为安全网关管理员（实时生效）：")
    add_code_box(
        doc,
        """docker exec auth-gateway python3 -c "import sqlite3,time; c=sqlite3.connect('/data/auth.db'); c.execute(\\\"UPDATE users SET role='admin', updated_at=? WHERE lower(email)='老师邮箱@nwafu.edu.cn'\\\", (int(time.time()),)); c.commit()" """,
    )

    # =========================================================================
    # Chapter 6
    # =========================================================================
    add_h1(doc, "六、域名接入、校方反代联调与正式上线收尾")

    add_bullet(doc, "1. 申请域名与反代映射：", "向学校信息化管理处提交本机入口 http://<服务器IP>:3000 申请正式域名（如 https://mind.nwafu.edu.cn）及校内外访问策略。反代开通后，查 docker logs --tail 30 nginx 记录的实际跳点 IP，核对并更新 nginx/default.conf 中的 set_real_ip_from 与 geo $realip_remote_addr，执行 docker exec nginx nginx -t && docker exec nginx nginx -s reload。")
    add_bullet(doc, "2. 配合代码审计与漏扫（如学校要求）：", "如需提交代码审计包，仅打包 docker-compose.yml、nginx/、auth-gateway/、doc-router/、nas-bridge/、searxng/ 脱敏源码，严禁包含 .env、数据库与真实凭据；可临时建一个普通权限测试账号供漏扫。")
    add_bullet(doc, "3. 正式开放外网访问后的 3 项安全收尾：", "")
    add_code_box(
        doc,
        """# ① 强制开启全站 HTTPS Cookie Secure 标记
sed -i 's/^COOKIE_SECURE_MODE=.*/COOKIE_SECURE_MODE=always/' ~/lab-ai/.env
cd ~/lab-ai && docker compose up -d --force-recreate auth-gateway

# ② 登录 https://<域名>/_gateway/admin 禁用或删除漏扫临时账号
# ③ （可选）在群晖 DSM 网页「控制面板 → 用户与群组」建只读小号 lab_ai_ro，替换 .env 中 NAS_USER/NAS_PASS 并重建 nas-bridge""",
    )

    # =========================================================================
    # Chapter 7
    # =========================================================================
    add_h1(doc, "七、上线验收核对清单（8 项必验）")

    add_styled_table(
        doc,
        ["序号", "验收项目", "合格判定标准"],
        [
            ["1", "容器与端口基线", "docker ps 显示 8/8 容器全部 Up (healthy)；ss -tlnp 确认宿主机仅 0.0.0.0:22 与 :3000 监听"],
            ["2", "防绕过与防伪造", "未登录访问 / 与 /_nas/ 跳转 302 /_gateway/login；伪造 X-User-Email 请求 /api/v1/auths/ 返回 401"],
            ["3", "强密码与 2FA 闭环", "弱密码提交被拒绝（HTTP 400）；强密码 + 数盾 6 位码正常登录；退出后刷新不会自动重登"],
            ["4", "显存常驻与功耗红线", "ollama ps 显示 3 模型 100% GPU / Forever（约 20 GB / 24 GB）；nvidia-smi 功耗 <=150W"],
            ["5", "14B 统一对话与发图", "选「Qwen2.5 14B（本地）」文字问答秒回，直接发图/粘贴截图 3 秒内自动识图并回答"],
            ["6", "联网搜索与 RAG", "点亮「联网搜索」稳定返回中文参考来源；知识库上传图片版 PPT 与扫描 PDF 可正常解析并 # 引用"],
            ["7", "群晖 NAS 只读导入", "管理员访问 /_nas/ 可浏览白名单共享、整文件夹一键导入并保留子目录，二次导入自动去重；普通用户返 403"],
            ["8", "20TB 数据盘持久化", "df -h /data 挂载正常，/data/lab-ai 下 4 个持久化目录均有实时数据写入"],
        ],
        col_widths_cm=[1.2, 4.0, 11.8],
    )

    # =========================================================================
    # Chapter 8
    # =========================================================================
    add_h1(doc, "八、日常运维速查命令")

    add_code_box(
        doc,
        """# 1. 一键启停与临时借用 4090 显卡跑实验（需先部署 host-systemd/lab-ai 至 /usr/local/bin/lab-ai）
lab-ai status      # 一屏查看 8 容器、预热定时器、4090 显存/功耗与常驻模型
lab-ai gpu-off     # 释放 4090 全部显存给实验（停定时器 + 停 ollama，不限制实验功耗；网页与 DeepSeek 照常可用）
lab-ai gpu-on      # 实验结束后恢复本地 3 模型常驻（自动检测防挤爆在跑实验 + 自动重锁 150W + 预热）
lab-ai stop        # 暂停科研助手全部 8 容器（不删数据，不限制实验功耗）
lab-ai start       # 恢复全部 8 容器（自动重锁 150W + 自动预热 3 模型）

# 2. 热重载 Nginx 配置（不中断在线用户）
docker exec nginx nginx -t && docker exec nginx nginx -s reload

# 3. 排查慢响应或报错日志（rt=总耗时，urt=上游耗时）
docker logs --tail 50 nginx
docker logs --tail 50 open-webui
docker logs --tail 50 doc-router

# 4. 定期备份核心数据库（建议每周同步一份至群晖或异地）
tar czf ~/lab-ai-db-backup-$(date +%F).tar.gz \\
  /data/lab-ai/owui-data/webui.db /data/lab-ai/auth-data/auth.db /data/lab-ai/nas-data/nas_sync.db ~/lab-ai/.env

# 5. 按需放开群晖 NAS 导入给全员（改 .env 中 NAS_ALLOW_ALL_USERS=true 后重建 nas-bridge）
cd ~/lab-ai && docker compose up -d --force-recreate nas-bridge

# 6. 网页顶部快捷入口横幅开关（管理员面板 → 设置 → 界面 → 横幅 Banners 中可直接增删）""",
    )

    doc.save(OUT_PATH)
    print(f"Generated DOCX: {OUT_PATH} ({os.path.getsize(OUT_PATH)} bytes)")


if __name__ == "__main__":
    main()
