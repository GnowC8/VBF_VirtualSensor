// Human labels in source coordinates. No labels are inferred or marked as ground truth.
let labelMedia = null, labelFrame = null, labelImage = null, labels = [], dragStart = null;
const labelCanvas = el('frame-canvas');
const labelMessage = text => { el('label-message').textContent = text; };
const sourcePoint = event => {
  const r = labelCanvas.getBoundingClientRect();
  return [Math.round(Math.max(0, Math.min(labelCanvas.width, (event.clientX-r.left)*labelCanvas.width/r.width))),
          Math.round(Math.max(0, Math.min(labelCanvas.height, (event.clientY-r.top)*labelCanvas.height/r.height)))];
};
function paintLabels(preview) {
  if (!labelImage) return;
  const ctx = labelCanvas.getContext('2d');
  ctx.drawImage(labelImage, 0, 0);
  for (const ann of [...labels, ...(preview ? [preview] : [])]) {
    const [x1,y1,x2,y2] = ann.box;
    ctx.strokeStyle = {phoi:'#38bdf8',track:'#a855f7',trap:'#f59e0b',roi:'#22c55e'}[ann.label];
    ctx.lineWidth = 3; ctx.strokeRect(x1,y1,x2-x1,y2-y1);
    ctx.font='22px sans-serif'; ctx.fillStyle=ctx.strokeStyle; ctx.fillText(ann.label,x1,Math.max(24,y1-6));
  }
  ctx.strokeStyle='#ff4466'; ctx.beginPath();
  const p=Number(el('line-position').value);
  if (el('line-axis').value==='x') {ctx.moveTo(p,0);ctx.lineTo(p,labelCanvas.height);}
  else {ctx.moveTo(0,p);ctx.lineTo(labelCanvas.width,p);}
  ctx.stroke();
}
function rectangle(a,b) {return {label:el('label-type').value,box:[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])]};}
labelCanvas.addEventListener('pointerdown',event=>{
  if (!labelFrame || ['running','paused','created'].includes(currentStatus)) return;
  dragStart=sourcePoint(event);labelCanvas.setPointerCapture(event.pointerId);
});
labelCanvas.addEventListener('pointermove',event=>{if(dragStart)paintLabels(rectangle(dragStart,sourcePoint(event)));});
labelCanvas.addEventListener('pointerup',event=>{
  if(!dragStart)return;
  const ann=rectangle(dragStart,sourcePoint(event));dragStart=null;
  if(ann.box[2]-ann.box[0]>=8 && ann.box[3]-ann.box[1]>=8)labels.push(ann);
  paintLabels();labelMessage(`${labels.length} nhãn thủ công trên frame ${labelFrame.sequence}.`);
});
async function loadLabelFrame(){
  if(!labelMedia)throw Error('Chọn video trước');
  if(['running','paused','created'].includes(currentStatus))throw Error('Dừng run trước khi gán nhãn');
  if(ws){ws.close();ws=null;}
  if(labels.length && !confirm('Nhãn trên frame hiện tại sẽ được bỏ khỏi màn hình. Bạn đã lưu nhãn chưa?'))return;
  labelMessage('Đang đọc video qua Pipeline…');
  const sequence=Number(el('label-seq').value);
  labelFrame=await api(`/api/offline/${labelMedia}/frame?sequence=${sequence}`);
  labels=[];labelImage=new Image();
  labelImage.onload=()=>{labelCanvas.width=labelFrame.width;labelCanvas.height=labelFrame.height;paintLabels();};
  labelImage.src=`data:image/jpeg;base64,${labelFrame.image_b64}`;
  labelMessage(`Frame ${sequence} · ${labelFrame.width} × ${labelFrame.height}. Kéo chuột vẽ phôi mẫu; ROI/trap tùy chọn.`);
}
function guard(action){return async()=>{try{await action();}catch(e){labelMessage(`Lỗi: ${e.message}`);}};}
el('video-open').onclick=guard(async()=>{
  const result=await api('/api/offline/media',{method:'POST',body:JSON.stringify({path:el('video-path').value})});
  labelMedia=result.media_id;await loadLabelFrame();
});
el('video-upload').onclick=guard(async()=>{
  const file=el('video-file').files[0];if(!file)throw Error('Chọn file video');
  labelMessage('Đang upload vào bộ dữ liệu local…');
  const response=await fetch(`/api/offline/upload?name=${encodeURIComponent(file.name)}`,{method:'POST',body:file});
  const data=await response.json();if(!response.ok)throw Error(data.detail);
  labelMedia=data.media_id;await loadLabelFrame();
});
el('video-frame').onclick=guard(loadLabelFrame);
el('label-undo').onclick=()=>{labels.pop();paintLabels();};
el('line-position').oninput=()=>paintLabels();el('line-axis').onchange=()=>paintLabels();
el('label-prepare').onclick=guard(async()=>{
  if(!labelFrame)throw Error('Tải frame và vẽ phôi mẫu trước');
  if(['running','paused','created'].includes(currentStatus))throw Error('Dừng run trước khi thay cấu hình');
  const result=await api(`/api/offline/${labelMedia}/prepare`,{method:'POST',body:JSON.stringify({
    sequence:labelFrame.sequence,annotations:labels,axis:el('line-axis').value,
    position:Number(el('line-position').value),direction:el('line-direction').value,
    threshold:Number(el('template-threshold').value),max_frames:Number(el('test-frames').value)
  })});
  el('yaml-editor').value=result.yaml;
  labelMessage(`Đã lưu nhãn: ${result.directory}. Bấm Start New Run để thử đếm. Chưa có ground truth.`);
});
el('label-save').onclick=guard(async()=>{
  if(!labelFrame)throw Error('Tải frame trước');
  const result=await api(`/api/offline/${labelMedia}/labels`,{method:'POST',body:JSON.stringify({
    sequence:labelFrame.sequence,annotations:labels,position:0
  })});
  labelMessage(`Đã lưu ${result.labels} nhãn thủ công: ${result.directory}. Chưa huấn luyện model.`);
});
