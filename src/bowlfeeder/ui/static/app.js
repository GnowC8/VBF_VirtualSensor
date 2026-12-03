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
  el('camera-stop').disabled = !active || currentMode !== 'mindvision';
  el('camera-scan').disabled = active;
  el('camera-select').disabled = active;
  el('camera-exposure').disabled = active;
  el('camera-connect').disabled = active || !cameraDevices[Number(el('camera-select').value)]?.reachable || el('camera-select').value === '';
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
  if (st.mode === 'mindvision') el('camera-message').textContent = st.error || (st.status === 'running' ? 'Đang thu ảnh…' : `Camera: ${st.status}`);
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
  ws.onclose=()=>{
    if(['running','paused','created'].includes(currentStatus)){
      el('camera-message').textContent='Preview connection interrupted; waiting for backend.';
      setBanner('error-banner','Preview disconnected. Development channel will detect backend restart.');
    }
  };
  ws.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    if (msg.type === "frame") {
      drawSnapshot(msg);
      if (currentMode === 'mindvision') {
        el('camera-message').textContent = 'Đã kết nối · đang nhận frame trực tiếp';
        const now = performance.now();
        cameraFrameTimes.push(now);
        cameraFrameTimes = cameraFrameTimes.filter(t => now - t < 2000);
        const fps = cameraFrameTimes.length > 1 ? (cameraFrameTimes.length - 1) * 1000 / (now - cameraFrameTimes[0]) : 0;
        el('camera-stats').textContent = `${el('frame-meta').textContent} · FPS hiển thị: ${fps.toFixed(1)}`;
      }
    }
    if (msg.type === "status") renderStatus(msg.status);
  };
}

let devBootId = null;
let devReloadTimer = null;
let devConfigBaseline = '';

function rememberDevelopmentState() {
  const controls = {};
  document.querySelectorAll('input[id],select[id],textarea[id]').forEach(n => {
    if (n.type !== 'file') controls[n.id] = {value:n.value, checked:n.checked};
  });
  const state = {controls, runId:currentRunId, cameraDevices, cameraSdkPath,
    dataset: typeof getDevelopmentDatasetState === 'function' ? getDevelopmentDatasetState() : null};
  try { sessionStorage.setItem('bowlfeeder-development', JSON.stringify(state)); }
  catch { setBanner('error-banner','Development state exceeds browser storage; some drafts may not survive reload.'); }
}

async function restoreDevelopmentState() {
  let saved;
  try { saved=JSON.parse(sessionStorage.getItem('bowlfeeder-development') || 'null'); }
  catch { saved=null; }
  if (saved) {
    cameraDevices=saved.cameraDevices || [];cameraSdkPath=saved.cameraSdkPath || '';
    const selector=el('camera-select');
    selector.replaceChildren(new Option('Chọn camera',''));
    for (const d of cameraDevices) selector.add(new Option(`${d.name} · ${d.ip || d.port}`,d.index));
    for (const [id,v] of Object.entries(saved.controls || {})) {
      const node=el(id); if(node && node.type!=='file'){node.value=v.value;if(node.type==='checkbox')node.checked=v.checked;}
    }
    if(saved.dataset && typeof restoreDevelopmentDatasetState==='function') {
      try { await restoreDevelopmentDatasetState(saved.dataset); }
      catch { setBanner('error-banner','Offline session no longer available after backend restart; reopen the source.'); }
    }
    sessionStorage.removeItem('bowlfeeder-development');
  }
  const state=await api('/api/session');
  if(state.run){
    currentRunId=state.run.run_id;renderStatus(state.run);
    if(['running','paused','created'].includes(state.run.status)){
      connectWs(currentRunId);el('image-viewer').hidden=false;
    }
  } else if(saved?.runId){
    currentRunId=null;currentStatus='idle';currentMode=null;
    el('camera-message').textContent='Backend restarted. Camera released; connect explicitly to resume.';
    setBanner('error-banner','Backend restarted; the previous run ended. Camera is not automatically reopened.');
    updateButtons();
  }
}

async function developmentChange(files) {
  // Script/markup changes require live reload in this vanilla-JS application.
  if(files.some(f=>/\.(html|js|ts)$/.test(f))){
    rememberDevelopmentState();location.reload();return;
  }
  for(const file of files){
    if(file.endsWith('.css')){
      for(const link of document.querySelectorAll('link[rel="stylesheet"]')){
        if(new URL(link.href).pathname!==`/${file}`)continue;
        const next=link.cloneNode();next.href=`/${file}?v=${Date.now()}`;
        next.onload=()=>link.remove();next.onerror=()=>next.remove();link.after(next);
      }
    } else if(/\.(json|yaml|yml)$/.test(file)){
      try{
        const data=await api(`/api/development/data?path=${encodeURIComponent(file)}`);
        if(file==='configs/synthetic.yaml' && el('yaml-editor').value===devConfigBaseline && !['running','paused','created'].includes(currentStatus)){
          el('yaml-editor').value=data.text;devConfigBaseline=data.text;
        }
        document.dispatchEvent(new CustomEvent('development:data-changed',{detail:data}));
        el('cfg-msg').textContent=`Updated: ${file} (active run configuration unchanged)`;
      }catch(e){setBanner('error-banner',`Development data: ${e.message}`);}
    } else {
      document.querySelectorAll('img[src],link[rel="icon"]').forEach(node=>{
        const attr=node.tagName==='IMG'?'src':'href', value=node.getAttribute(attr);
        if(value && new URL(value,location.href).pathname===`/${file}`)node.setAttribute(attr,`/${file}?v=${Date.now()}`);
      });
      // Refresh assets referenced through CSS (backgrounds, fonts) as well.
      for(const link of document.querySelectorAll('link[rel="stylesheet"]'))link.href=link.href.split('?')[0]+`?v=${Date.now()}`;
    }
  }
}

function connectDevReload() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const sock = new WebSocket(`${proto}://${location.host}/ws/dev-reload`);
  sock.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    if (msg.type === "hello") {
      if (devBootId && devBootId !== msg.boot_id) {
        if(ws){ws.onclose=null;ws.close();ws=null;}
        currentRunId=null;currentStatus='idle';currentMode=null;
        el('run-status-pill').textContent='idle';
        el('camera-message').textContent='Backend restarted. Camera released; connect explicitly to resume.';
        setBanner('error-banner','Backend reconnected. Previous acquisition stopped; reconnect camera explicitly.');
        updateButtons();
        document.dispatchEvent(new CustomEvent('development:backend-restarted'));
      }
      devBootId = msg.boot_id;
    } else if (msg.type === "change") {
      clearTimeout(devReloadTimer);
      devReloadTimer=setTimeout(()=>developmentChange(msg.files),100);
    }
  };
  sock.onclose = () => setTimeout(connectDevReload, 800);
}

async function init() {
  const [def, health] = await Promise.all([api("/api/configs/default"), api("/api/health")]);
  el("yaml-editor").value = def.yaml;
  devConfigBaseline=def.yaml;
  updateButtons();
  if (health.dev_reload) {
    await restoreDevelopmentState();
    connectDevReload();
  }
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

let cameraDevices = [];
let cameraSdkPath = '';
let cameraFrameTimes = [];
el('camera-scan').onclick = async () => {
  el('camera-scan').disabled = true;
  el('camera-connect').disabled = true;
  cameraDevices = [];
  el('camera-select').replaceChildren(new Option('Chọn camera', ''));
  el('camera-message').textContent = 'Đang tìm camera và kiểm tra kết nối…';
  try {
    const result = await api('/api/cameras');
    cameraDevices = result.devices; cameraSdkPath = result.sdk_path;
    for (const d of cameraDevices) {
      const option = new Option(`${d.name} · ${d.ip || d.port} · ${d.reachable ? 'Có kết nối' : d.error || 'Không liên lạc được'}`, d.index);
      option.disabled = !d.reachable;
      el('camera-select').add(option);
    }
    el('camera-message').textContent = cameraDevices.length ? 'Chọn camera có kết nối để mở.' : 'Không tìm thấy camera. Kiểm tra nguồn, cáp và driver.';
  } catch (e) { el('camera-message').textContent = e.message; }
  finally { updateButtons(); }
};
el('camera-select').onchange = updateButtons;
el('camera-connect').onclick = async () => {
  el('camera-connect').disabled = true;
  el('camera-message').textContent = 'Đang kiểm tra lại kết nối và mở camera…';
  try {
    const exposure = el('camera-exposure').value;
    if (exposure && (!Number.isFinite(Number(exposure)) || Number(exposure) <= 0)) throw Error('Phơi sáng phải lớn hơn 0');
    const config = {schema_version:2, source:{kind:'mindvision', sdk_path:cameraSdkPath, camera_index:Number(el('camera-select').value)},runtime:{max_consecutive_timeouts:5},logging:{level:'INFO'}};
    if (exposure) config.source.exposure_us = Number(exposure);
    const text = JSON.stringify(config); // JSON is valid YAML; no file is written.
    const res = await api('/api/runs', {method:'POST',body:JSON.stringify({yaml:text})});
    currentRunId=res.run_id;currentStatus=res.status;currentMode=res.mode;currentSeq=-1;
    cameraFrameTimes=[];el('yaml-editor').value=text;
    el('image-viewer').hidden=false;
    connectWs(currentRunId);
  } catch(e) { el('camera-message').textContent=e.message; }
  finally { updateButtons(); }
};
el('camera-stop').onclick = async () => {
  try {
    await api(`/api/runs/${currentRunId}/stop`,{method:'POST'});
    renderStatus(await api(`/api/runs/${currentRunId}`));
  } catch(e) { el('camera-message').textContent=e.message; }
};
init();
