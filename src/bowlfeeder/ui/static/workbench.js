const $=id=>document.getElementById(id);let page=location.hash.slice(1)||'home',cfg;

async function request(path,options={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...options});const t=await r.text();let d={};try{d=t?JSON.parse(t):{}}catch{}if(!r.ok)throw Error(d.detail||t||`${r.status} ${r.statusText}`);return d}

function notify(text){$('notification').textContent=text;$('notification').hidden=!text}

function navigate(value){
  page=value.toLowerCase();if(page==='tools')page='extract';
  history.replaceState(null,'','#'+page);
  document.querySelectorAll('#menu button').forEach(b=>b.classList.toggle('selected',b.dataset.page===(page==='extract'?'tools':page)));
  $('workspace').hidden=!['home','device'].includes(page);$('tools').hidden=page!=='extract';$('help').hidden=page!=='help';
  $('home-controls').hidden=page!=='home';$('device-controls').hidden=page!=='device';$('playback').hidden=page!=='home';
  $('explorer-title').textContent=page==='device'?'Device Explorer':'Source Explorer';
  $('property-title').textContent=page==='device'?'Camera Configuration':'Source Information';
  $('tools-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'));configureContext();
}
function showToolsMenu(button){
  const menu=$('tools-menu'),open=menu.hidden;menu.hidden=!open;button.setAttribute('aria-expanded',String(open));
  if(open){const r=button.getBoundingClientRect();menu.style.left=r.left+'px';menu.style.top=r.bottom+4+'px';$('tools-extract').focus()}
}


async function configuration(){cfg=await request('/api/workbench/config');$('app-name').textContent=cfg.name;$('institution').textContent=cfg.institution;$('version').textContent='Version '+cfg.version;$('app-version').textContent='v'+cfg.version;$('menu').replaceChildren();for(const name of cfg.menus){const b=document.createElement('button');b.textContent=name;b.dataset.page=name.toLowerCase();if(name.toLowerCase()==='tools'){b.textContent='Tools ▾';b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');b.onclick=e=>{e.stopPropagation();showToolsMenu(b)}}else b.onclick=()=>navigate(name);$('menu').append(b)}for(const name of cfg.reserved){const b=document.createElement('button');b.textContent=name;b.disabled=true;b.title='Reserved for a later phase';$('menu').append(b)}if(cfg.branding.logo){const img=new Image();img.alt='HUST official logo';img.src=cfg.branding.logo;$('brand-logo').replaceChildren(img)}navigate(page)}

let boot;function development(){const socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/dev-reload`);socket.onmessage=async e=>{const m=JSON.parse(e.data);if(m.type==='backend'){const key=JSON.stringify([m.ready,m.generation,m.message]);if(window.backendNotice!==key){window.backendNotice=key;notify(m.message)}document.body.classList.toggle('backend-unavailable',!m.ready);if(m.ready&&window.backendGeneration!==m.generation){window.backendGeneration=m.generation;refreshState().catch(e=>notify(e.message));}}if(m.type==='hello'){if(boot&&boot!==m.boot_id){notify('Backend restarted; restoring camera connection to Idle.');if(typeof refreshState==='function')refreshState()}boot=m.boot_id}if(m.type==='change'){if(m.files.some(f=>/\.(html|js)$/.test(f))){sessionStorage.setItem('workbench-state',JSON.stringify({page,zoom:typeof zoom==='number'?zoom:1}));location.reload()}else if(m.files.includes('configs/workbench.json'))configuration();else{document.querySelectorAll('link[rel=stylesheet]').forEach(l=>l.href=l.href.split('?')[0]+'?v='+Date.now());document.querySelectorAll('img[src]').forEach(i=>{if(!i.src.startsWith('data:'))i.src=i.src.split('?')[0]+'?v='+Date.now()})}}};socket.onclose=()=>setTimeout(development,800)}

async function init(){try{const saved=JSON.parse(sessionStorage.getItem('workbench-state')||'null');if(saved){page=saved.page;if(Number.isFinite(saved.zoom)&&saved.zoom>=.1&&saved.zoom<=8)zoom=saved.zoom;}sessionStorage.removeItem('workbench-state');await configuration();const h=await request('/api/health');if(h.dev_reload){$('development').textContent='Development · Live Reload';development()}}catch(e){notify(e.message)}}





let state={},selectedDevice=null,devices=[],zoom=defaultViewerZoom(),previewTimes=[],socket,lastStateRender=0;

function table(id,values){$(id).replaceChildren();for(const [key,value] of Object.entries(values||{})){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key.replaceAll('_',' ');dd.textContent=value??'N/A';$(id).append(dt,dd)}}

const safe=fn=>async(...args)=>{try{notify('');await fn(...args)}catch(e){notify(e.message)}};

async function action(name,values={}){state=await request('/api/workbench/action',{method:'POST',body:JSON.stringify({action:name,...values})});renderState(state);return state}

function renderState(s){state=s;if(!s.frame){$('timeline').value=0;$('timeline').max=0;$('position').textContent='—';$('preview-fps').textContent='Preview FPS: —';$('viewer').hidden=true;$('empty').hidden=false;$('empty').textContent=s.mode==='online'?'Camera connected. Select Start Live to view frames.':'Drop a video here or choose Open Video'}const connected=s.connection==='CONNECTED',running=['RUNNING','STARTING'].includes(s.acquisition);$('online').disabled=!connected;$('connect').disabled=connected||!selectedDevice?.reachable;$('disconnect').disabled=!connected;$('start').disabled=running||!(s.mode==='online'?connected:s.metadata?.file_name);$('stop').disabled=!running;$('snapshot').disabled=!s.frame;$('read-settings').disabled=!connected||running;$('apply').disabled=!connected||running;$('status').textContent=s.error||s.acquisition;$('close-source').disabled=s.mode!=='offline'||!s.metadata?.file_name;$('connection').textContent='Camera: '+s.connection;$('source').textContent='Source: '+s.mode;$('resolution').textContent='Resolution: '+(s.frame?`${s.frame.width} × ${s.frame.height}`:'—');$('source-fps').textContent='Source FPS: '+(s.metadata?.source_fps??'—');$('acquisition-fps').textContent='Acquisition FPS: '+(s.acquisition_fps?.toFixed(1)??'—');$('offline').classList.toggle('selected',s.mode==='offline');$('online').classList.toggle('selected',s.mode==='online');$('playback').hidden=page!=='home'||s.mode!=='offline';renderVideoMetadata(s);if(s.device)table('device-meta',s.device);if(s.frame){$('timeline').max=Math.max(0,(s.metadata?.total_frames||1)-1);$('timeline').value=s.frame.id;$('position').textContent=`${s.frame.id} / ${s.frame.timestamp_s.toFixed(3)} s`}$('play').textContent=running?'■':'▶';$('play').title=running?'Stop playback at current position':'Play video';$('play').setAttribute('aria-label',$('play').title);$('play').disabled=!s.metadata?.file_name;if(s.error)notify(s.error);renderStatusBar(s);configureContext();reviewAvailable(s.record_review)}

async function refreshState(){renderState(await request('/api/workbench/state'))}

function frames(){if(socket)socket.close();socket=new WebSocket(`ws://${location.host}/ws/workbench`);socket.onmessage=e=>{const m=JSON.parse(e.data);if(performance.now()-lastStateRender>200){renderState(m.state);lastStateRender=performance.now()}if(m.image){const img=new Image();img.onload=()=>{const canvas=$('viewer');canvas.width=img.width;canvas.height=img.height;canvas.getContext('2d').drawImage(img,0,0);canvas.hidden=false;$('empty').hidden=true;scale()};img.src='data:image/jpeg;base64,'+m.image;const now=performance.now();previewTimes.push(now);previewTimes=previewTimes.filter(t=>now-t<2000);$('preview-fps').textContent='Preview FPS: '+(previewTimes.length>1?((previewTimes.length-1)*1000/(now-previewTimes[0])).toFixed(1):'—')}};socket.onclose=()=>setTimeout(frames,800)}

async function scan(){const result=await request('/api/workbench/devices');devices=result.devices;$('device-tree').replaceChildren();const groups=new Map();for(const d of devices){const key=d.port?.toUpperCase().includes('NET')?'GigE':'USB';if(!groups.has(key)){const group=document.createElement('details');group.open=true;const title=document.createElement('summary');title.textContent=key;group.append(title);groups.set(key,group);$('device-tree').append(group)}const button=document.createElement('button');button.textContent=d.name+' · '+(d.ip||d.port);button.onclick=()=>{selectedDevice=d;table('device-meta',d);$('connect').disabled=state.connection==='CONNECTED'||!d.reachable;document.querySelectorAll('#device-tree button').forEach(b=>b.classList.toggle('selected',b===button))};groups.get(key).append(button)}if(!devices.length)$('device-tree').textContent='No camera detected.'}

async function readSettings(){const values=await request('/api/workbench/settings');$('camera-settings').replaceChildren();for(const [key,item] of Object.entries(values)){if(item.unit==='boolean')item.choices=[{value:0,label:'Off'},{value:1,label:'On'}];const label=document.createElement('label');label.textContent=key.replaceAll('_',' ')+' ('+item.unit+')';const input=document.createElement(item.choices?'select':'input');input.name=key;if(item.choices){for(const c of item.choices)input.add(new Option(c.label,c.value))}else input.type=typeof item.value==='number'?'number':'text';input.value=item.value??'N/A';input.disabled=!item.supported;input.dataset.supported=String(item.supported);if(item.min!==undefined)input.min=item.min;if(item.max!==undefined)input.max=item.max;if(item.step!==undefined)input.step=item.step;input.dataset.original=input.value;label.append(input);$('camera-settings').append(label)}}

$('refresh').onclick=safe(scan);$('connect').onclick=safe(async()=>{await action('connect',{index:selectedDevice.index});await readSettings()});$('disconnect').onclick=safe(()=>action('disconnect'));$('offline').onclick=safe(()=>action('mode',{mode:'offline'}));$('online').onclick=safe(()=>action('mode',{mode:'online'}));$('start').onclick=safe(()=>action('start'));$('stop').onclick=safe(()=>action('stop'));$('read-settings').onclick=safe(readSettings);$('apply').onclick=safe(async()=>{const values={};$('camera-settings').querySelectorAll('input,select').forEach(i=>{if(!i.disabled&&i.value!==i.dataset.original)values[i.name]=i.name==='pixel_format'?i.value:Number(i.value)});await request('/api/workbench/settings',{method:'POST',body:JSON.stringify(values)});await readSettings()});

$('upload-video').onclick=safe(async()=>{
  $('upload-video').disabled=true;
  try{
    notify('Select the original video in the Windows file dialog. No copy is created.');
    const chosen=await request('/api/workbench/video/choose',{method:'POST',body:JSON.stringify({kind:'video',path:sessionStorage.getItem('video-open-folder')||'D:/'})});
    if(!chosen.path){notify('Video selection cancelled');return}
    notify('Opening original video and reading metadata…');
    await action('open',{path:chosen.path});
    sessionStorage.setItem('video-open-folder',chosen.path.replace(/[\\/][^\\/]+$/,''));
    notify('Original video opened · no copy created');
  }finally{$('upload-video').disabled=false}
});
function approve(text,confirmLabel='Approve destination'){return new Promise(resolve=>{$('consent-yes').textContent=confirmLabel;$('consent-text').textContent=text;$('consent').showModal();$('consent-yes').onclick=()=>{$('consent').close();resolve(true)};$('consent-no').onclick=()=>{$('consent').close();resolve(false)};$('consent').oncancel=()=>resolve(false)})}
let uploadBusy=false,activeUpload=null,uploadCancelled=false;
$('upload-cancel').onclick=()=>{uploadCancelled=true;activeUpload?.abort();uploadStatus('Upload cancelled · no further copy requested',0);$('upload-cancel').hidden=true};
function uploadStatus(text,percent){$('upload-status').hidden=false;$('upload-message').textContent=text;if(percent==null)$('upload-progress').removeAttribute('value');else $('upload-progress').value=percent}
async function upload(file){
  if(!file||uploadBusy)return;
  if(!await approve(`Copy ${file.name} (${(file.size/1048576).toFixed(1)} MiB) into D:/masters_thesis/bowl_feeder_vision_sensor/data/working/videos/ and open the copy? The original file stays unchanged. This is local storage, not a cloud upload.`))return;
  uploadBusy=true;uploadCancelled=false;$('upload-cancel').hidden=false;$('upload-video').disabled=true;
  try{
    uploadStatus('Preparing local upload…',0);
    await request('/api/offline/storage',{method:'POST',body:JSON.stringify({root:'D:/masters_thesis/bowl_feeder_vision_sensor/data',dataset:'working',confirmed:true})});
    if(uploadCancelled)return;
    const data=await new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();activeUpload=xhr;xhr.open('POST','/api/offline/upload?name='+encodeURIComponent(file.name));xhr.responseType='json';
      xhr.upload.onprogress=e=>{if(e.lengthComputable){const percent=Math.floor(e.loaded/e.total*100);uploadStatus(`Uploading ${file.name} · ${percent}% · ${(e.loaded/1048576).toFixed(1)} / ${(e.total/1048576).toFixed(1)} MiB`,percent)}else uploadStatus('Uploading '+file.name+'…',null)};
      xhr.upload.onload=()=>uploadStatus('Upload sent · server is saving the video…',null);
      xhr.onerror=()=>reject(Error('Upload connection failed. Check the local server.'));
      xhr.onabort=()=>reject(Error('Upload cancelled'));
      xhr.onload=()=>xhr.status>=200&&xhr.status<300?resolve(xhr.response):reject(Error(xhr.response?.detail||'Upload failed (HTTP '+xhr.status+')'));
      xhr.send(file);
    });
    if(uploadCancelled)return;
    if(!data?.path)throw Error('Server did not return the saved video path');
    uploadStatus('Saved · opening video and reading metadata…',null);
    await action('open',{path:data.path});
    uploadStatus('Ready · '+file.name+' · upload and video opening complete',100);
  }catch(e){if(uploadCancelled){uploadStatus('Upload cancelled · original file unchanged',0);return}uploadStatus('Failed: '+e.message,0);throw e}
  finally{activeUpload=null;$('upload-cancel').hidden=true;uploadBusy=false;$('upload-video').disabled=false;$('video-file').value=''}
}


$('video-file').onchange=safe(()=>upload($('video-file').files[0]));$('viewport').ondragover=e=>e.preventDefault();$('viewport').ondrop=safe(async e=>{e.preventDefault();await upload(e.dataTransfer.files[0])});

$('play').onclick=safe(()=>action(state.acquisition==='RUNNING'?'stop':'start'));$('timeline').onchange=safe(()=>action('seek',{index:Number($('timeline').value)}));

function defaultViewerZoom(){
  try{const value=Number(localStorage.getItem('viewer-default-fit-scale'));return Number.isFinite(value)&&value>=.1&&value<=8?value:1}catch{return 1}
}
function scale(){
  if(document.activeElement!==$('scale-percent'))$('scale-percent').value=Math.round(zoom*10000)/100;
  $('scale-default-mark').hidden=Math.abs(zoom-defaultViewerZoom())>.0001;
  const canvas=$('viewer'),rect=$('viewport').getBoundingClientRect();
  if(canvas.hidden||!canvas.width||!canvas.height||!rect.width||!rect.height)return;
  const fit=Math.min(rect.width/canvas.width,rect.height/canvas.height);
  canvas.style.maxWidth='none';canvas.style.maxHeight='none';
  canvas.style.width=(canvas.width*fit*zoom)+'px';canvas.style.height=(canvas.height*fit*zoom)+'px';
}
function setViewerZoom(value){
  if(!Number.isFinite(value)||value<.1||value>8){notify('Scale must be between 10% and 800% relative to Fit');scale();return}
  zoom=value;scale();
}
$('fit').onclick=()=>setViewerZoom(1);$('reset-zoom').onclick=$('fit').onclick;
$('zoom-in').onclick=()=>setViewerZoom(Math.min(8,zoom*1.25));
$('zoom-out').onclick=()=>setViewerZoom(Math.max(.1,zoom/1.25));
$('scale-percent').onchange=()=>setViewerZoom(Number($('scale-percent').value)/100);
$('scale-percent').oninput=()=>{const value=Number($('scale-percent').value)/100;if(value>=.1&&value<=8)setViewerZoom(value)};
$('scale-control').oncontextmenu=e=>{
  e.preventDefault();const menu=$('scale-menu');menu.hidden=false;
  const rect=menu.getBoundingClientRect();
  menu.style.left=Math.max(0,Math.min(e.clientX,innerWidth-rect.width-8))+'px';
  menu.style.top=Math.max(0,Math.min(e.clientY,innerHeight-rect.height-8))+'px';
  $('scale-save-default').textContent=`Save ${Math.round(zoom*100)}% as default`;
  $('scale-save-default').focus();
};
function persistViewerDefault(value){
  try{localStorage.setItem('viewer-default-fit-scale',String(value));notify(`Default viewer scale saved: ${Math.round(value*100)}% of Fit (this browser)`)}catch{notify('Browser storage unavailable; default could not be saved')}
  $('scale-menu').hidden=true;scale();
}
$('scale-save-default').onclick=()=>persistViewerDefault(zoom);
$('scale-reset-default').onclick=()=>{persistViewerDefault(1);setViewerZoom(1)};
document.addEventListener('click',e=>{if(!$('scale-menu').contains(e.target))$('scale-menu').hidden=true});
document.addEventListener('keydown',e=>{if(e.key==='Escape')$('scale-menu').hidden=true});
new ResizeObserver(scale).observe($('viewport'));scale();
$('snapshot').onclick=safe(async()=>{
  const shot=await request('/api/workbench/snapshots',{method:'POST'});
  const directory=sessionStorage.getItem('snapshot-directory')||'D:/masters_thesis/bowl_feeder_vision_sensor/data/working/images';
  $('snapshot-path').value=directory.replace(/[\\/]+$/,'')+'/'+shot.filename;
  $('snapshot-preview').src=shot.url;$('snapshot-info').textContent=`Frame ${shot.frame_id} · ${shot.width} × ${shot.height} px · original SDK output`;
  $('snapshot-error').textContent='';$('snapshot-dialog').showModal();
  $('snapshot-cancel').onclick=()=>$('snapshot-dialog').close();
  $('snapshot-save').onclick=async()=>{
    $('snapshot-save').disabled=true;
    try{
      const result=await request('/api/workbench/snapshots/save',{method:'POST',body:JSON.stringify({id:shot.id,path:$('snapshot-path').value.trim(),confirmed:true,create_directory:true})});
      if($('snapshot-remember').checked)sessionStorage.setItem('snapshot-directory',result.path.replace(/[\\/][^\\/]+$/,''));
      else sessionStorage.removeItem('snapshot-directory');
      $('snapshot-dialog').close();notify('Snapshot saved: '+result.path);
    }catch(error){$('snapshot-error').textContent=error.message}finally{$('snapshot-save').disabled=false}
  };
});

init().then(async()=>{frames();try{await refreshState();await scan()}catch(e){notify(e.message)}});


$('close-source').onclick=safe(async()=>{await action('close');$('viewer').hidden=true;$('empty').hidden=false});



function renderStatusBar(s){
  const online=s.mode==='online',running=['STARTING','RUNNING'].includes(s.acquisition);
  const connected=s.connection==='CONNECTED',frame=s.frame;
  $('start').textContent=online?'Start Live':'Play Video';
  $('stop').textContent=online?'Stop Live':'Pause Video';
  $('start').title=online?'Read live frames in memory. Does not record or save video.':'Play the selected video.';
  $('stop').title=online?'Stop live capture; keep camera connected. Last frame stays visible.':'Pause playback at the current position.';
  $('snapshot').title='Capture a frozen frame, choose a path and approve saving as PNG.';
  $('status').textContent=s.error?'Error':online?(running?'Live view':frame?'Live stopped · Last frame':'Live stopped'):(running?'Playing':frame?'Paused':'No video');
  $('status').title=online?'Live viewing; recording starts only after explicit Record Video approval.':'Offline video playback status';
  $('source').textContent=online?`Online · ${s.device?.model||s.device?.name||'Camera'}`:`Offline${s.metadata?.file_name?' · '+s.metadata.file_name:''}`;
  $('connection').hidden=!online;
  $('connection').textContent=connected?'Connected':'Disconnected';
  $('connection').title='SDK camera connection; connected does not mean capture is running.';
  $('resolution').hidden=!frame;
  $('resolution').textContent=frame?`${frame.width} × ${frame.height} px`:'';
  $('resolution').title='Dimensions of the last received source frame';
  $('source-fps').hidden=online||!s.metadata?.source_fps;
  $('source-fps').textContent=`Video: ${s.metadata?.source_fps??'—'} FPS`;
  $('source-fps').title='Frame rate reported by the source video; not playback or processing speed.';
  $('acquisition-fps').hidden=!online||!running||s.acquisition_fps==null;
  $('acquisition-fps').textContent=`Capture: ${s.acquisition_fps?.toFixed(1)??'—'} FPS`;
  $('acquisition-fps').title='Actual frames received per second by the acquisition worker; independent of preview rendering.';
  $('preview-fps').hidden=true;$('app-version').hidden=true;
}

let settingsLoaded=false,previousConnection=null;
function configureContext(){
  const online=state.mode==='online',connected=state.connection==='CONNECTED';
  for(const id of ['upload-video','close-source'])$(id).hidden=online;
  $('start').hidden=!online;$('stop').hidden=!online;
  const schedule=state.record_schedule,waiting=schedule?.phase==='waiting',recording=state.recording?.active;
  $('record').hidden=!online;$('record').disabled=!waiting&&!recording&&state.acquisition!=='RUNNING';$('record').textContent=waiting?'■ Cancel countdown':recording?'■ Stop Recording':state.record_review?.state==='ready'?'Review clip':'● Record Video';if(state.record_review?.state==='ready')$('record').disabled=false;
  $('record-status').hidden=!waiting&&!recording&&!schedule;
  $('record-status').textContent=waiting?`Record starts in ${Math.ceil(schedule.remaining_s)} s`:recording?`● REC${schedule?.phase==='recording'?' · '+schedule.remaining_s.toFixed(1)+' s left':''} · ${state.recording.written} frames · ${state.recording.dropped} dropped`:schedule?`Auto record: ${schedule.phase}${schedule.error?' · '+schedule.error:''}`:'';
  $('camera-config-panel').hidden=!(page==='device'||(page==='home'&&online));
  $('camera-settings').hidden=false;$('settings-actions').hidden=false;
  $('source-info').hidden=page==='device'||online;
  $('property-title').textContent='Source Information';$('property-title').hidden=online||page==='device';if(online||page==='device')$('property-title').parentElement.open=true;
  if(!connected){settingsLoaded=false;$('camera-settings').querySelectorAll('input,select').forEach(n=>n.disabled=true)}
  if(connected&&!settingsLoaded&&!['STARTING','RUNNING'].includes(state.acquisition)){
    settingsLoaded=true;readSettings().catch(e=>{settingsLoaded=false;notify(e.message)});
  }
  const running=['STARTING','RUNNING'].includes(state.acquisition);
  $('camera-settings').querySelectorAll('input,select').forEach(n=>n.disabled=running||!connected||n.dataset.supported==='false');
}

// Native Windows folder selection; no file is written by browsing.
async function chooseFolder(input){
  const original=$(input).value, directory=input==='record-folder'?original:original.replace(/[\\/][^\\/]+$/,'');
  notify('Choose a folder in the Windows dialog. Cancel returns without saving.');
  const result=await request('/api/workbench/folders/choose',{method:'POST',body:JSON.stringify({path:directory})});
  if(result.path){$(input).value=input==='record-folder'?result.path:result.path.replace(/[\\/]+$/,'')+'/'+original.split(/[\\/]/).pop();$(input).dispatchEvent(new Event('input'))}
}
$('snapshot-browse').onclick=safe(()=>chooseFolder('snapshot-path'));
function recordFiles(){$('record-path').value=$('record-folder').value.replace(/[\\/]+$/,'')+'/'+$('record-name').value;const p=$('record-path').value;$('record-files').textContent=[p,p.replace(/\.avi$/i,'.timestamps.jsonl'),p.replace(/\.avi$/i,'.manifest.json')].join('\n')}
$('record-path').oninput=recordFiles;
$('record-folder').oninput=recordFiles;$('record-name').oninput=recordFiles;
$('record-browse').onclick=safe(()=>chooseFolder('record-folder'));
$('record-cancel').onclick=()=>$('record-dialog').close();
$('record').onclick=safe(async()=>{
  if(state.recording?.active||state.record_schedule?.phase==='waiting'){const wasWaiting=state.record_schedule?.phase==='waiting';const result=await request('/api/workbench/record',{method:'POST',body:JSON.stringify({action:'stop'})});notify(wasWaiting?'Recording countdown cancelled':'Recording stopped · draft ready for preview, not saved');await refreshState();return}
  if(state.record_review?.state==='ready'){await openReview(state.record_review);return}
  const folder=(sessionStorage.getItem('record-directory')||'').replace(/([\\/])working[\\/]sources(?=[\\/]|$)/,'$1working/videos')||'D:/masters_thesis/bowl_feeder_vision_sensor/data/working/videos';
  const parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date());const t=Object.fromEntries(parts.map(p=>[p.type,p.value]));const stamp=t.day+t.month+t.year+'_'+t.hour+t.minute+t.second;
  $('record-folder').value=folder;$('record-name').value='vid_'+stamp+'.avi';
  recordFiles();$('record-error').textContent='';$('record-dialog').showModal();
});
$('record-save').onclick=async()=>{
  $('record-save').disabled=true;
  try{const result=await request('/api/workbench/record',{method:'POST',body:JSON.stringify({path:$('record-path').value.trim(),auto_name:true,confirmed:true,scheduled:$('auto-record').checked,delay_s:Number($('record-delay').value),duration_s:Number($('record-duration').value)})});sessionStorage.setItem('record-directory',$('record-folder').value);$('record-dialog').close();await refreshState()}
  catch(e){$('record-error').textContent=e.message}finally{$('record-save').disabled=false}
};
let settingsApplying=false;
$('camera-settings').addEventListener('change',safe(async e=>{
  const input=e.target;if(!input.name||input.disabled||settingsApplying)return;
  settingsApplying=true;
  try{await request('/api/workbench/settings',{method:'POST',body:JSON.stringify({[input.name]:input.name==='pixel_format'?input.value:Number(input.value)})});await readSettings();await refreshState();notify('Camera setting applied · fresh acquired frame preview')}
  finally{settingsApplying=false}
}));

function renderVideoMetadata(s){
  if(s.mode==='online'){table('source-info',s.device);return}
  const m=s.metadata||{}, f=s.frame;
  table('source-info',m.file_name?{
    'File name':m.file_name,
    'Resolution':m.width+' × '+m.height+' px',
    'Video FPS':m.source_fps??'Unknown',
    'Duration':m.duration_s!=null?m.duration_s.toFixed(2)+' s (from frame count / FPS)':'Unknown',
    'Total frames':m.total_frames??'Unknown',
    'File size':m.file_size!=null?(m.file_size/1048576).toFixed(1)+' MiB':'Unknown',
    'Decoder':m.decoder??'Unknown',
    'Timestamp basis':m.timestamp??'Unknown',
    'Current frame':f?f.id:'—',
    'Position':f?f.timestamp_s.toFixed(3)+' s':'—',
    'Source path':m.source_path
  }:{'Video':'No video opened'});
}

$('auto-record').onchange=()=>{
  const enabled=$('auto-record').checked;
  $('record-delay').disabled=!enabled;$('record-duration').disabled=!enabled;
  $('record-save').textContent=enabled?'Schedule recording':'Start recording';
};

let reviewSocket=null,reviewIdentity=null,reviewState={},reviewOpening=false;
const reviewSeen=new Set();
function reviewAvailable(clip){
  $('review-recording').hidden=clip?.state!=='ready';
  if(clip?.state==='ready'&&!reviewSeen.has(clip.id)&&!reviewOpening){
    reviewSeen.add(clip.id);openReview(clip).catch(e=>{notify(e.message);reviewSeen.delete(clip.id)});
  }
}
async function reviewAction(action,extra={}){
  return request('/api/workbench/review',{method:'POST',body:JSON.stringify({action,id:reviewIdentity,...extra})});
}
async function openReview(clip){
  reviewOpening=true;reviewIdentity=clip.id;
  try{
    $('record-dialog').close();$('review-error').textContent='';
    $('review-info').textContent=`Draft · ${clip.written??0} frames · ${clip.dropped??0} dropped${clip.error?' · '+clip.error:''}`;
    $('review-path').value=clip.target_path;
    $('review-canvas').width=0;$('review-canvas').height=0;
    if(!$('review-dialog').open)$('review-dialog').showModal();
    try{await reviewAction('open')}catch(e){$('review-error').textContent='Preview unavailable: '+e.message+' · You can still discard this draft.';return}
    if(reviewSocket)reviewSocket.close();
    reviewSocket=new WebSocket(`ws://${location.host}/ws/workbench/review`);
    reviewSocket.onmessage=e=>{
      const data=JSON.parse(e.data);reviewState=data.state;
      const f=reviewState.frame,m=reviewState.metadata;
      $('review-timeline').max=Math.max(0,(m.total_frames||1)-1);
      if(f){$('review-timeline').value=f.id;$('review-position').textContent=f.timestamp_s.toFixed(2)+' s';}
      $('review-play').textContent=reviewState.acquisition==='RUNNING'?'■':'▶';
      if(data.image){const image=new Image();image.onload=()=>{const canvas=$('review-canvas');canvas.width=image.width;canvas.height=image.height;canvas.getContext('2d').drawImage(image,0,0)};image.src='data:image/jpeg;base64,'+data.image}
      if(reviewState.error)$('review-error').textContent=reviewState.error;
    };
  }finally{reviewOpening=false}
}
$('review-recording').onclick=safe(()=>openReview(state.record_review));
$('review-play').onclick=safe(()=>reviewAction(reviewState.acquisition==='RUNNING'?'pause':'play'));
$('review-timeline').onchange=safe(()=>reviewAction('seek',{index:Number($('review-timeline').value)}));
$('review-browse').onclick=safe(()=>chooseFolder('review-path'));
async function closeReview(){
  if(reviewSocket){reviewSocket.close();reviewSocket=null}
  $('review-dialog').close();
}
$('review-later').onclick=safe(async()=>{await reviewAction('close');await closeReview()});
$('review-dialog').oncancel=()=>{reviewAction('close').catch(()=>{});if(reviewSocket)reviewSocket.close()};
async function finishReview(action){
  for(const id of ['review-save','review-discard','review-later'])$(id).disabled=true;
  $('review-error').textContent=action==='save'?'Saving approved video…':'Discarding draft…';
  try{
    const result=await reviewAction(action,{path:$('review-path').value.trim(),confirmed:true});
    await closeReview();notify(action==='save'?'Video saved: '+result.target_path:'Draft discarded · no final video saved');await refreshState();
  }catch(e){$('review-error').textContent=e.message}
  finally{for(const id of ['review-save','review-discard','review-later'])$(id).disabled=false}
}
$('review-save').onclick=()=>finishReview('save');$('review-discard').onclick=()=>finishReview('discard');

let extractSource=null,extractSocket=null,extractBusy=false;
$('tools-extract').onclick=()=>navigate('extract');
document.addEventListener('click',e=>{if(!$('tools-menu').contains(e.target))$('tools-menu').hidden=true});
document.addEventListener('keydown',e=>{if(e.key==='Escape')$('tools-menu').hidden=true});
async function inspectExtractVideo(path){
  $('extract-choose').disabled=true;$('extract-progress').textContent='Reading video metadata…';
  try{
    extractSource=await request('/api/workbench/extract/source',{method:'POST',body:JSON.stringify({path})});
    $('extract-path').value=extractSource.metadata.source_path;$('extract-path').title=extractSource.metadata.source_path;
    const m=extractSource.metadata;updateExtractNaming();
    table('extract-metadata',{'File':m.file_name,'Resolution':`${m.width} × ${m.height} px`,'FPS':m.source_fps??'Unknown','Duration':m.duration_s!=null?m.duration_s.toFixed(2)+' s (estimated)':'Unknown','Frames':m.total_frames??'Unknown','Size':m.file_size!=null?(m.file_size/1048576).toFixed(1)+' MiB':'Unknown','Decoder':m.decoder,'Timestamp basis':m.timestamp});
    $('extract-timeline').max=Math.max(0,(m.total_frames||1)-1);$('extract-progress').textContent='Source ready. Choose sampling and output settings.';
    if(extractSocket)extractSocket.close();
    extractSocket=new WebSocket(`ws://${location.host}/ws/workbench/extract`);
    extractSocket.onmessage=e=>{const data=JSON.parse(e.data),f=data.state.frame;if(f){$('extract-timeline').value=f.id;$('extract-position').textContent=`Frame ${f.id+1} · ${f.timestamp_s.toFixed(3)} s`;}if(data.image){const img=new Image();img.onload=()=>{const canvas=$('extract-canvas');canvas.width=img.width;canvas.height=img.height;canvas.getContext('2d').drawImage(img,0,0);canvas.hidden=false;$('extract-empty').hidden=true};img.src='data:image/jpeg;base64,'+data.image}};
    updateExtractEstimate();
  }finally{$('extract-choose').disabled=false}
}
$('extract-choose').onclick=safe(async()=>{$('extract-choose').disabled=true;notify('Choose a video in the Windows dialog…');try{const selected=await request('/api/workbench/video/choose',{method:'POST',body:JSON.stringify({kind:'video',path:sessionStorage.getItem('video-open-folder')||'D:/'})});if(selected.path)await inspectExtractVideo(selected.path)}finally{$('extract-choose').disabled=false}});
$('extract-timeline').onchange=safe(()=>request('/api/workbench/extract/source',{method:'POST',body:JSON.stringify({action:'seek',index:Number($('extract-timeline').value)})}));
$('extract-browse').onclick=safe(async()=>{const chosen=await request('/api/workbench/folders/choose',{method:'POST',body:JSON.stringify({path:$('extract-output').value})});if(chosen.path)$('extract-output').value=chosen.path});
function updateExtractEstimate(){
  $('extract-submit').disabled=!extractSource||extractBusy;
  const method=$('extract-method').value,interval=Number($('extract-interval').value),limit=Number($('extract-count').value),start=Number($('extract-start').value),m=extractSource?.metadata;
  const end=$('extract-end').value?Number($('extract-end').value):m?.duration_s;
  const seconds=method==='seconds'?interval:m?.source_fps?interval/m.source_fps:null;
  const estimate=seconds>0&&end!=null?Math.min(limit,Math.max(0,Math.ceil((end-start)/seconds))):null;
  $('extract-estimate').textContent=extractSource?`${estimate==null?'Up to '+limit:'About '+estimate} images · original resolution · maximum ${limit}`:'Select a source video first.';
}
$('extract-method').onchange=()=>{const seconds=$('extract-method').value==='seconds';$('extract-interval-label').firstChild.textContent=seconds?'Interval (seconds)':'Interval (frames)';$('extract-interval').min=seconds?'0.001':'1';$('extract-interval').step=seconds?'any':'1';$('extract-interval').value=seconds?'1':'30';updateExtractEstimate()};
for(const id of ['extract-interval','extract-start','extract-end','extract-count'])$(id).oninput=updateExtractEstimate;
$('extract-form').onsubmit=safe(async e=>{
  e.preventDefault();if(!extractSource||extractBusy)return;
  const path=$('extract-output').value.trim().replaceAll('\\','/').replace(/\/+$/,''),slash=path.lastIndexOf('/'),root=path.slice(0,slash),dataset=path.slice(slash+1);
  const method=$('extract-method').value,interval=Number($('extract-interval').value),start=Number($('extract-start').value),end=$('extract-end').value?Number($('extract-end').value):null;
  if(slash<1||!dataset)throw Error('Choose an absolute dataset folder.');
  if(end!=null&&end<=start)throw Error('End time must be after start time.');
  if(method==='frames'&&!Number.isInteger(interval))throw Error('Frame interval must be a whole number.');
  if(extractDraft)throw Error('Save or Discard the current image draft first.');
  if(!await approve(`Create up to ${$('extract-count').value} temporary preview images under data/working/temp_draft/images? Nothing enters the final dataset until you select images and confirm Save.`))return;
  extractBusy=true;updateExtractEstimate();$('extract-busy').hidden=false;$('extract-results').hidden=true;$('extract-progress').textContent='Extracting full-resolution frames… This may take time for large videos.';
  try{
    await request('/api/offline/storage',{method:'POST',body:JSON.stringify({root:root.match(/^[A-Za-z]:$/)?root+'/':root,dataset,confirmed:true})});
    const source=await request('/api/offline/media',{method:'POST',body:JSON.stringify({path:$('extract-path').value})});
    const result=await request(`/api/offline/${source.media_id}/extract`,{method:'POST',body:JSON.stringify({draft:true,create_zip:false,method,every:method==='frames'?interval:1,interval_s:method==='seconds'?interval:1,start_s:start,end_s:end,count:Number($('extract-count').value),image_format:$('extract-format').value})});
    renderExtractDraft(result);
  }catch(error){$('extract-progress').textContent='Extraction failed: '+error.message;throw error}
  finally{extractBusy=false;$('extract-busy').hidden=true;updateExtractEstimate()}
});

request('/api/workbench/extract/source').then(s=>{if(s.metadata?.source_path)return inspectExtractVideo(s.metadata.source_path)}).catch(()=>{});



function updateExtractNaming(){
  const sample=extractSource?.metadata?.image_name_example;
  if(sample)$('extract-naming').textContent=`Example: ${sample.replace(/\.png$/,'.'+$('extract-format').value)} · f1 is source frame 1; numbering follows the original video, not extraction order. Existing names are never overwritten.`;
}
$('extract-format').onchange=updateExtractNaming;

let extractDraft=null,extractKept=new Set();
function updateExtractSelection(){
  $('extract-selection').textContent=`Keep ${extractKept.size} of ${extractDraft?.frames.length??0} images. Unchecked images will not be saved.`;
  $('extract-save').disabled=!extractDraft||!extractKept.size;
}
$('extract-image-close').onclick=()=>$('extract-image-dialog').close();
let previewBackdropDown=false;
$('extract-image-dialog').addEventListener('pointerdown',event=>{
  const rect=event.currentTarget.getBoundingClientRect();
  previewBackdropDown=event.target===event.currentTarget&&(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom);
});
$('extract-image-dialog').addEventListener('click',event=>{
  const rect=event.currentTarget.getBoundingClientRect();
  const outside=event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom;
  if(previewBackdropDown&&event.target===event.currentTarget&&outside)event.currentTarget.close();
  previewBackdropDown=false;
});
$('extract-save').onclick=safe(async()=>{
  if(!extractDraft||!extractKept.size)return;
  if(!await approve(`Save ${extractKept.size} selected images to ${extractDraft.final_directory}/images and its JSON manifest in ${extractDraft.final_directory}/manifests${$('extract-zip').checked?', plus a ZIP in archives':''}? Unselected temporary images will be removed. Existing files are never overwritten.`))return;
  $('extract-save').disabled=true;$('extract-discard').disabled=true;
  try{
    const result=await request(`/api/offline/drafts/${extractDraft.draft_id}/save`,{method:'POST',body:JSON.stringify({files:[...extractKept],confirmed:true,create_zip:$('extract-zip').checked})});
    $('extract-progress').textContent=`Saved ${result.saved} reviewed images`;$('extract-result-title').textContent=`Saved images (${result.saved})`;
    $('extract-location').textContent=`Images: ${result.directory} · Manifest: ${result.manifest}`;
    $('extract-download').hidden=!result.download;if(result.download)$('extract-download').href=result.download;
    for(const tile of [...$('extract-gallery').children])if(tile.classList.contains('excluded'))tile.remove();
    for(const input of $('extract-gallery').querySelectorAll('input'))input.disabled=true;
    extractDraft=null;$('extract-save').hidden=true;$('extract-discard').hidden=true;$('extract-selection').textContent='Saved. Temporary images removed.';
  }finally{$('extract-save').disabled=false;$('extract-discard').disabled=false}
});
$('extract-discard').onclick=safe(async()=>{
  if(!extractDraft||!await approve(`Xóa toàn bộ ${extractDraft.frames.length} ảnh trong bản nháp này? Ảnh đã Save trước đây được giữ nguyên.`, 'Xóa bản nháp'))return;
  await request(`/api/offline/drafts/${extractDraft.draft_id}/discard`,{method:'POST',body:JSON.stringify({confirmed:true})});
  extractDraft=null;extractKept.clear();$('extract-results').hidden=true;$('extract-gallery').replaceChildren();$('extract-progress').textContent='Draft discarded. No images saved.';
});

function renderExtractDraft(result){
    extractDraft=result;extractKept=new Set(result.frames.map(f=>f.file));
    $('extract-zip').checked=false;$('extract-download').hidden=true;
    $('extract-progress').textContent=`Preview ready · ${result.frames.length} images · not saved`;
    $('extract-result-title').textContent=`Review draft images (${result.frames.length})`;
    $('extract-location').textContent=`Temporary draft: ${result.directory}. Final destination: ${result.final_directory||$('extract-output').value}/images`;
    $('extract-gallery').replaceChildren();
    for(const f of result.frames){
      const tile=document.createElement('div');tile.className='extract-tile';
      const preview=document.createElement('button');preview.type='button';preview.className='extract-image-button';
      const img=new Image();img.loading='lazy';img.src=f.url;img.alt=`Preview ${f.file}`;preview.append(img);
      preview.onclick=()=>{$('extract-image-preview').src=f.url;$('extract-image-title').textContent=f.file;$('extract-image-dialog').showModal()};
      const caption=document.createElement('span');caption.textContent=`${f.file} · ${f.source_time_s.toFixed(3)} s`;
      const label=document.createElement('label'),keep=document.createElement('input');keep.type='checkbox';keep.checked=true;
      keep.onchange=()=>{if(keep.checked)extractKept.add(f.file);else extractKept.delete(f.file);tile.classList.toggle('excluded',!keep.checked);updateExtractSelection()};
      label.append(keep,document.createTextNode(' Keep image'));tile.append(preview,caption,label);$('extract-gallery').append(tile);
    }
    $('extract-save').hidden=false;$('extract-discard').hidden=false;updateExtractSelection();
    $('extract-results').hidden=false;
}
request('/api/offline/drafts').then(data=>{if(data.drafts.length)renderExtractDraft(data.drafts[0])}).catch(()=>{});
