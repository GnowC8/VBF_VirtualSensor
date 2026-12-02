const el = (id) => document.getElementById(id);

let currentRunId = null;
let currentMode = null;
let currentStatus = "idle";
let currentSeq = -1;
let bufferStats = { oldest_sequence: -1, latest_sequence: -1, buffered_frames: 0 };
let ws = null;

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
  return data;
}

function setBanner(id, text) {
  const node = el(id);
  if (!text) {
    node.classList.add("hidden");
    node.textContent = "";
  } else {
    node.textContent = text;
    node.classList.remove("hidden");
  }
}

function updateButtons() {
  const active = ["created", "running", "paused"].includes(currentStatus);
  el("btn-start").disabled = active;
  el("yaml-editor").disabled = active;
  el("cfg-lock-badge").textContent = active ? "locked (active run)" : "editable";
  el("btn-pause").disabled = !active || currentStatus === "paused";
  el("btn-resume").disabled = !active || (currentStatus !== "paused" && currentMode !== "mindvision");
  el("btn-step").disabled = !active || currentMode === "mindvision";
  el("btn-stop").disabled = !active;
  el("btn-save").disabled = !currentRunId;

  const hasBuf = bufferStats.buffered_frames > 0;
  el("btn-prev-buf").disabled = !hasBuf || currentSeq <= bufferStats.oldest_sequence;
  el("btn-next-buf").disabled = !hasBuf || currentSeq >= bufferStats.latest_sequence;
}

function renderStatus(st) {
  currentStatus = st.status;
  currentMode = st.mode;
  el("run-id-pill").textContent = st.run_id.slice(0, 8);
  el("run-status-pill").textContent = st.preview_paused ? "preview_paused" : st.status;
  el("run-mode-pill").textContent = st.mode;

  el("cnt-total").textContent = st.counts.total;
  el("cnt-ok").textContent = st.counts.ok;
  el("cnt-ng").textContent = st.counts.ng;
  el("cnt-unknown").textContent = st.counts.unknown;

  const proc = st.processing_duration_s != null ? `${st.processing_duration_s.toFixed(3)}s` : "-";
  el("timing-meta").textContent = `frames: ${st.frames_processed} | processing: ${proc} | elapsed: ${st.elapsed_s.toFixed(3)}s`;
  el("event-count").textContent = st.event_count;

  const list = el("event-list");
  list.innerHTML = (st.recent_events || [])
    .slice()
    .reverse()
    .map((ev) => `<div class="event-row">[seq ${ev.sequence}] ${ev.event_type} track=${ev.track_id} ${ev.outcome || ev.classification || ""}</div>`)
    .join("");

  bufferStats = st.buffer || bufferStats;
  el("buffer-meta").textContent = `buffer: ${bufferStats.buffered_frames} [${bufferStats.oldest_sequence}..${bufferStats.latest_sequence}]`;
  setBanner("error-banner", st.error || (st.event_limit_reached ? "Stopped: in-memory event limit reached." : ""));
  updateButtons();
}

function drawSnapshot(payload) {
  const meta = payload.metadata;
  currentSeq = meta.sequence;
  el("frame-meta").textContent = `run=${meta.run_id.slice(0, 8)} | seq=${meta.sequence} | t=${meta.source_time_s.toFixed(3)}s (${meta.timestamp_basis}) | ${meta.geometry.width}x${meta.geometry.height}`;

  const canvas = el("frame-canvas");
  const ctx = canvas.getContext("2d");
  const img = new Image();
  img.onload = () => {
    canvas.width = meta.geometry.width;
    canvas.height = meta.geometry.height;
    ctx.drawImage(img, 0, 0);

    const ov = meta.overlay || {};
    if (ov.trap) {
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2;
      ctx.strokeRect(ov.trap.x_min, ov.trap.y_min, ov.trap.x_max - ov.trap.x_min, ov.trap.y_max - ov.trap.y_min);
    }
    if (ov.passage) {
      ctx.strokeStyle = "#22c55e";
      ctx.lineWidth = 2;
      ctx.beginPath();
      if (ov.passage.axis === "x") {
        ctx.moveTo(ov.passage.position, 0);
        ctx.lineTo(ov.passage.position, canvas.height);
      } else {
        ctx.moveTo(0, ov.passage.position);
        ctx.lineTo(canvas.width, ov.passage.position);
      }
      ctx.stroke();
    }
    for (const det of meta.detections || []) {
      const b = det.box;
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(b.x_min, b.y_min, b.x_max - b.x_min, b.y_max - b.y_min);
    }
    for (const trk of meta.tracks || []) {
      const b = trk.box;
      ctx.strokeStyle = trk.evidence === "observed" ? "#a855f7" : "#94a3b8";
      ctx.lineWidth = 2;
      ctx.strokeRect(b.x_min, b.y_min, b.x_max - b.x_min, b.y_max - b.y_min);
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "12px monospace";
      ctx.fillText(`${trk.track_id} (${trk.evidence})`, b.x_min + 2, Math.max(12, b.y_min - 4));
    }
  };
  img.src = `data:image/jpeg;base64,${payload.image_b64}`;
  updateButtons();
}

function connectWs(runId) {
  if (ws) ws.close();
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/runs/${runId}`);
  ws.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    if (msg.type === "frame") drawSnapshot(msg);
    if (msg.type === "status") renderStatus(msg.status);
  };
}

let devBootId = null;

function connectDevReload() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const sock = new WebSocket(`${proto}://${location.host}/ws/dev-reload`);
  sock.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    if (msg.type === "hello") {
      if (devBootId && devBootId !== msg.boot_id) location.reload();
      devBootId = msg.boot_id;
    } else if (msg.type === "reload") {
      location.reload();
    }
  };
  sock.onclose = () => setTimeout(connectDevReload, 800);
}

async function init() {
  const [def, health] = await Promise.all([api("/api/configs/default"), api("/api/health")]);
  el("yaml-editor").value = def.yaml;
  updateButtons();
  if (health.dev_reload) connectDevReload();
}

el("btn-validate").onclick = async () => {
  try {
    const res = await api("/api/configs/validate", { method: "POST", body: JSON.stringify({ yaml: el("yaml-editor").value }) });
    el("cfg-msg").textContent = `Valid (${res.source_kind})`;
  } catch (e) {
    el("cfg-msg").textContent = `Invalid: ${e.message}`;
  }
};

el("btn-start").onclick = async () => {
  setBanner("error-banner", "");
  setBanner("save-banner", "");
  try {
    const res = await api("/api/runs", { method: "POST", body: JSON.stringify({ yaml: el("yaml-editor").value }) });
    currentRunId = res.run_id;
    currentStatus = res.status;
    currentMode = res.mode;
    currentSeq = -1;
    connectWs(currentRunId);
    updateButtons();
  } catch (e) {
    setBanner("error-banner", e.message);
  }
};

el("btn-pause").onclick = async () => {
  await api(`/api/runs/${currentRunId}/pause`, { method: "POST" });
  renderStatus(await api(`/api/runs/${currentRunId}`));
};
el("btn-resume").onclick = async () => {
  await api(`/api/runs/${currentRunId}/resume`, { method: "POST" });
  renderStatus(await api(`/api/runs/${currentRunId}`));
};
el("btn-step").onclick = async () => {
  await api(`/api/runs/${currentRunId}/step`, { method: "POST" });
  setTimeout(async () => {
    renderStatus(await api(`/api/runs/${currentRunId}`));
    try { drawSnapshot(await api(`/api/runs/${currentRunId}/frames/latest`)); } catch {}
  }, 80);
};
el("btn-stop").onclick = async () => {
  await api(`/api/runs/${currentRunId}/stop`, { method: "POST" });
  setTimeout(async () => renderStatus(await api(`/api/runs/${currentRunId}`)), 100);
};
el("btn-save").onclick = async () => {
  try {
    const res = await api(`/api/runs/${currentRunId}/save`, { method: "POST" });
    setBanner("save-banner", `Saved run to ${res.run_dir}`);
  } catch (e) {
    setBanner("error-banner", e.message);
  }
};
el("btn-prev-buf").onclick = async () => {
  if (currentSeq > bufferStats.oldest_sequence) {
    drawSnapshot(await api(`/api/runs/${currentRunId}/frames/${currentSeq - 1}`));
  }
};
el("btn-next-buf").onclick = async () => {
  if (currentSeq < bufferStats.latest_sequence) {
    drawSnapshot(await api(`/api/runs/${currentRunId}/frames/${currentSeq + 1}`));
  }
};

init();
