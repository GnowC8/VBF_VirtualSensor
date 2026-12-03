// Human-authored labels. Dataset operations do not start training or measurement runs.
let labelMedia=null, labelFrame=null, labelImage=null, labels=[], dragStart=null;
let selectedVideo=null, activeAsset=null, assetList=[], labelDrafts=new Map();
const labelCanvas=el('frame-canvas');
const labelMessage=text=>{el('label-message').textContent=text;};
const guard=action=>async()=>{try{await action();}catch(e){labelMessage(`Lỗi: ${e.message}`);}};
const activeRun=()=>['running','paused','created'].includes(currentStatus);
let workspacePage='home', approvedStorage=null;
const pageNames={home:'Trang chủ',camera:'Online · Camera',data:'Offline · Video / Ảnh',annotate:'Gán nhãn',run:'Chạy thuật toán',extract:'Extract frames'};
function navigateWorkspace(page){
  if(!pageNames[page])page='home';workspacePage=page;
  el('workspace-title').textContent=pageNames[page];
  el('workspace-breadcrumb').textContent=page==='extract'?'Tools / Extract frames':'Workspace';
  document.querySelectorAll('.menu-link').forEach(b=>b.classList.toggle('active',b.dataset.page===page));
  el('tools-menu').open=false;
  el('home-panel').hidden=page!=='home';
  el('camera-panel').hidden=page!=='camera';
  el('storage-panel').hidden=!['data','extract','annotate'].includes(page);
  el('import-panel').hidden=!['data','extract'].includes(page);
  el('extraction-panel').hidden=page!=='extract';
  el('annotation-panel').hidden=!['data','extract','annotate'].includes(page);
  el('counting-tools').hidden=page!=='run';
  el('run-controls').hidden=page!=='run';el('run-sidebar').hidden=page!=='run';
  el('image-viewer').hidden=page==='home'||(page==='extract'&&!labelFrame);
  el('frame-inspector').hidden=page!=='run';
  el('workspace-layout').classList.toggle('dataset-layout',page!=='run');
  el('extract-run').disabled=!selectedVideo;
  history.replaceState(null,'',`#${page}`);
}
document.querySelectorAll('[data-page]').forEach(button=>button.addEventListener('click',()=>navigateWorkspace(button.dataset.page)));
function storagePreview(){
  const root=el('dataset-root').value.trim().replace(/[\\/]+$/,'');
  const name=el('dataset-name').value.trim();
  el('storage-preview').textContent=root&&name?
    `${root}/${name}/\nsources/<mã_nguồn>.<đuôi_video>\nimages/<mã_lần_tách>_frame_<số>.jpg hoặc <mã_ảnh>.<đuôi_ảnh>\nannotations/<tên_ảnh>_<mã_lần_lưu>.json\nmanifests/<mã_lần_tách>.json\narchives/<mã_lần_xuất>.zip`:'Chọn thư mục gốc và tên nhóm dữ liệu.';
  approvedStorage=null;el('storage-consent').checked=false;
}
el('dataset-root').oninput=storagePreview;el('dataset-name').oninput=storagePreview;
function assertStorage(){
  if(!approvedStorage)throw Error('Chọn và xác nhận thư mục lưu dữ liệu trước');
}
async function configureStorage(){
  assertIdle();if(!el('storage-consent').checked)throw Error('Duyệt vị trí và các loại file trước khi lưu');
  approvedStorage=await api('/api/offline/storage',{method:'POST',body:JSON.stringify({root:el('dataset-root').value.trim(),dataset:el('dataset-name').value.trim(),confirmed:true})});
  el('storage-status').textContent=`Đã duyệt: ${approvedStorage.directory}. Chưa tạo file cho đến khi bạn upload/tách/lưu.`;
  await refreshDatasets();
}
async function refreshDatasets(){
  const result=await api('/api/offline/datasets');const select=el('saved-datasets');select.replaceChildren(new Option('Chọn nhóm dữ liệu đã có',''));
  for(const item of result.datasets)select.add(new Option(`${item.name} (${item.images} ảnh)`,item.name));
}
el('storage-apply').onclick=guard(configureStorage);
el('dataset-refresh').onclick=guard(async()=>{
  assertStorage();const result=await api('/api/offline/dataset');saveDraft();assetList=result.images;
  for(const asset of assetList)if(asset.annotations)labelDrafts.set(asset.media_id,asset.annotations);
  renderGallery();if(assetList.length)await selectAsset(assetList[0]);
  labelMessage(`Đã mở ${assetList.length} ảnh từ ${result.directory}.`);await refreshDatasets();
});
el('saved-datasets').onchange=guard(async()=>{
  if(!el('saved-datasets').value)return;
  el('dataset-name').value=el('saved-datasets').value;storagePreview();
  el('storage-status').textContent='Đã chọn nhóm có sẵn. Kiểm tra đường dẫn và xác nhận để mở.';
});
function assertIdle(){if(activeRun())throw Error('Dừng run trước khi đổi dữ liệu/gán nhãn');}
function saveDraft(){if(activeAsset)labelDrafts.set(activeAsset.media_id,structuredClone(labels));}
const sourcePoint=event=>{
  const r=labelCanvas.getBoundingClientRect();
  return [Math.round(Math.max(0,Math.min(labelCanvas.width,(event.clientX-r.left)*labelCanvas.width/r.width))),
    Math.round(Math.max(0,Math.min(labelCanvas.height,(event.clientY-r.top)*labelCanvas.height/r.height)))];
};
function paintLabels(preview){
  if(!labelImage)return;
  const ctx=labelCanvas.getContext('2d');ctx.drawImage(labelImage,0,0);
  for(const ann of [...labels,...(preview?[preview]:[])]){
    const [x1,y1,x2,y2]=ann.box;
    ctx.strokeStyle={phoi:'#38bdf8',track:'#a855f7',trap:'#f59e0b',roi:'#22c55e'}[ann.label];
    ctx.lineWidth=Math.max(2,labelCanvas.width/500);ctx.strokeRect(x1,y1,x2-x1,y2-y1);
    ctx.font=`${Math.max(14,labelCanvas.width/65)}px sans-serif`;ctx.fillStyle=ctx.strokeStyle;
    ctx.fillText(ann.label,x1,Math.max(24,y1-6));
  }
  if(el('counting-tools').open){
    ctx.strokeStyle='#ff4466';ctx.beginPath();const p=Number(el('line-position').value);
    if(el('line-axis').value==='x'){ctx.moveTo(p,0);ctx.lineTo(p,labelCanvas.height);}
    else{ctx.moveTo(0,p);ctx.lineTo(labelCanvas.width,p);}ctx.stroke();
  }
}
function rectangle(a,b){return {label:el('label-type').value,box:[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])]};}
labelCanvas.addEventListener('pointerdown',event=>{
  if(!labelFrame||activeRun())return;dragStart=sourcePoint(event);labelCanvas.setPointerCapture(event.pointerId);
});
labelCanvas.addEventListener('pointermove',event=>{if(dragStart)paintLabels(rectangle(dragStart,sourcePoint(event)));});
labelCanvas.addEventListener('pointerup',event=>{
  if(!dragStart)return;const ann=rectangle(dragStart,sourcePoint(event));dragStart=null;
  if(ann.box[2]-ann.box[0]>=2&&ann.box[3]-ann.box[1]>=2)labels.push(ann);
  saveDraft();paintLabels();labelMessage(`${labels.length} nhãn trên ảnh đang chọn · bấm Lưu nhãn ảnh để lưu ra đĩa.`);
});
labelCanvas.addEventListener('pointercancel',()=>{dragStart=null;paintLabels();});
function renderGallery(){
  el('gallery-empty').hidden=assetList.length>0;const gallery=el('frame-gallery');gallery.replaceChildren();
  for(const asset of assetList){
    const button=document.createElement('button');button.className='frame-tile'+(activeAsset?.media_id===asset.media_id?' selected':'');
    const img=document.createElement('img');img.src=asset.url||`/api/offline/${asset.media_id}/image`;img.alt=asset.name;img.loading='lazy';
    const name=document.createElement('span');name.textContent=asset.name;
    button.append(img,name);button.onclick=guard(()=>selectAsset(asset));gallery.append(button);
  }
}
async function selectAsset(asset){
  assertIdle();saveDraft();if(ws){ws.close();ws=null;}
  labelMessage('Đang tải ảnh…');
  const frame=await api(`/api/offline/${asset.media_id}/frame`);
  const image=new Image();image.src=`data:image/jpeg;base64,${frame.image_b64}`;await image.decode();
  activeAsset=asset;labelMedia=asset.media_id;labelFrame=frame;labelImage=image;
  labels=structuredClone(labelDrafts.get(asset.media_id)||[]);dragStart=null;
  labelCanvas.width=frame.width;labelCanvas.height=frame.height;
  el('image-viewer').hidden=false;
  el('annotation-tools').hidden=false;
  el('annotation-source').textContent=`${asset.name} · ${frame.width} × ${frame.height}`;
  el('image-download').href=`/api/offline/${asset.media_id}/image`;el('image-download').hidden=false;
  el('labels-download').hidden=true;
  el('frame-meta').textContent=`Ảnh gán nhãn · ${asset.name}`;
  paintLabels();renderGallery();labelMessage('Chọn loại nhãn rồi kéo chuột trên ảnh để vẽ hộp.');
}
async function acceptMedia(data){
  if(data.kind==='video'){
    selectedVideo=data;navigateWorkspace('extract');el('selected-video').textContent=data.name;
    el('extract-message').textContent='Chọn chế độ tách frame bên dưới.';el('frames-download').hidden=true;
    el('source-message').textContent=`Đã thêm video: ${data.name}. Tiếp tục ở bước 02.`;
  }else{
    assetList.push(data);renderGallery();await selectAsset(data);
    el('source-message').textContent=`${assetList.length} ảnh/frame trong phiên làm việc.`;
  }
}
function uploadFile(file){return new Promise((resolve,reject)=>{
  const xhr=new XMLHttpRequest();xhr.open('POST',`/api/offline/upload?name=${encodeURIComponent(file.name)}`);
  const progress=el('upload-progress');progress.hidden=false;
  xhr.upload.onprogress=e=>{if(e.lengthComputable)progress.value=e.loaded/e.total*100;};
  xhr.onload=()=>{try{const data=JSON.parse(xhr.responseText);if(xhr.status>=400)reject(Error(data.detail));else resolve(data);}catch(e){reject(e);}finally{progress.hidden=true;}};
  xhr.onerror=()=>{progress.hidden=true;reject(Error('Không tải được file lên máy local'));};xhr.send(file);
});}
async function uploadFiles(files){
  assertIdle();assertStorage();for(const file of files){el('source-message').textContent=`Đang tải ${file.name}…`;await acceptMedia(await uploadFile(file));}
}
el('video-file').onchange=guard(()=>uploadFiles(el('video-file').files));
el('image-files').onchange=guard(()=>uploadFiles(el('image-files').files));
el('video-open').onclick=guard(async()=>{
  assertIdle();await acceptMedia(await api('/api/offline/media',{method:'POST',body:JSON.stringify({path:el('video-path').value})}));
});
el('extract-mode').onchange=()=>{el('every-field').hidden=el('extract-mode').value==='continuous';};
el('extract-run').onclick=guard(async()=>{
  assertIdle();assertStorage();if(!selectedVideo)throw Error('Thêm video trước');
  if(!confirm(`Lưu tối đa ${el('extract-count').value} ảnh JPG, manifest JSON và ZIP tại:\n${approvedStorage.directory}\n\nBạn duyệt tạo các file này?`))return;
  el('extract-run').disabled=true;el('extract-message').textContent='Đang tách frame qua Pipeline…';
  try{
    const parentVideo=selectedVideo;
    const result=await api(`/api/offline/${parentVideo.media_id}/extract`,{method:'POST',body:JSON.stringify({
      start:Number(el('extract-start').value),every:el('extract-mode').value==='continuous'?1:Number(el('extract-every').value),count:Number(el('extract-count').value)
    })});
    for(const asset of result.frames)asset.parentVideo=parentVideo;
    assetList.push(...result.frames);renderGallery();
    el('frames-download').href=result.download;el('frames-download').hidden=false;
    el('extract-message').textContent=`Đã tách ${result.frames.length} frame. Ảnh lưu tại: ${result.directory}. Có thể mở lại ở Bộ dữ liệu.`;
    await selectAsset(result.frames[0]);
  }catch(e){el('extract-message').textContent=`Lỗi: ${e.message}`;throw e;}
  finally{el('extract-run').disabled=false;}
});
el('label-undo').onclick=()=>{labels.pop();saveDraft();paintLabels();};
el('line-position').oninput=()=>paintLabels();el('line-axis').onchange=()=>paintLabels();
el('counting-tools').ontoggle=()=>paintLabels();
el('label-save').onclick=guard(async()=>{
  assertIdle();assertStorage();if(!labelFrame)throw Error('Chọn ảnh trước');
  const result=await api(`/api/offline/${labelMedia}/labels`,{method:'POST',body:JSON.stringify({sequence:0,annotations:labels,position:0})});
  saveDraft();el('labels-download').href=result.download;el('labels-download').hidden=false;
  labelMessage(`Đã lưu ${result.labels} nhãn. Có thể tải ảnh & nhãn JSON về máy. Chưa huấn luyện model.`);
});
el('label-prepare').onclick=guard(async()=>{
  assertIdle();assertStorage();if(!activeAsset?.parentVideo)throw Error('Chọn một frame đã tách từ video để thử đếm');
  if(!confirm(`Tạo thêm tại ${approvedStorage.directory}/annotations/counting_<mã_lần_thử>/:\nexemplar.png, config.yaml, annotations.json\nBạn duyệt nơi lưu các file thử đếm này?`))return;
  const result=await api(`/api/offline/${activeAsset.parentVideo.media_id}/prepare`,{method:'POST',body:JSON.stringify({
    sequence:activeAsset.sequence,annotations:labels,axis:el('line-axis').value,position:Number(el('line-position').value),
    direction:el('line-direction').value,threshold:Number(el('template-threshold').value),max_frames:Number(el('test-frames').value),prepare_approved:true
  })});
  el('yaml-editor').value=result.yaml;labelMessage('Đã tạo cấu hình thử đếm. Bấm Start New Run.');
});
function getDevelopmentDatasetState(){
  saveDraft();
  return {selectedVideo,activeAsset,assetList,labelDrafts:[...labelDrafts],approvedStorage};
}
async function restoreDevelopmentDatasetState(state){
  selectedVideo=state.selectedVideo;assetList=state.assetList || [];
  labelDrafts=new Map(state.labelDrafts || []);approvedStorage=state.approvedStorage;
  renderGallery();
  if(state.activeAsset && !activeRun())await selectAsset(state.activeAsset);
  if(selectedVideo)el('selected-video').textContent=selectedVideo.name;
  navigateWorkspace(location.hash.slice(1)||'home');
}
storagePreview();navigateWorkspace(location.hash.slice(1)||'home');
