/**
 * KeepDoing interactive UI helpers & SVG weight trend chart renderer.
 */

(function () {
  "use strict";

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /**
   * Render a crisp responsive SVG line+area chart matching the KeepDoing design.
   */
  function renderWeightChart(container, data, options) {
    options = options || {};
    const showTargetLine = Boolean(options.showTargetLine);
    const points = (data && data.points) || [];
    const targetWeight = data ? Number(data.target_weight) : null;

    if (!points.length) {
      container.innerHTML =
        '<div class="chart-empty">暂无体重记录，点击右上角「+ 记一笔」开始记录你的第一条数据吧！</div>';
      return;
    }

    const W = 1000;
    const H = 215;
    const padL = 52;
    const padR = 24;
    const padT = 26;
    const padB = 30;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const weights = points.map((p) => Number(p.weight));
    let minW = Math.min(...weights);
    let maxW = Math.max(...weights);

    if (showTargetLine && targetWeight && !Number.isNaN(targetWeight)) {
      minW = Math.min(minW, targetWeight);
      maxW = Math.max(maxW, targetWeight);
    }

    // Nice Y-axis bounds with padding
    const span = maxW - minW;
    const step = span <= 2 ? 0.5 : span <= 6 ? 1.0 : span <= 15 ? 2.0 : 5.0;
    let yMin = Math.floor((minW - step * 0.6) / step) * step;
    let yMax = Math.ceil((maxW + step * 0.6) / step) * step;
    if (yMax - yMin < step * 4) {
      yMax = yMin + step * 4;
    }

    const yTicks = 4;
    const yTickVals = [];
    for (let i = 0; i <= yTicks; i++) {
      yTickVals.push(yMax - ((yMax - yMin) * i) / yTicks);
    }

    const getX = (idx) => {
      if (points.length === 1) return padL + plotW / 2;
      return padL + (plotW * idx) / (points.length - 1);
    };
    const getY = (val) => {
      const ratio = (val - yMin) / (yMax - yMin);
      return padT + plotH * (1 - ratio);
    };

    const coords = points.map((p, i) => ({
      x: getX(i),
      y: getY(Number(p.weight)),
      point: p,
    }));

    // Choose up to 7 evenly spaced X-axis labels
    const maxLabels = 7;
    const labelIndices = new Set();
    if (points.length <= maxLabels) {
      for (let i = 0; i < points.length; i++) labelIndices.add(i);
    } else {
      for (let k = 0; k < maxLabels; k++) {
        labelIndices.add(Math.round((k * (points.length - 1)) / (maxLabels - 1)));
      }
    }

    const gradientId = "areaGrad_" + Math.random().toString(36).slice(2, 8);

    // Horizontal grid lines & Y labels
    let hGrid = "";
    let yLabels = "";
    yTickVals.forEach((val, i) => {
      const y = padT + (plotH * i) / yTicks;
      hGrid += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"/>`;
      yLabels += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end">${val.toFixed(1)}</text>`;
    });

    // Vertical grid lines & X labels
    let vGrid = "";
    let xLabels = "";
    coords.forEach((c, idx) => {
      if (labelIndices.has(idx)) {
        vGrid += `<line x1="${c.x.toFixed(1)}" y1="${padT}" x2="${c.x.toFixed(1)}" y2="${padT + plotH}"/>`;
        xLabels += `<text x="${c.x.toFixed(1)}" y="${H - 8}" text-anchor="middle">${escapeHtml(c.point.label)}</text>`;
      }
    });

    // Target dashed line (optional)
    let targetLineSvg = "";
    if (showTargetLine && targetWeight && targetWeight >= yMin && targetWeight <= yMax) {
      const ty = getY(targetWeight);
      targetLineSvg = `
        <line x1="${padL}" y1="${ty.toFixed(1)}" x2="${W - padR}" y2="${ty.toFixed(1)}"
              stroke="#20b879" stroke-width="1.6" stroke-dasharray="6 5" opacity="0.85"/>
        <rect x="${padL + 6}" y="${(ty - 20).toFixed(1)}" width="86" height="19" rx="6" fill="#e9f8f1"/>
        <text x="${padL + 49}" y="${(ty - 7).toFixed(1)}" fill="#1a8a5e" font-size="11" font-weight="700" text-anchor="middle">目标 ${targetWeight.toFixed(1)} kg</text>
      `;
    }

    // Line & area paths
    const linePath = coords
      .map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
      .join(" ");
    const areaPath =
      points.length > 1
        ? `${linePath} L${coords[coords.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L${coords[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`
        : "";

    // Dots
    const dotR = points.length > 35 ? 3 : 4.5;
    const dotsSvg = coords
      .map((c, idx) => {
        const isLast = idx === coords.length - 1;
        const r = isLast ? dotR + 1.2 : dotR;
        return `<circle class="chart-dot" data-idx="${idx}" cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="${r}" style="cursor:pointer"/>`;
      })
      .join("");

    // Latest badge
    const last = coords[coords.length - 1];
    const badgeW = 72;
    const badgeH = 26;
    const badgeX = Math.max(padL, Math.min(W - padR - badgeW, last.x - badgeW / 2));
    const badgeY = last.y > padT + 38 ? last.y - 38 : last.y + 14;

    const svgHtml = `
      <svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="体重趋势图">
        <defs>
          <linearGradient id="${gradientId}" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stop-color="#4389ff" stop-opacity=".20"/>
            <stop offset="100%" stop-color="#4389ff" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <g stroke="#e8edf7" stroke-width="1">${hGrid}${vGrid}</g>
        <g fill="#72809d" font-size="12">${yLabels}${xLabels}</g>
        ${targetLineSvg}
        ${areaPath ? `<path d="${areaPath}" fill="url(#${gradientId})"/>` : ""}
        ${points.length > 1 ? `<path d="${linePath}" fill="none" stroke="#2878f6" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>` : ""}
        <g fill="#2878f6" stroke="#fff" stroke-width="2">${dotsSvg}</g>
        <rect x="${badgeX.toFixed(1)}" y="${badgeY.toFixed(1)}" width="${badgeW}" height="${badgeH}" rx="9" fill="#2878f6"/>
        <text x="${(badgeX + badgeW / 2).toFixed(1)}" y="${(badgeY + 17).toFixed(1)}" fill="#fff" font-size="12" text-anchor="middle" font-weight="700">${Number(last.point.weight).toFixed(1)} kg</text>
      </svg>
      <div class="chart-tooltip"></div>
    `;

    container.innerHTML = svgHtml;

    // Bind hover tooltip on dots
    const tooltip = container.querySelector(".chart-tooltip");
    const svg = container.querySelector("svg");
    container.querySelectorAll(".chart-dot").forEach((dot) => {
      dot.addEventListener("mouseenter", () => {
        const idx = Number(dot.getAttribute("data-idx"));
        const c = coords[idx];
        const svgRect = svg.getBoundingClientRect();
        const pxX = (c.x / W) * svgRect.width;
        const pxY = (c.y / H) * svgRect.height;
        const noteLine = c.point.note ? `<div style="opacity:.85;margin-top:2px">${escapeHtml(c.point.note)}</div>` : "";
        tooltip.innerHTML = `<strong>${Number(c.point.weight).toFixed(1)} kg</strong> · ${escapeHtml(c.point.display_date)}${noteLine}`;
        tooltip.style.left = `${pxX}px`;
        tooltip.style.top = `${pxY}px`;
        tooltip.classList.add("visible");
      });
      dot.addEventListener("mouseleave", () => {
        tooltip.classList.remove("visible");
      });
    });
  }

  /**
   * Initialize any trend chart widget with range tabs.
   */
  function initTrendWidgets() {
    document.querySelectorAll("[data-trend-widget]").forEach((widget) => {
      const container = widget.querySelector(".chart-wrap");
      const tabs = widget.querySelectorAll(".tabs button");
      const showTargetLine = widget.getAttribute("data-show-target") === "true";
      const initialScript = widget.querySelector("script[type='application/json']");

      if (initialScript) {
        try {
          const initialData = JSON.parse(initialScript.textContent);
          renderWeightChart(container, initialData, { showTargetLine });
        } catch (err) {
          console.error("Failed to parse initial chart data", err);
        }
      }

      tabs.forEach((btn) => {
        btn.addEventListener("click", async () => {
          const range = btn.getAttribute("data-range");
          tabs.forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          try {
            const resp = await fetch(`/api/trend?range=${encodeURIComponent(range)}`);
            if (!resp.ok) throw new Error("Network error");
            const data = await resp.json();
            renderWeightChart(container, data, { showTargetLine });
          } catch (err) {
            console.error("Trend fetch failed:", err);
          }
        });
      });
    });
  }

  /**
   * Quick-record modal in base.html
   */
  function initQuickModal() {
    const backdrop = document.getElementById("quickRecordModal");
    if (!backdrop) return;

    const openBtns = document.querySelectorAll("[data-open-quick-record]");
    const closeBtns = backdrop.querySelectorAll("[data-close-modal]");
    const form = backdrop.querySelector("form");
    const errBox = backdrop.querySelector(".modal-error");

    const open = () => {
      errBox.style.display = "none";
      backdrop.classList.add("open");
      const wInput = form.querySelector("input[name='weight']");
      if (wInput) setTimeout(() => wInput.focus(), 60);
    };
    const close = () => backdrop.classList.remove("open");

    openBtns.forEach((b) => b.addEventListener("click", open));
    closeBtns.forEach((b) => b.addEventListener("click", close));
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) close();
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errBox.style.display = "none";
      const payload = {
        record_date: form.record_date.value,
        weight: form.weight.value,
        body_fat: form.body_fat.value,
        note: form.note.value,
      };
      try {
        const resp = await fetch("/api/records", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const res = await resp.json();
        if (!resp.ok || !res.ok) {
          errBox.textContent = res.error || "保存失败，请检查输入";
          errBox.style.display = "block";
          return;
        }
        window.location.reload();
      } catch (err) {
        errBox.textContent = "网络异常，请重试";
        errBox.style.display = "block";
      }
    });
  }

  /**
   * History page edit modal & delete buttons
   */
  function initHistoryActions() {
    const editModal = document.getElementById("editRecordModal");
    if (editModal) {
      const form = editModal.querySelector("form");
      const errBox = editModal.querySelector(".modal-error");
      const close = () => editModal.classList.remove("open");

      editModal.querySelectorAll("[data-close-modal]").forEach((b) =>
        b.addEventListener("click", close)
      );
      editModal.addEventListener("click", (e) => {
        if (e.target === editModal) close();
      });

      document.querySelectorAll("[data-edit-record]").forEach((btn) => {
        btn.addEventListener("click", () => {
          errBox.style.display = "none";
          form.record_id.value = btn.dataset.id;
          form.record_date.value = btn.dataset.date;
          form.weight.value = btn.dataset.weight;
          form.body_fat.value = btn.dataset.bodyFat || "";
          form.note.value = btn.dataset.note || "";
          editModal.classList.add("open");
        });
      });

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        errBox.style.display = "none";
        const id = form.record_id.value;
        try {
          const resp = await fetch(`/api/records/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              record_date: form.record_date.value,
              weight: form.weight.value,
              body_fat: form.body_fat.value,
              note: form.note.value,
            }),
          });
          const res = await resp.json();
          if (!resp.ok || !res.ok) {
            errBox.textContent = res.error || "更新失败";
            errBox.style.display = "block";
            return;
          }
          window.location.reload();
        } catch (err) {
          errBox.textContent = "网络异常，请重试";
          errBox.style.display = "block";
        }
      });
    }

    document.querySelectorAll("[data-delete-record]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id;
        const dt = btn.dataset.date;
        if (!confirm(`确定要删除 ${dt} 的这条体重记录吗？`)) return;
        try {
          const resp = await fetch(`/api/records/${id}`, { method: "DELETE" });
          if (resp.ok) {
            window.location.reload();
          } else {
            alert("删除失败，请重试");
          }
        } catch (err) {
          alert("网络异常，请重试");
        }
      });
    });
  }

  /**
   * Avatar picker on Settings page
   */
  function initAvatarPicker() {
    const input = document.getElementById("avatarInput");
    if (!input) return;
    document.querySelectorAll(".avatar-option").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".avatar-option").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");
        input.value = btn.dataset.avatar;
      });
    });
  }

  /**
   * Live BMI & delta preview on Record page
   */
  function initRecordLivePreview() {
    const weightInput = document.getElementById("recordWeightInput");
    const previewEl = document.getElementById("recordLivePreview");
    if (!weightInput || !previewEl) return;

    const heightCm = Number(previewEl.dataset.height || 170);
    const prevWeight = Number(previewEl.dataset.prevWeight || 0);
    const targetWeight = Number(previewEl.dataset.targetWeight || 65);
    const bmiOut = document.getElementById("previewBmi");
    const deltaOut = document.getElementById("previewDelta");
    const remainOut = document.getElementById("previewRemain");

    function update() {
      const w = parseFloat(weightInput.value);
      if (Number.isNaN(w) || w <= 0) {
        bmiOut.textContent = "--";
        deltaOut.textContent = "--";
        remainOut.textContent = "--";
        return;
      }
      const hm = heightCm / 100;
      const bmi = (w / (hm * hm)).toFixed(1);
      bmiOut.textContent = bmi;
      if (prevWeight > 0) {
        const diff = (w - prevWeight).toFixed(1);
        deltaOut.textContent = Number(diff) > 0 ? `+${diff} kg` : `${diff} kg`;
      } else {
        deltaOut.textContent = "首条记录";
      }
      const rem = Math.abs(w - targetWeight).toFixed(1);
      remainOut.textContent = `${rem} kg`;
    }

    weightInput.addEventListener("input", update);
    update();
  }

  /**
   * Admin user management modals & actions
   */
  function initAdminUserActions() {
    const createModal = document.getElementById("createUserModal");
    if (createModal) {
      const form = createModal.querySelector("form");
      const errBox = createModal.querySelector(".modal-error");
      const close = () => createModal.classList.remove("open");

      document.querySelectorAll("[data-open-create-user]").forEach((btn) =>
        btn.addEventListener("click", () => {
          errBox.style.display = "none";
          form.reset();
          createModal.classList.add("open");
        })
      );
      createModal.querySelectorAll("[data-close-modal]").forEach((b) =>
        b.addEventListener("click", close)
      );
      createModal.addEventListener("click", (e) => {
        if (e.target === createModal) close();
      });

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        errBox.style.display = "none";
        try {
          const resp = await fetch("/api/admin/users", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              username: form.username.value,
              nickname: form.nickname.value,
              password: form.password.value,
              role: form.role.value,
            }),
          });
          const res = await resp.json();
          if (!resp.ok || !res.ok) {
            errBox.textContent = res.error || "创建失败";
            errBox.style.display = "block";
            return;
          }
          window.location.reload();
        } catch (err) {
          errBox.textContent = "网络异常，请重试";
          errBox.style.display = "block";
        }
      });
    }

    const editModal = document.getElementById("editUserModal");
    if (editModal) {
      const form = editModal.querySelector("form");
      const errBox = editModal.querySelector(".modal-error");
      const close = () => editModal.classList.remove("open");

      editModal.querySelectorAll("[data-close-modal]").forEach((b) =>
        b.addEventListener("click", close)
      );
      editModal.addEventListener("click", (e) => {
        if (e.target === editModal) close();
      });

      document.querySelectorAll("[data-admin-edit-user]").forEach((btn) => {
        btn.addEventListener("click", () => {
          errBox.style.display = "none";
          const isSelf = btn.dataset.isSelf === "1";
          form.user_id.value = btn.dataset.id;
          form.username_display.value = "@" + btn.dataset.username;
          form.nickname.value = btn.dataset.nickname;
          form.role.value = btn.dataset.role;
          form.is_active.value = btn.dataset.active;
          form.new_password.value = "";
          form.role.disabled = isSelf;
          form.is_active.disabled = isSelf;
          editModal.classList.add("open");
        });
      });

      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        errBox.style.display = "none";
        const id = form.user_id.value;
        try {
          const resp = await fetch(`/api/admin/users/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              nickname: form.nickname.value,
              role: form.role.value,
              is_active: Number(form.is_active.value),
              new_password: form.new_password.value,
            }),
          });
          const res = await resp.json();
          if (!resp.ok || !res.ok) {
            errBox.textContent = res.error || "保存失败";
            errBox.style.display = "block";
            return;
          }
          window.location.reload();
        } catch (err) {
          errBox.textContent = "网络异常，请重试";
          errBox.style.display = "block";
        }
      });
    }

    document.querySelectorAll("[data-admin-toggle-user]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id;
        const username = btn.dataset.username;
        const nextActive = Number(btn.dataset.nextActive);
        const label = nextActive ? "启用" : "禁用";
        if (!confirm(`确定要${label}用户 @${username} 吗？`)) return;
        try {
          const resp = await fetch(`/api/admin/users/${id}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ is_active: nextActive }),
          });
          const res = await resp.json();
          if (resp.ok && res.ok) {
            window.location.reload();
          } else {
            alert(res.error || "操作失败");
          }
        } catch (err) {
          alert("网络异常，请重试");
        }
      });
    });

    document.querySelectorAll("[data-admin-delete-user]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id;
        const username = btn.dataset.username;
        if (!confirm(`确定要永久删除用户 @${username} 及其所有体重记录吗？此操作不可撤销！`)) return;
        try {
          const resp = await fetch(`/api/admin/users/${id}`, { method: "DELETE" });
          const res = await resp.json();
          if (resp.ok && res.ok) {
            window.location.reload();
          } else {
            alert(res.error || "删除失败");
          }
        } catch (err) {
          alert("网络异常，请重试");
        }
      });
    });
  }

  function openModal(el) {
    el.classList.add("open");
    el.setAttribute("aria-hidden", "false");
  }

  function closeModal(el) {
    el.classList.remove("open");
    el.setAttribute("aria-hidden", "true");
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach(closeModal);
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    initTrendWidgets();
    initQuickModal();
    initHistoryActions();
    initAvatarPicker();
    initRecordLivePreview();
    initAdminUserActions();
  });
})();
