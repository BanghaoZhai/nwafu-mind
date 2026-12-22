(() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const kbSelect = document.getElementById("kb-select");
  const breadcrumbs = document.getElementById("breadcrumbs");
  const tbody = document.getElementById("file-tbody");
  const searchInput = document.getElementById("search-input");
  const chkAll = document.getElementById("chk-all");
  const btnImport = document.getElementById("btn-import");
  const btnRefresh = document.getElementById("btn-refresh");
  const btnNewKb = document.getElementById("btn-new-kb");
  const newKbPanel = document.getElementById("new-kb-panel");
  const btnCreateKb = document.getElementById("btn-create-kb");
  const btnCancelKb = document.getElementById("btn-cancel-kb");
  const connBadge = document.getElementById("conn-badge");
  const toastEl = document.getElementById("toast");

  const jobPanel = document.getElementById("job-panel");
  const jobTitle = document.getElementById("job-title");
  const jobStats = document.getElementById("job-stats");
  const jobBar = document.getElementById("job-progress-bar");
  const jobCurrent = document.getElementById("job-current");
  const jobLog = document.getElementById("job-log");
  const btnCancelJob = document.getElementById("btn-cancel-job");
  const btnToggleLog = document.getElementById("btn-toggle-log");

  let currentPath = "/";
  let currentItems = [];
  let maxFileLabel = "5 GB";
  let selectedPaths = new Set();
  let activeJobId = null;
  let pollTimer = null;

  function showToast(msg, ok = false) {
    toastEl.textContent = msg;
    toastEl.className = ok ? "toast ok" : "toast";
    setTimeout(() => { toastEl.className = "toast hidden"; }, 5000);
  }

  function formatSize(bytes) {
    if (!bytes) return "-";
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(2) + " MB";
    return (bytes / (1024 * 1024 * 1024)).toFixed(2) + " GB";
  }

  function updateImportBtn() {
    const n = selectedPaths.size;
    btnImport.textContent = `一键导入选中项 (${n})`;
    btnImport.disabled = n === 0 || !kbSelect.value;
  }

  async function apiGet(url) {
    const r = await fetch(url, { credentials: "same-origin" });
    if (r.status === 401) { window.location.href = "/_gateway/login"; return null; }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
    return data;
  }

  async function apiPost(url, body) {
    const r = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(body),
    });
    if (r.status === 401) { window.location.href = "/_gateway/login"; return null; }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
    return data;
  }

  async function loadKbs(preferId = null) {
    const data = await apiGet("/_nas/api/kbs");
    if (!data) return;
    const prev = preferId || kbSelect.value;
    kbSelect.innerHTML = "";
    if (!data.kbs.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "（暂无知识库，请点右侧新建）";
      kbSelect.appendChild(opt);
    } else {
      data.kbs.forEach((kb) => {
        const opt = document.createElement("option");
        opt.value = kb.id;
        opt.textContent = `${kb.name}（${kb.file_count} 个文件）`;
        kbSelect.appendChild(opt);
      });
      if (prev && data.kbs.some((k) => k.id === prev)) kbSelect.value = prev;
    }
    updateImportBtn();
  }

  function renderBreadcrumbs(path) {
    breadcrumbs.innerHTML = "";
    const parts = path === "/" ? [] : path.replace(/^\/+/, "").split("/");
    const rootBtn = document.createElement("button");
    rootBtn.type = "button";
    rootBtn.className = "crumb";
    rootBtn.textContent = "NAS 根目录";
    rootBtn.addEventListener("click", () => loadDir("/"));
    breadcrumbs.appendChild(rootBtn);

    let acc = "";
    parts.forEach((p) => {
      const sep = document.createElement("span");
      sep.className = "crumb-sep";
      sep.textContent = "/";
      breadcrumbs.appendChild(sep);

      acc += "/" + p;
      const target = acc;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "crumb";
      b.textContent = p;
      b.addEventListener("click", () => loadDir(target));
      breadcrumbs.appendChild(b);
    });
  }

  function renderStatusBadge(st) {
    const span = document.createElement("span");
    const map = {
      dir: ["文件夹", "st-dir"],
      new: ["未导入", "st-new"],
      imported: ["已导入", "st-imported"],
      updated: ["NAS 有更新", "st-updated"],
      too_large: [`超过 ${maxFileLabel}`, "st-unsupported"],
      unsupported: ["暂不支持", "st-unsupported"],
    };
    const [label, cls] = map[st] || [st, "st-dir"];
    span.className = `st-tag ${cls}`;
    span.textContent = label;
    return span;
  }

  function renderTable() {
    const q = (searchInput.value || "").trim().toLowerCase();
    const filtered = q ? currentItems.filter((it) => it.name.toLowerCase().includes(q)) : currentItems;
    tbody.innerHTML = "";

    if (!filtered.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty";
      td.textContent = q ? "没有匹配当前搜索词的文件" : "当前文件夹为空";
      tr.appendChild(td);
      tbody.appendChild(tr);
      chkAll.checked = false;
      return;
    }

    let selectableCount = 0;
    let checkedCount = 0;

    filtered.forEach((it) => {
      const tr = document.createElement("tr");
      const canSelect = it.isdir || it.supported;

      const tdChk = document.createElement("td");
      tdChk.className = "col-chk";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.disabled = !canSelect;
      cb.checked = canSelect && selectedPaths.has(it.path);
      if (canSelect) {
        selectableCount++;
        if (cb.checked) checkedCount++;
        cb.addEventListener("change", () => {
          if (cb.checked) selectedPaths.add(it.path);
          else selectedPaths.delete(it.path);
          updateImportBtn();
          syncChkAll();
        });
      }
      tdChk.appendChild(cb);
      tr.appendChild(tdChk);

      const tdName = document.createElement("td");
      if (it.isdir) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "name-btn is-dir";
        btn.textContent = "📁 " + it.name;
        btn.addEventListener("click", () => loadDir(it.path));
        tdName.appendChild(btn);
      } else {
        const sp = document.createElement("span");
        sp.className = "name-text";
        sp.textContent = (it.supported ? "📄 " : "📦 ") + it.name;
        tdName.appendChild(sp);
      }
      tr.appendChild(tdName);

      const tdSize = document.createElement("td");
      tdSize.className = "col-size";
      tdSize.textContent = it.isdir ? "-" : formatSize(it.size);
      tr.appendChild(tdSize);

      const tdTime = document.createElement("td");
      tdTime.className = "col-time";
      tdTime.textContent = it.mtime_str || "-";
      tr.appendChild(tdTime);

      const tdSt = document.createElement("td");
      tdSt.className = "col-status";
      tdSt.appendChild(renderStatusBadge(it.sync_status));
      tr.appendChild(tdSt);

      tbody.appendChild(tr);
    });

    chkAll.checked = selectableCount > 0 && checkedCount === selectableCount;
    updateImportBtn();
  }

  function syncChkAll() {
    const boxes = [...tbody.querySelectorAll('input[type="checkbox"]:not(:disabled)')];
    chkAll.checked = boxes.length > 0 && boxes.every((b) => b.checked);
  }

  async function loadDir(path) {
    currentPath = path;
    selectedPaths.clear();
    chkAll.checked = false;
    updateImportBtn();
    renderBreadcrumbs(path);
    tbody.innerHTML = '<tr><td colspan="5" class="empty">正在读取群晖目录...</td></tr>';
    try {
      const kbId = kbSelect.value || "";
      const data = await apiGet(`/_nas/api/list?path=${encodeURIComponent(path)}&kb_id=${encodeURIComponent(kbId)}`);
      if (!data) return;
      currentItems = data.items || [];
      if (data.max_file_label) maxFileLabel = data.max_file_label;
      connBadge.textContent = `已连接 · ${data.mode || "群晖"}`;
      renderTable();
    } catch (err) {
      connBadge.textContent = "连接异常";
      tbody.innerHTML = "";
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty";
      td.textContent = "读取失败：" + (err && err.message ? err.message : "未知错误");
      tr.appendChild(td);
      tbody.appendChild(tr);
    }
  }

  function renderJob(job) {
    if (!job) return;
    jobPanel.classList.remove("hidden");
    const total = job.total_files || 0;
    const done = job.done_files || 0;
    const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : (job.status === "completed" ? 100 : 10);
    jobBar.style.width = `${pct}%`;

    const stMap = {
      queued: "排队中",
      scanning: "正在扫描目录",
      running: "正在导入解析",
      completed: "导入完成",
      cancelled: "已取消",
      failed: "导入异常",
    };
    jobTitle.textContent = `目标「${job.kb_name}」 · ${stMap[job.status] || job.status}`;
    jobStats.textContent = `进度 ${done}/${total}（成功 ${job.succeeded} · 跳过 ${job.skipped} · 失败 ${job.failed}）`;
    jobCurrent.textContent = job.current_file ? `当前处理：${job.current_file}` : "";

    const active = ["queued", "scanning", "running"].includes(job.status);
    btnCancelJob.classList.toggle("hidden", !active);

    jobLog.innerHTML = "";
    (job.details || []).forEach((d) => {
      const row = document.createElement("div");
      row.className = "log-row";
      const left = document.createElement("span");
      left.textContent = d.path;
      const right = document.createElement("span");
      right.className = d.status === "ok" ? "log-ok" : (d.status === "skipped" ? "log-skip" : "log-err");
      right.textContent = d.msg;
      row.appendChild(left);
      row.appendChild(right);
      jobLog.appendChild(row);
    });

    if (!active && pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
      loadKbs();
      loadDir(currentPath);
    }
  }

  async function startPolling(jobId) {
    activeJobId = jobId;
    if (pollTimer) clearInterval(pollTimer);
    const tick = async () => {
      try {
        const j = await apiGet(`/_nas/api/jobs/${jobId}`);
        if (j) renderJob(j);
      } catch {}
    };
    await tick();
    pollTimer = setInterval(tick, 1800);
  }

  chkAll.addEventListener("change", () => {
    const q = (searchInput.value || "").trim().toLowerCase();
    const filtered = q ? currentItems.filter((it) => it.name.toLowerCase().includes(q)) : currentItems;
    filtered.forEach((it) => {
      if (it.isdir || it.supported) {
        if (chkAll.checked) selectedPaths.add(it.path);
        else selectedPaths.delete(it.path);
      }
    });
    renderTable();
  });

  searchInput.addEventListener("input", renderTable);
  kbSelect.addEventListener("change", () => { updateImportBtn(); loadDir(currentPath); });
  btnRefresh.addEventListener("click", () => loadDir(currentPath));

  btnNewKb.addEventListener("click", () => newKbPanel.classList.toggle("hidden"));
  btnCancelKb.addEventListener("click", () => newKbPanel.classList.add("hidden"));
  btnCreateKb.addEventListener("click", async () => {
    const name = document.getElementById("new-kb-name").value.trim();
    const desc = document.getElementById("new-kb-desc").value.trim();
    if (!name) return showToast("请输入知识库名称");
    try {
      const kb = await apiPost("/_nas/api/kbs", { name, description: desc });
      if (kb) {
        document.getElementById("new-kb-name").value = "";
        document.getElementById("new-kb-desc").value = "";
        newKbPanel.classList.add("hidden");
        await loadKbs(kb.id);
        await loadDir(currentPath);
        showToast(`知识库「${kb.name}」已创建`, true);
      }
    } catch (err) {
      showToast("创建失败：" + err.message);
    }
  });

  btnImport.addEventListener("click", async () => {
    const kbId = kbSelect.value;
    if (!kbId) return showToast("请先选择目标知识库");
    if (selectedPaths.size === 0) return showToast("请先勾选文件或文件夹");
    const kbName = kbSelect.options[kbSelect.selectedIndex]?.textContent || kbId;
    try {
      const res = await apiPost("/_nas/api/import", {
        kb_id: kbId,
        kb_name: kbName,
        paths: [...selectedPaths],
        preserve_dirs: document.getElementById("opt-preserve-dirs").checked,
        skip_existing: document.getElementById("opt-skip-existing").checked,
      });
      if (res && res.job_id) {
        selectedPaths.clear();
        renderTable();
        showToast("已提交后台导入任务，正在解析与向量化...", true);
        startPolling(res.job_id);
      }
    } catch (err) {
      showToast("启动导入失败：" + err.message);
    }
  });

  btnCancelJob.addEventListener("click", async () => {
    if (!activeJobId) return;
    try {
      await apiPost(`/_nas/api/jobs/${activeJobId}/cancel`, {});
      showToast("已请求取消任务，等待当前文件收尾...", true);
    } catch (err) {
      showToast("取消失败：" + err.message);
    }
  });

  btnToggleLog.addEventListener("click", () => {
    const hidden = jobLog.classList.toggle("hidden");
    btnToggleLog.textContent = hidden ? "展开明细" : "收起明细";
  });

  (async () => {
    await loadKbs();
    await loadDir("/");
    try {
      const data = await apiGet("/_nas/api/jobs");
      const latest = (data?.jobs || [])[0];
      if (latest && ["queued", "scanning", "running"].includes(latest.status)) {
        startPolling(latest.job_id);
      } else if (latest) {
        renderJob(latest);
      }
    } catch {}
  })();
})();
