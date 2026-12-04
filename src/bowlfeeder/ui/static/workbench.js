const $=id=>document.getElementById(id);let page=location.hash.slice(1)||'home',cfg;

async function request(path,options={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...options});const t=await r.text();let d={};try{d=t?JSON.parse(t):{}}catch{}if(!r.ok)throw Error(d.detail||t||`${r.status} ${r.statusText}`);return d}

function notify(text){if(text==='Camera restored · Connected · Idle')text='';$('notification').textContent=text;$('notification').hidden=!text}

function navigate(value){applySectionsDefault();
  if(typeof ann!=='undefined'&&ann.dirty&&!annLeave())return;
  page=value.toLowerCase();if(page==='tools')page='extract';$('device-metadata-panel').hidden=page!=='device';
  history.replaceState(null,'','#'+page);
  document.querySelectorAll('#menu button').forEach(b=>b.classList.toggle('selected',b.dataset.page===(['extract','annotate'].includes(page)?'tools':page)));
  $('models').hidden=page!=='models';if(page==='models')loadModels().catch(e=>notify(e.message));$('annotate').hidden=page!=='annotate';if(page==='annotate')annRefresh().catch(e=>notify(e.message));
  $('workspace').hidden=!['home','device'].includes(page);$('tools').hidden=page!=='extract';$('help').hidden=page!=='help';
  $('home-controls').hidden=page!=='home';$('device-controls').hidden=page!=='device';$('playback').hidden=page!=='home';
  $('explorer-title').textContent=page==='device'?'Device Explorer':'Source Explorer';
  $('property-title').textContent=page==='device'?'Camera Configuration':'Source Information';
  $('tools-menu').hidden=true;$('view-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'));configureContext();
}
function showToolsMenu(button){
  const menu=$('tools-menu'),open=menu.hidden;$('view-menu').hidden=true;menu.hidden=!open;button.setAttribute('aria-expanded',String(open));
  if(open){const r=button.getBoundingClientRect();menu.style.left=r.left+'px';menu.style.top=r.bottom+4+'px';$('tools-extract').focus()}
}


async function configuration(){cfg=await request('/api/workbench/config');$('app-name').textContent=cfg.name;$('institution').textContent=cfg.institution;$('version').textContent='Version '+cfg.version;$('app-version').textContent='v'+cfg.version;$('menu').replaceChildren();for(const name of cfg.menus.flatMap(n=>n==='Tools'?[n,'Models']:n==='Help'?['View',n]:[n])){const b=document.createElement('button');b.textContent=name;b.dataset.page=name.toLowerCase();if(name.toLowerCase()==='tools'){b.textContent='Tools ▾';b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');b.onclick=e=>{e.stopPropagation();showToolsMenu(b)}}else if(name==='View'){b.textContent='View ▾';b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');b.onclick=e=>{e.stopPropagation();const m=$('view-menu'),open=m.hidden;$('tools-menu').hidden=true;m.hidden=!open;b.setAttribute('aria-expanded',String(open));if(open){const r=b.getBoundingClientRect();m.style.left=r.left+'px';m.style.top=r.bottom+4+'px';$('view-guides').focus()}}}else b.onclick=()=>navigate(name);$('menu').append(b)}for(const name of cfg.reserved){const b=document.createElement('button');b.textContent=name;b.disabled=true;b.title='Reserved for a later phase';$('menu').append(b)}if(cfg.branding.logo){const img=new Image();img.alt='HUST official logo';img.src=cfg.branding.logo;$('brand-logo').replaceChildren(img)}navigate(page);applyGuideVisibility()}

let boot;function development(){const socket=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/dev-reload`);socket.onmessage=async e=>{const m=JSON.parse(e.data);if(m.type==='backend'){const key=JSON.stringify([m.ready,m.generation,m.message]);if(window.backendNotice!==key){window.backendNotice=key;notify(m.message)}document.body.classList.toggle('backend-unavailable',!m.ready);if(m.ready&&window.backendGeneration!==m.generation){window.backendGeneration=m.generation;refreshState().catch(e=>notify(e.message));}}if(m.type==='hello'){if(boot&&boot!==m.boot_id){notify('Backend restarted; restoring camera connection to Idle.');if(typeof refreshState==='function')refreshState()}boot=m.boot_id}if(m.type==='change'){if(m.files.some(f=>/\.(html|js)$/.test(f))){developmentReloadPending=true;tryDevelopmentReload()}else if(m.files.includes('configs/workbench.json'))configuration();else{document.querySelectorAll('link[rel=stylesheet]').forEach(l=>l.href=l.href.split('?')[0]+'?v='+Date.now());document.querySelectorAll('img[src]').forEach(i=>{if(!i.src.startsWith('data:'))i.src=i.src.split('?')[0]+'?v='+Date.now()})}}};socket.onclose=()=>setTimeout(development,800)}

async function init(){try{const saved=JSON.parse(sessionStorage.getItem('workbench-state')||'null');if(saved){page=saved.page;if(Number.isFinite(saved.zoom)&&saved.zoom>=.1&&saved.zoom<=8)zoom=saved.zoom;}sessionStorage.removeItem('workbench-state');await configuration();const h=await request('/api/health');if(h.dev_reload){$('development').textContent='Development · Live Reload';development()}}catch(e){notify(e.message)}}





let state={},selectedDevice=null,devices=[],zoom=defaultViewerZoom(),previewTimes=[],socket,lastStateRender=0;

function table(id,values){$(id).replaceChildren();for(const [key,value] of Object.entries(values||{})){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key.replaceAll('_',' ');dd.textContent=value??'N/A';$(id).append(dt,dd)}}

const safe=fn=>async(...args)=>{try{notify('');await fn(...args)}catch(e){notify(e.message)}};

async function action(name,values={}){state=await request('/api/workbench/action',{method:'POST',body:JSON.stringify({action:name,...values})});renderState(state);return state}

function renderState(s){state=s;renderInferenceState(s);if(!s.frame){$('timeline').value=0;$('timeline').max=0;$('position').textContent='—';$('preview-fps').textContent='Preview FPS: —';$('viewer').hidden=true;$('empty').hidden=false;$('empty').textContent=s.mode==='online'?'Camera connected. Select Start Live to view frames.':'Drop a video here or choose Open Video'}const connected=s.connection==='CONNECTED',running=['RUNNING','STARTING'].includes(s.acquisition);$('online').disabled=!connected;$('connect').disabled=connected||!selectedDevice?.reachable;$('disconnect').disabled=!connected;$('start').disabled=running||!(s.mode==='online'?connected:s.metadata?.file_name);$('stop').disabled=!running;$('snapshot').disabled=!s.frame;$('read-settings').disabled=!connected||running;$('apply').disabled=!connected||running;$('status').textContent=s.error||s.acquisition;$('close-source').disabled=s.mode!=='offline'||!s.metadata?.file_name;$('connection').textContent='Camera: '+s.connection;$('source').textContent='Source: '+s.mode;$('resolution').textContent='Resolution: '+(s.frame?`${s.frame.width} × ${s.frame.height}`:'—');$('source-fps').textContent='Source FPS: '+(s.metadata?.source_fps??'—');$('acquisition-fps').textContent='Acquisition FPS: '+(s.acquisition_fps?.toFixed(1)??'—');$('offline').classList.toggle('selected',s.mode==='offline');$('online').classList.toggle('selected',s.mode==='online');$('playback').hidden=page!=='home'||s.mode!=='offline';renderVideoMetadata(s);if(s.device)table('device-meta',s.device);if(s.frame){$('timeline').max=Math.max(0,(s.metadata?.total_frames||1)-1);$('timeline').value=s.frame.id;$('position').textContent=`${s.frame.id} / ${s.frame.timestamp_s.toFixed(3)} s`}$('play').textContent=running?'■':'▶';$('play').title=running?'Stop playback at current position':'Play video';$('play').setAttribute('aria-label',$('play').title);$('play').disabled=!s.metadata?.file_name;if(s.error)notify(s.error);renderStatusBar(s);configureContext();reviewAvailable(s.record_review)}

async function refreshState(){renderState(await request('/api/workbench/state'))}

function frames(){if(socket)socket.close();socket=new WebSocket(`ws://${location.host}/ws/workbench`);socket.onmessage=e=>{const m=JSON.parse(e.data);if(performance.now()-lastStateRender>200){renderState(m.state);lastStateRender=performance.now()}if(m.image){const img=new Image();img.onload=()=>{const canvas=$('viewer');canvas.width=img.width;canvas.height=img.height;canvas.getContext('2d').drawImage(img,0,0);drawInference(canvas,m.state);const drawn=performance.now();inferenceDrawTimes.push(drawn);inferenceDrawTimes=inferenceDrawTimes.filter(t=>drawn-t<2000);renderPerformance(m.state);canvas.hidden=false;$('empty').hidden=true;scale()};img.src='data:image/jpeg;base64,'+m.image;const now=performance.now();previewTimes.push(now);previewTimes=previewTimes.filter(t=>now-t<2000);$('preview-fps').textContent='Preview FPS: '+(previewTimes.length>1?((previewTimes.length-1)*1000/(now-previewTimes[0])).toFixed(1):'—')}};socket.onclose=()=>setTimeout(frames,800)}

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
  const canvas=$('viewer'),viewport=$('viewport'),rect=$('center').getBoundingClientRect();
  if(canvas.hidden){viewport.style.flex='';viewport.style.height='';return}
  const available=Math.max(1,rect.height-($('playback').hidden?0:$('playback').getBoundingClientRect().height));
  if(!canvas.width||!canvas.height||!rect.width||!rect.height)return;
  const fit=Math.min(rect.width/canvas.width,available/canvas.height);
  viewport.style.flex='0 0 auto';viewport.style.height=Math.min(available,canvas.height*fit*zoom)+'px';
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
new ResizeObserver(scale).observe($('center'));scale();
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



function renderStatusBar(s){table('source-dynamic-status',{'Current frame':s.frame?.id??'—','Position':s.frame?s.frame.timestamp_s.toFixed(3)+' s':'—'});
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
  $('resolution').hidden=true;
  $('resolution').textContent=frame?`${frame.width} × ${frame.height} px`:'';
  $('resolution').title='Dimensions of the last received source frame';
  $('source-fps').hidden=true;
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
function updateIntervalTooltip(){
  const text=$('extract-method').value==='seconds'
    ? 'Khoảng thời gian giữa hai ảnh được lấy. Ví dụ: 0,5 giây tương đương khoảng 2 ảnh/giây. Tăng giá trị để lấy ít ảnh hơn; giảm để lấy nhiều ảnh hơn.'
    : 'Khoảng cách theo số frame trong video gốc. Ví dụ: 30 nghĩa là lấy frame 1, 31, 61… Tăng giá trị để lấy ít ảnh hơn; giảm để lấy nhiều ảnh hơn.';
  $('extract-interval-label').title=text;
  $('extract-interval').title=text;$('extract-interval-label').dataset.guide=text;$('extract-interval').dataset.guide=text;applyGuideVisibility();
}
updateIntervalTooltip();
$('extract-method').onchange=()=>{const seconds=$('extract-method').value==='seconds';$('extract-interval-label').firstChild.textContent=seconds?'Interval (seconds)':'Interval (frames)';$('extract-interval').min=seconds?'0.001':'1';$('extract-interval').step=seconds?'any':'1';$('extract-interval').value=seconds?'1':'30';updateIntervalTooltip();updateExtractEstimate()};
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
  const finalDirectory=$('extract-output').value.trim();if(!finalDirectory)throw Error('Choose a project/output folder.');
  if(!await approve(`Save ${extractKept.size} selected images to ${finalDirectory}/images and its JSON manifest in ${finalDirectory}/manifests${$('extract-zip').checked?', plus a ZIP in archives':''}? Unselected temporary images will be removed. Existing files are never overwritten.`))return;
  $('extract-save').disabled=true;$('extract-discard').disabled=true;
  try{
    const result=await request(`/api/offline/drafts/${extractDraft.draft_id}/save`,{method:'POST',body:JSON.stringify({files:[...extractKept],final_directory:finalDirectory,confirmed:true,create_zip:$('extract-zip').checked})});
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
    $('extract-output').value=result.final_directory;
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

// Image project editor; independent of live acquisition and measurement.
const ann={root:'',project:null,item:null,image:null,boxes:[],selected:-1,revision:0,dirty:false,mode:'draw',zoom:1,undo:[],redo:[],gesture:null,busy:false,suggestions:[],suggestionSelected:-1};
const annBase=()=>'/api/annotate/projects/'+encodeURIComponent(ann.project.id);
function annLeave(){if(!ann.dirty&&!ann.suggestions.length)return true;if(!confirm('Discard unsaved labels and AI proposals? Saved labels and images are kept.'))return false;ann.dirty=false;return true}
function annChanged(){ann.dirty=true;$('ann-dirty').textContent='Unsaved changes';$('ann-save').disabled=!ann.item||ann.busy}
function annSnapshot(){ann.undo.push(JSON.stringify({boxes:ann.boxes,suggestions:ann.suggestions,status:$('ann-status').value}));if(ann.undo.length>60)ann.undo.shift();ann.redo=[]}
function annRestore(from,to){if(!from.length)return;to.push(JSON.stringify({boxes:ann.boxes,suggestions:ann.suggestions,status:$('ann-status').value}));const old=JSON.parse(from.pop());ann.boxes=old.boxes;ann.suggestions=old.suggestions||[];ann.suggestionSelected=-1;$('ann-status').value=old.status;ann.selected=-1;annChanged();annPaint()}
async function annRefresh(){const d=await request('/api/annotate/projects');ann.root=d.root;$('ann-project').textContent=ann.project?'Open project… · '+ann.project.name:'Open project…';$('ann-storage').textContent=ann.project?`${d.root}/${ann.project.id} · images/ + annotations/ + project.json`:'Project root: '+d.root}

function annClasses(){const previous=$('ann-class').value;$('ann-class').replaceChildren();for(const c of ann.project.classes)$('ann-class').add(new Option(c.name,c.id));if(!ann.project.classes.length)$('ann-class').add(new Option('Add a class first',''));$('ann-draw').disabled=!ann.project.classes.length;if([...$('ann-class').options].some(o=>o.value===previous))$('ann-class').value=previous}
function annGallery(){$('ann-image-count').textContent=ann.project?'Images: '+ann.project.images.length:'Images: — · Open a project';$('ann-images').replaceChildren();const filter=$('ann-image-filter').value;const visible=ann.project.images.filter(item=>filter==='all'||item.status===filter);$('ann-filter-count').textContent=visible.length+' / '+ann.project.images.length+' images';if(!visible.length){const empty=document.createElement('p');empty.textContent='No images match this filter.';$('ann-images').append(empty)}for(const item of visible){const b=document.createElement('button');b.className='ann-image'+(item.id===ann.item?.id?' selected':'');const thumb=document.createElement('img');thumb.loading='lazy';thumb.src=annBase()+'/images/'+item.id;thumb.alt='';const text=document.createElement('span');text.textContent=item.filename+' · '+item.status;b.append(thumb,text);b.onclick=safe(()=>annOpen(item));b.oncontextmenu=safe(e=>{e.preventDefault();return annDeleteImage(item)});$('ann-images').append(b)}}
async function annProject(id){if(ann.busy)return;if(!annLeave()||!id)return;ann.project=await request('/api/annotate/projects/'+encodeURIComponent(id));ann.item=null;ann.image=null;ann.boxes=[];ann.selected=-1;$('ann-editor').hidden=false;$('ann-upload').disabled=false;$('ann-canvas').hidden=true;$('ann-empty').hidden=false;$('ann-image-info').textContent='';$('ann-save').disabled=true;$('ann-boxes').replaceChildren();$('ann-dirty').textContent='';annClasses();annGallery();await annRefresh();annLearningPoll().catch(e=>notify(e.message));if(ann.project.images.length)await annOpen(ann.project.images[0]);else $('ann-progress').textContent='Project ready. Upload images to begin.'}
async function annOpen(item){if(ann.busy)return;ann.busy=true;try{const labels=await request(annBase()+'/labels/'+item.id);const image=new Image();image.src=annBase()+'/images/'+item.id;await image.decode();ann.item=item;$('ann-image-ai-status').textContent='';ann.saveDirectory=ann.root+'/'+ann.project.id+'/annotations';$('ann-save-folder').value=ann.saveDirectory.replaceAll('/','\\');ann.image=image;ann.boxes=labels.boxes;ann.suggestions=[];ann.suggestionSelected=-1;ann.revision=labels.revision;ann.selected=-1;ann.undo=[];ann.redo=[];$('ann-status').value=labels.status==='unlabelled'?'reviewed':labels.status==='negative'?'reviewed':labels.status;ann.dirty=false;$('ann-dirty').textContent='Saved state: '+labels.status;$('ann-image-info').textContent=`${item.filename} · ${item.width} × ${item.height} px`;$('ann-empty').hidden=true;$('ann-canvas').hidden=false;annFit();annGallery();$('ann-progress').textContent=ann.project.classes.length?'Draw box: drag around an object. Select / move: click an existing box, then drag it.':'First click Add class (for example: phoi), then choose Draw box and drag around an object. Select / move only works after a box exists.'}finally{ann.busy=false;$('ann-save').disabled=!ann.item;annSeedButton()}}
function annFit(){if(!ann.item)return;ann.zoom=Math.min(1,Math.max(160,$('ann-viewport').clientWidth-32)/ann.item.width,Math.max(180,$('ann-viewport').clientHeight-32)/ann.item.height);annPaint()}
function annPaint(){if(!ann.image)return;const c=$('ann-canvas');c.width=ann.item.width;c.height=ann.item.height;c.style.width=c.width*ann.zoom+'px';c.style.height=c.height*ann.zoom+'px';const ctx=c.getContext('2d');ctx.drawImage(ann.image,0,0);ctx.lineWidth=2/ann.zoom;ctx.font=`${13/ann.zoom}px sans-serif`;ann.boxes.forEach((b,i)=>{const selected=i===ann.selected;const color=annClassColor(b.class_id);ctx.lineWidth=(selected?3:1.5)/ann.zoom;ctx.strokeStyle=color;ctx.strokeRect(b.x,b.y,b.width,b.height);const label=ann.project.classes.find(c=>c.id===b.class_id)?.name||'?';ctx.fillStyle=color;ctx.fillRect(b.x,b.y,ctx.measureText(label).width+6/ann.zoom,18/ann.zoom);ctx.fillStyle=annColorText(color);ctx.fillText(label,b.x+3/ann.zoom,b.y+13/ann.zoom);if(selected){ctx.fillStyle=color;ctx.fillRect(b.x+b.width-4/ann.zoom,b.y+b.height-4/ann.zoom,8/ann.zoom,8/ann.zoom)}});$('ann-boxes').replaceChildren();ann.boxes.forEach((b,i)=>{const button=document.createElement('button');button.textContent=`${i+1}. ${ann.project.classes.find(c=>c.id===b.class_id)?.name} · ${Math.round(b.width)} × ${Math.round(b.height)}${Number.isFinite(b.confidence)?" · AI "+Math.round(b.confidence*100)+"%":""}`;button.classList.toggle('selected',i===ann.selected);button.style.borderLeft='5px solid '+annClassColor(b.class_id);button.onclick=()=>{ann.selected=i;$('ann-class').value=b.class_id;annPaint()};$('ann-boxes').append(button)});$('ann-delete').disabled=ann.selected<0;$('ann-undo').disabled=!ann.undo.length;$('ann-redo').disabled=!ann.redo.length;annPaintProposals(ctx)}
function annPoint(e){const r=$('ann-canvas').getBoundingClientRect();return{x:Math.max(0,Math.min(ann.item.width,(e.clientX-r.left)*ann.item.width/r.width)),y:Math.max(0,Math.min(ann.item.height,(e.clientY-r.top)*ann.item.height/r.height))}}
$('ann-canvas').onpointerdown=e=>{if(!ann.item||ann.busy||e.button!==0)return;const p=annPoint(e);if(ann.mode==='draw'){if(!$('ann-class').value){notify('Add a class before drawing.');return}annSnapshot();ann.boxes.push({class_id:Number($('ann-class').value),x:p.x,y:p.y,width:0,height:0});ann.selected=ann.boxes.length-1;ann.gesture={kind:'draw',start:p}}else{ann.selected=ann.boxes.findLastIndex(b=>p.x>=b.x-8/ann.zoom&&p.x<=b.x+b.width+8/ann.zoom&&p.y>=b.y-8/ann.zoom&&p.y<=b.y+b.height+8/ann.zoom);if(ann.selected>=0){const b=ann.boxes[ann.selected];annSnapshot();ann.gesture={kind:Math.abs(p.x-b.x-b.width)<12/ann.zoom&&Math.abs(p.y-b.y-b.height)<12/ann.zoom?'resize':'move',start:p,box:{...b}};$('ann-class').value=b.class_id}}if(ann.gesture)$('ann-canvas').setPointerCapture(e.pointerId);annPaint()};
$('ann-canvas').onpointermove=e=>{const g=ann.gesture;if(!g)return;const p=annPoint(e),b=ann.boxes[ann.selected];if(g.kind==='draw'){b.x=Math.min(g.start.x,p.x);b.y=Math.min(g.start.y,p.y);b.width=Math.abs(p.x-g.start.x);b.height=Math.abs(p.y-g.start.y)}else if(g.kind==='resize'){b.width=Math.max(1,Math.min(ann.item.width-b.x,p.x-b.x));b.height=Math.max(1,Math.min(ann.item.height-b.y,p.y-b.y))}else{b.x=Math.max(0,Math.min(ann.item.width-b.width,g.box.x+p.x-g.start.x));b.y=Math.max(0,Math.min(ann.item.height-b.height,g.box.y+p.y-g.start.y))}annChanged();annPaint()};
function annEnd(){if(!ann.gesture)return;if(ann.boxes[ann.selected].width<1||ann.boxes[ann.selected].height<1){ann.boxes.splice(ann.selected,1);ann.selected=-1}ann.gesture=null;annChanged();annPaint()}
$('ann-canvas').onpointerup=annEnd;$('ann-canvas').onpointercancel=annEnd;
$('tools-annotate').onclick=()=>navigate('annotate');
$('ann-project').onclick=()=>{if(!ann.busy)$('ann-project-file').click()};
function annProjectManifest(files){return [...files].find(f=>f.name.toLowerCase()==='project.json'&&f.webkitRelativePath.split('/').length===2)}
$('ann-project-file').onchange=safe(async()=>{const files=[...$('ann-project-file').files];$('ann-project-file').value='';if(!files.length||ann.busy)return;const file=annProjectManifest(files);if(!file)throw Error('The selected folder has no project.json at its root. Choose the project folder itself, for example rubber_part, not images/ or the parent projects/ folder.');if(file.size>8*1024*1024)throw Error('Project metadata exceeds 8 MiB.');let manifest;try{manifest=JSON.parse(await file.text())}catch{throw Error('The selected project contains invalid project.json.')}const project=await request('/api/annotate/open',{method:'POST',body:JSON.stringify({id:manifest.id})});await annProject(project.id);notify('')});
$('ann-new').onclick=()=>{$('ann-name').value='';$('ann-slug').value='';$('ann-slug').dataset.edited='';$('ann-project-dialog').showModal()};$('ann-project-cancel').onclick=()=>$('ann-project-dialog').close();
$('ann-project-form').onsubmit=safe(async e=>{e.preventDefault();if(!annLeave())return;const id=$('ann-slug').value;if(!await approve(`Create ${ann.root}/${id}/ with project.json, images/ and annotations/?`))return;const p=await request('/api/annotate/projects',{method:'POST',body:JSON.stringify({id,name:$('ann-name').value,confirmed:true})});$('ann-project-dialog').close();await annProject(p.id)});
$('ann-upload').onclick=()=>{$('ann-files').click()};
$('ann-files').onchange=safe(async()=>{const files=[...$('ann-files').files];$('ann-files').value='';if(!files.length||!ann.project||ann.busy)return;if(!await approve(`Copy ${files.length} images into ${ann.root}/${ann.project.id}/images/ using their original filenames, and update project.json? Originals stay unchanged; identical images are reused; conflicting filenames are rejected.`))return;ann.busy=true;$('ann-upload').disabled=true;let added=0,reused=0,errors=[];try{for(let i=0;i<files.length;i++){const f=files[i];$('ann-progress').textContent=`Uploading ${i+1}/${files.length}: ${f.name}`;try{const uploaded=await request(annBase()+'/images?confirmed=true&filename='+encodeURIComponent(f.name),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:f});if(uploaded.reused)reused++;else added++}catch(e){errors.push(f.name+': '+e.message)}}ann.project=await request(annBase());annGallery();await annRefresh();$('ann-progress').textContent=`${added} added, ${reused} already in project. ${errors.length?errors.join(' | '):'Select an image to label.'}`}finally{ann.busy=false;$('ann-upload').disabled=false}if(!ann.item&&ann.project.images.length)await annOpen(ann.project.images[0])});
$('ann-add-class').onclick=()=>{annEditingClass=null;$('ann-class-name').readOnly=false;$('ann-class-name').value='';$('ann-class-heading').textContent='Add class';$('ann-class-form').querySelector('button[type=submit]').textContent='Add class';annRenderColors();$('ann-class-dialog').showModal()};$('ann-class-cancel').onclick=()=>$('ann-class-dialog').close();
$('ann-class-form').onsubmit=safe(async e=>{e.preventDefault();const editing=annEditingClass;const path=editing===null?annBase()+'/classes':annBase()+'/classes/'+editing+'/color';const data=await request(path,{method:'POST',body:JSON.stringify({name:$('ann-class-name').value,color:document.querySelector('input[name=ann-class-color]:checked')?.value,confirmed:true})});ann.project.classes=data.classes;annClasses();$('ann-class').value=editing===null?data.classes.at(-1).id:editing;$('ann-class-dialog').close();$('ann-class-name').value='';annEditingClass=null;annPaint()});
$('ann-class').onchange=()=>{if(ann.selected<0||ann.suggestionSelected>=0)return;annSnapshot();ann.boxes[ann.selected].class_id=Number($('ann-class').value);annChanged();annPaint()};
for(const mode of ['draw','select'])$('ann-'+mode).onclick=()=>{ann.mode=mode;$('ann-draw').classList.toggle('selected',mode==='draw');$('ann-select').classList.toggle('selected',mode==='select')};
$('ann-fit').onclick=annFit;$('ann-zoom-in').onclick=()=>{ann.zoom=Math.min(4,ann.zoom*1.25);annPaint()};$('ann-zoom-out').onclick=()=>{ann.zoom=Math.max(.05,ann.zoom/1.25);annPaint()};
$('ann-delete').onclick=()=>{if(ann.selected<0)return;annSnapshot();ann.boxes.splice(ann.selected,1);ann.selected=-1;annChanged();annPaint()};$('ann-undo').onclick=()=>annRestore(ann.undo,ann.redo);$('ann-redo').onclick=()=>annRestore(ann.redo,ann.undo);
$('ann-status').onchange=annChanged;
$('ann-save').onclick=safe(async()=>{if(!ann.item||ann.busy)return;const status=$('ann-status').value;const directory=ann.root+'/'+ann.project.id+'/annotations';if(directory!==ann.saveDirectory){if(!await approve(`Save destination changed to ${directory}/${ann.item.id}.json. Continue?`,'Confirm new destination'))return;ann.saveDirectory=directory;$('ann-save-folder').value=directory.replaceAll('/','\\');}ann.busy=true;$('ann-save').disabled=true;try{const result=await request(annBase()+'/labels/'+ann.item.id,{method:'POST',body:JSON.stringify({confirmed:true,revision:ann.revision,boxes:ann.boxes,status})});ann.revision=result.revision;ann.dirty=false;ann.item.status=status;const listed=ann.project.images.find(i=>i.id===ann.item.id);if(listed)listed.status=status;$('ann-dirty').textContent='Saved · '+status;annGallery();annLearningPoll().catch(e=>notify(e.message))}finally{ann.busy=false;$('ann-save').disabled=false}});
window.addEventListener('beforeunload',e=>{if(ann.dirty||ann.suggestions.length){e.preventDefault();e.returnValue=''}});


function guidesEnabled(){try{return localStorage.getItem('workbench-show-guides')==='true'}catch{return false}}
function applyGuideVisibility(){const enabled=guidesEnabled();document.querySelectorAll('[data-guide-block]').forEach(el=>{el.hidden=!enabled});const reason=$('ann-train-reason');if(reason)reason.hidden=!enabled&&!reason.dataset.blocked;document.querySelectorAll('button[title],input[title],label[title],select[title],[data-guide]').forEach(el=>{if(el.hasAttribute('title'))el.dataset.guide=el.getAttribute('title')||'';if(enabled)el.setAttribute('title',el.dataset.guide);else el.removeAttribute('title')});$('view-guides').textContent=enabled?'Hide guides':'Show guides'}
$('view-guides').onclick=()=>{const next=!guidesEnabled();try{localStorage.setItem('workbench-show-guides',String(next))}catch{}applyGuideVisibility();$('view-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'))};
document.addEventListener('click',e=>{if(!$('view-menu').contains(e.target)){$('view-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'))}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('view-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'))}});

document.addEventListener('pointerover',e=>{if(e.target.closest?.('[title],[data-guide]'))applyGuideVisibility()},true);

$('ann-name').oninput=()=>{if(!$('ann-slug').dataset.edited)$('ann-slug').value=$('ann-name').value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[đĐ]/g,'d').toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_+|_+$/g,'').slice(0,64)};
$('ann-slug').oninput=()=>{$('ann-slug').dataset.edited='true'};


function annPaintProposals(ctx){$('ann-proposal-actions').hidden=!ann.suggestions.length;ctx.save();ctx.setLineDash([6/ann.zoom,4/ann.zoom]);ann.suggestions.forEach((b,i)=>{ctx.strokeStyle=i===ann.suggestionSelected?'#b000ff':'#bd74e8';ctx.lineWidth=(i===ann.suggestionSelected?3:1.5)/ann.zoom;ctx.strokeRect(b.x,b.y,b.width,b.height);ctx.fillStyle='#8a24bc';ctx.fillText('AI '+(i+1),b.x+3/ann.zoom,b.y+14/ann.zoom)});ctx.restore();$('ann-proposals').replaceChildren();ann.suggestions.forEach((b,i)=>{const button=document.createElement('button');button.textContent=`AI ${i+1}${b.class_id!=null?' · '+(ann.project.classes.find(c=>c.id===b.class_id)?.name||'?')+' '+Math.round((b.confidence||0)*100)+'%':''} · ${Math.round(b.width)} × ${Math.round(b.height)}`;button.classList.toggle('selected',i===ann.suggestionSelected);button.onclick=()=>{ann.suggestionSelected=i;if(b.class_id!=null)$('ann-class').value=b.class_id;annPaint()};$('ann-proposals').append(button)});$('ann-ai-accept').disabled=ann.suggestionSelected<0||!$('ann-class').value||ann.busy;$('ann-ai-clear').disabled=!ann.suggestions.length||ann.busy;$('ann-ai-accept-all').disabled=!ann.suggestions.length||ann.busy||!ann.suggestions.every(b=>ann.project.classes.some(c=>c.id===b.class_id))}
$('ann-ai-accept').onclick=()=>{if(ann.suggestionSelected<0||!$('ann-class').value||ann.busy)return;annSnapshot();const b=ann.suggestions.splice(ann.suggestionSelected,1)[0];ann.boxes.push({...b,class_id:Number($('ann-class').value),source:b.source||'sam2.1_t'});ann.selected=ann.boxes.length-1;ann.suggestionSelected=ann.suggestions.length?0:-1;annChanged();annPaint()};
$('ann-ai-clear').onclick=()=>{if(ann.busy)return;ann.suggestions=[];ann.suggestionSelected=-1;annPaint()};
$('ann-class').addEventListener('change',()=>{if(ann.image)annPaint()});

function annStartProgress(){const start=performance.now();$('ann-ai-progress').hidden=false;$('ann-editor').setAttribute('aria-busy','true');$('ann-ai-elapsed').textContent='0 s elapsed';const tick=setInterval(()=>{$('ann-ai-elapsed').textContent=Math.floor((performance.now()-start)/1000)+' s elapsed'},500);return ()=>{clearInterval(tick);$('ann-ai-progress').hidden=true;$('ann-editor').setAttribute('aria-busy','false')}}

const annPalette=[['Green','#16a34a'],['Red','#dc2626'],['Blue','#2563eb'],['Orange','#ea580c'],['Yellow','#eab308'],['Purple','#9333ea'],['Cyan','#0891b2'],['Pink','#db2777']];
function annClassColor(id){return ann.project?.classes.find(c=>c.id===id)?.color||annPalette[((Number(id)||0)%annPalette.length+annPalette.length)%annPalette.length][1]}
function annColorText(hex){const rgb=hex.slice(1).match(/../g).map(x=>parseInt(x,16));return rgb[0]*.299+rgb[1]*.587+rgb[2]*.114>145?'#111':'#fff'}
function annRenderColors(selectedColor=null){const next=(ann.project?.classes.length||0)%annPalette.length;$('ann-color-options').replaceChildren();annPalette.forEach(([name,color],i)=>{const label=document.createElement('label');label.className='ann-color-swatch';label.style.background=color;label.style.color=annColorText(color);label.title=name;const input=document.createElement('input');input.type='radio';input.name='ann-class-color';input.value=color;input.checked=selectedColor?color===selectedColor:i===next;input.setAttribute('aria-label',name);label.append(input);$('ann-color-options').append(label)})}


let annLearningState={proposals:{},models:[]},annLearningFetching=false;
function annSeedButton(){const selectedModel=$('ann-seed-model').value;const selectedInfo=annLearningState.models?.find(m=>m.id===selectedModel);$('ann-proposal-folder').textContent=ann.project&&selectedInfo?'Model: '+(selectedInfo.name||selectedModel)+' · Proposal folder: '+(ann.root+'/'+ann.project.id+'/training/'+selectedModel).replaceAll('/','\\'):'';$('ann-predict-threshold').textContent='Predict filter: '+Math.round(Number($('ann-seed-confidence').value)*100)+'% minimum confidence';$('ann-autolabel-image').disabled=!ann.item||ann.item.status==='reviewed'||ann.busy||annLearningState.gpu_busy||!annLearningState.models?.length;const result=annLearningState.proposals?.[ann.item?.id];const reason=!ann.item?'Select an image.':ann.item.status==='reviewed'?'Reviewed image: saved labels are protected.':ann.busy?'AI is processing.':!result?'No saved detector proposals for this image. Run Auto Label this image or Auto Label unlabeled images.':result.error?result.error:result.sha256!==ann.item.sha256?'Image changed: run Auto Label again.':'';$('ann-seed-load').disabled=!!reason;$('ann-seed-load').title=reason||'Load the latest saved detector result for this image';if(!ann.busy&&!ann.dirty)$('ann-image-ai-status').textContent=reason||(result.boxes?.length||0)+' saved proposals available from '+(annLearningState.models.find(m=>m.id===result.model_id)?.name||result.model_id);}
async function annLearningPoll(){if(!ann.project||annLearningFetching)return;annLearningFetching=true;const projectId=ann.project.id;try{const data=await request(annBase()+'/learning');if(ann.project?.id!==projectId)return;annLearningState=data;$('ann-recommendation').textContent=data.reviewed<10?'Trial suggestion for '+data.reviewed+' Reviewed images: initial Train 20 epochs; Update 5–10 epochs; Confidence 0.10–0.15 to inspect weak detections. Small dataset: review more varied examples.': 'Trial suggestion: initial Train 20 epochs; Update 5–10 epochs; Confidence 0.15–0.25. Compare results before increasing epochs.';$('ann-recommendation').textContent+=' Heuristic starting values, not validated optimal settings. Confidence filters predictions; it does not train the model.';$('ann-learning').hidden=false;$('ann-learning-counts').textContent=`${data.reviewed} Reviewed images · ${data.reviewed_boxes} object boxes · ${data.unlabelled} unlabeled images`;$('ann-learning-warning').textContent=data.warnings.join(' ');$('ann-train-reason').dataset.blocked=data.train_blocked?'true':'';$('ann-train-reason').hidden=!guidesEnabled()&&!data.train_blocked;document.querySelectorAll('[data-guide-block]').forEach(el=>{el.hidden=!guidesEnabled()});$('ann-train-reason').textContent=data.train_blocked||'Ready for a trial seed fit. Each Train creates a separate snapshot and model version.';$('ann-train').disabled=!data.can_train||ann.busy;const current=$('ann-seed-model').value;$('ann-seed-model').replaceChildren(new Option(data.models.length?'Choose a trained model':'Train a model first',''));const baseOption=new Option('yolo11n.pt · Pretrained — Train initialization only','pretrained');baseOption.disabled=true;$('ann-seed-model').add(baseOption,0);for(const m of data.models)$('ann-seed-model').add(new Option(m.name||m.id,m.id));if(data.models.some(m=>m.id===current))$('ann-seed-model').value=current;else if(data.models.length)$('ann-seed-model').value=data.models[0].id;$('ann-update-model').disabled=!data.models.length||!data.reviewed_boxes||data.gpu_busy||ann.busy;$('ann-autolabel').disabled=!data.models.length||data.gpu_busy||!data.unlabelled||ann.busy;const active=data.active,running=active&&['starting','running'].includes(active.status);$('ann-learning-progress').hidden=!running;if(active){$('ann-learning-status').textContent=`${active.kind}: ${active.status} · ${active.kind==='train'?'epoch '+(active.epoch||0)+'/'+(active.epochs||'?'):(active.processed||0)+'/'+(active.total||'?')+' images'} · ${active.message||''}${running?' · Esc to cancel':''}`;const total=active.epochs||active.total;if(total){$('ann-learning-progress').max=total;$('ann-learning-progress').value=active.epoch||active.processed||0;$('ann-learning-status').textContent+=' · '+Math.floor(100*(active.epoch||active.processed||0)/total)+'% ('+(active.kind==='train'?'completed epochs, not elapsed time':'processed images')+')'}else $('ann-learning-progress').removeAttribute('value')}else $('ann-learning-status').textContent=data.models.length?'Trained models available. Select one to prelabel unlabeled images.':'No completed training run yet.';$('ann-autolabel-help').textContent=data.models.length?'Auto Label generates box, class and confidence proposals. Open an image and Load detector proposals, review, then Save. Draft/Reviewed labels are kept.':'No model yet: review some labels, then click Train YOLO11n before Auto Label.';annSeedButton()}finally{annLearningFetching=false}}
$('ann-train').onclick=safe(async()=>{if(!ann.project)return;if(ann.dirty||ann.suggestions.length)throw Error('Save labels and finish or discard pending proposals before starting Train.');await annLearningPoll();if(!annLearningState.can_train)throw Error(annLearningState.train_blocked);const epochs=Number($('ann-train-epochs').value);if(!Number.isInteger(epochs)||epochs<1||epochs>100)throw Error('Epochs must be a whole number from 1 to 100.');if(!await approve(`Create a new training/yolo11n_<DDMMYY>_<HHMMSS>_<N>img/ under ${ann.root}/${ann.project.id}/ with a snapshot of ${annLearningState.reviewed} Reviewed images, YOLO labels, YAML/JSON settings, model PT, CSV and log TXT? Train ${epochs} epochs. This is a seed fit with no independent validation. ${annLearningState.warnings.join(' ')}`,'Start training'))return;await request(annBase()+'/train',{method:'POST',body:JSON.stringify({confirmed:true,epochs})});await annLearningPoll()});
$('ann-autolabel').onclick=safe(async()=>{if(!ann.project||ann.busy)return;const model=$('ann-seed-model').value;if(!model)throw Error('Train a detector first, then select its model version.');await request(annBase()+'/autolabel',{method:'POST',body:JSON.stringify({confirmed:true,model_id:model,confidence:Number($('ann-seed-confidence').value)})});await annLearningPoll()});
$('ann-seed-load').onclick=safe(async()=>{if(!ann.item||ann.busy)return;if(ann.item.status==='reviewed')throw Error('This image is Reviewed; detector proposals are not loaded automatically.');const result=annLearningState.proposals?.[ann.item.id];if(!result||result.error)throw Error(result?.error||'No detector proposals for this image. Run Auto Label first.');if(result.sha256!==ann.item.sha256)throw Error('The image changed since Auto Label. Run it again before using these proposals.');if(ann.suggestions.length&&!confirm('Replace pending AI proposals? Existing annotation boxes stay unchanged.'))return;ann.suggestions=JSON.parse(JSON.stringify(result.boxes));ann.suggestionSelected=ann.suggestions.length?0:-1;if(ann.suggestions.length)$('ann-class').value=ann.suggestions[0].class_id;$('ann-progress').textContent=`${ann.suggestions.length} detector proposals loaded from ${result.model_id}. Check boxes and classes before accepting. No labels saved.`;annPaint()});
$('ann-ai-accept-all').onclick=()=>{if(ann.busy||!ann.suggestions.length||!ann.suggestions.every(b=>ann.project.classes.some(c=>c.id===b.class_id)))return;annSnapshot();ann.boxes.push(...ann.suggestions.map(b=>({...b})));ann.suggestions=[];ann.suggestionSelected=-1;ann.selected=ann.boxes.length-1;annChanged();annPaint()};
setInterval(()=>{if(page==='annotate'&&ann.project)annLearningPoll().catch(e=>{$('ann-learning-status').textContent=e.message})},2500);

let annEditingClass=null;
$('ann-class').oncontextmenu=e=>{e.preventDefault();if(!ann.project||!$('ann-class').value)return;const item=ann.project.classes.find(c=>c.id===Number($('ann-class').value));if(!item)return;annEditingClass=item.id;$('ann-class-name').value=item.name;$('ann-class-name').readOnly=true;$('ann-class-heading').textContent='Class color · '+item.name;$('ann-class-form').querySelector('button[type=submit]').textContent='Save color';annRenderColors(annClassColor(item.id));$('ann-class-dialog').showModal()};

$('ann-autolabel-image').onclick=safe(async()=>{
 if(!ann.item||ann.busy)return;
 if(ann.item.status==='reviewed')throw Error('Choose a non-Reviewed image. Reviewed labels are protected.');
 const model=$('ann-seed-model').value;if(!model)throw Error('Choose a trained model above.');
 if((ann.boxes.length||ann.suggestions.length)&&!confirm('Replace the working boxes on this image with detector predictions? Saved labels stay unchanged until Save. Undo restores these working boxes.'))return;
 const imageId=ann.item.id,projectId=ann.project.id;
 const modelName=annLearningState.models.find(m=>m.id===model)?.name||model;
 ann.busy=true;annSeedButton();$('ann-save').disabled=true;$('ann-image-ai-status').textContent='Detector is processing this image…';
 try{
  await request(annBase()+'/autolabel',{method:'POST',body:JSON.stringify({confirmed:true,model_id:model,image_id:imageId,confidence:Number($('ann-seed-confidence').value)})});
  for(;;){
   await new Promise(resolve=>setTimeout(resolve,500));
   const state=await request(annBase()+'/learning');
   const active=state.active;
   if(!active||active.status==='error'||active.status==='cancelled')throw Error(active?.message||'Detector job is unavailable.');
   if(active.status!=='completed')continue;
   const result=active.results?.[imageId];
   if(!result||result.error)throw Error(result?.error||'No result for this image.');
   if(ann.project.id!==projectId||ann.item.id!==imageId)return;
   if(result.sha256!==ann.item.sha256)throw Error('Image changed; run Auto Label again.');
   annSnapshot();ann.boxes=JSON.parse(JSON.stringify(result.boxes));ann.suggestions=[];ann.suggestionSelected=-1;ann.selected=-1;$('ann-status').value='draft';annChanged();annPaint();
   $('ann-image-ai-status').textContent=ann.boxes.length+' predicted boxes · '+modelName+'. Edit boxes/classes, then Save. No labels saved automatically.';break;
  }
 }catch(e){$('ann-image-ai-status').textContent='Auto Label failed: '+e.message;throw e}
 finally{ann.busy=false;$('ann-save').disabled=!ann.item;await annLearningPoll();annSeedButton()}
});

$('ann-update-model').onclick=safe(async()=>{
 if(!ann.project||ann.busy)return;
 if(ann.dirty||ann.suggestions.length){$('ann-update-feedback').textContent='Update has NOT started: save your labels, then accept or discard pending proposals before retrying.';throw Error('Save labels and finish pending proposals before updating the model.');}
 await annLearningPoll();
 const parent=$('ann-seed-model').value;
 if(!parent)throw Error('Select a completed model to update.');
 if(!annLearningState.reviewed_boxes)throw Error('Save object labels as Reviewed first.');
 const epochs=Number($('ann-train-epochs').value);
 if(!Number.isInteger(epochs)||epochs<1||epochs>100)throw Error('Epochs must be between 1 and 100.');
 if(!await approve(`Fine-tune ${parent} for ${epochs} epochs using ALL ${annLearningState.reviewed} saved Reviewed images? Write a new snapshot and model version in ${ann.root}/${ann.project.id}/training/yolo11n_<DDMMYY>_<HHMMSS>_<N>img/ (images, TXT, YAML, JSON, PT, CSV and log TXT). Keep the selected model unchanged. Accuracy improvement is not guaranteed. ${annLearningState.warnings.join(' ')}`,'Update model'))return;
 $('ann-update-feedback').textContent='Starting model update… preparing Reviewed snapshot and loading weights.';$('ann-learning-progress').hidden=false;$('ann-learning-progress').removeAttribute('value');$('ann-update-model').disabled=true;try{await request(annBase()+'/train',{method:'POST',body:JSON.stringify({confirmed:true,epochs,parent_model:parent})});$('ann-update-feedback').textContent='Update submitted. Progress below reports completed epochs; preparation can take time.';}catch(e){$('ann-update-feedback').textContent='Update failed to start: '+e.message;$('ann-learning-progress').hidden=true;throw e}
 $('ann-learning-status').textContent='Updating selected model…';await annLearningPoll();
});

let annCancellingJob=false;
window.addEventListener('keydown',e=>{
 if(e.key!=='Escape'||page!=='annotate'||document.querySelector('dialog[open]')||annCancellingJob)return;
 const active=annLearningState.active;
 if(!ann.project||!active||!['starting','running'].includes(active.status))return;
 e.preventDefault();annCancellingJob=true;
 $('ann-learning-status').textContent='Cancelling AI job… Saved labels are kept.';
 request(annBase()+'/learning/cancel',{method:'POST',body:'{}'})
 .then(()=>annLearningPoll()).catch(e=>notify(e.message)).finally(()=>{annCancellingJob=false});
});

let developmentReloadPending=false;
function developmentReloadBlocked(){
 return ann.dirty||ann.suggestions.length||ann.busy||!!document.querySelector('dialog[open]')||['starting','running'].includes(annLearningState.active?.status)||annLearningState.gpu_busy;
}
function tryDevelopmentReload(){
 if(!developmentReloadPending)return;
 if(developmentReloadBlocked()){notify('Interface update waiting: save labels and finish pending proposals/AI work. The page will refresh when safe.');return;}
 sessionStorage.setItem('workbench-state',JSON.stringify({page,zoom:typeof zoom==='number'?zoom:1}));
 developmentReloadPending=false;location.reload();
}
setInterval(tryDevelopmentReload,1500);

$('ann-seed-model').oncontextmenu=safe(async e=>{
 e.preventDefault();const id=$('ann-seed-model').value;
 if(!ann.project||!id||id==='pretrained')return;
 const model=annLearningState.models.find(m=>m.id===id);if(!model)return;
 const url=annBase()+'/models/'+encodeURIComponent(id);
 const preview=await request(url+'/delete-preview');
 if(!await approve('Permanently delete weights for '+(model.name||id)+'?\n'+preview.paths.join('\n')+'\nThis model will no longer be usable. Images, labels, snapshots and training history are retained. Child models already trained from it remain usable.','Delete model weights'))return;
 await request(url+'/delete',{method:'POST',body:JSON.stringify({confirmed:true,paths:preview.paths})});
 await annLearningPoll();
});

$('ann-seed-confidence').addEventListener('input',annSeedButton);

$('ann-seed-model').addEventListener('change',annSeedButton);

$('ann-image-filter').onchange=()=>{if(ann.project)annGallery()};
function annResizeImageList(width){const panel=$('ann-editor');const maximum=Math.max(140,Math.min(400,panel.clientWidth-350));width=Math.max(140,Math.min(maximum,width));panel.style.setProperty('--ann-images-width',width+'px');$('ann-images-resize').setAttribute('aria-valuenow',Math.round(width));$('ann-images-resize').setAttribute('aria-valuemax',Math.round(maximum))}
$('ann-images-resize').onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();const handle=e.currentTarget;handle.setPointerCapture(e.pointerId);const left=handle.parentElement.getBoundingClientRect().left;handle.onpointermove=event=>annResizeImageList(event.clientX-left);const stop=()=>{handle.onpointermove=null;handle.onpointerup=null;handle.onpointercancel=null};handle.onpointerup=stop;handle.onpointercancel=stop};
$('ann-images-resize').onkeydown=e=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();const width=$('ann-images-resize').parentElement.getBoundingClientRect().width;annResizeImageList(e.key==='Home'?140:e.key==='End'?400:width+(e.key==='ArrowRight'?10:-10))};

async function annDeleteImage(item){
 if(ann.busy)return;
 const projectId=ann.project.id,url=annBase()+'/images/'+encodeURIComponent(item.id);
 const preview=await request(url+'/delete-preview');
 if(!await approve('Permanently delete '+item.filename+' and its saved labels?\n'+preview.paths.join('\n')+'\nTraining snapshots and models are kept. Unsaved edits to this image will be discarded.','Delete image'))return;
 if(ann.project?.id!==projectId)return;
 ann.busy=true;
 try{
  await request(url+'/delete',{method:'POST',body:JSON.stringify({...preview,confirmed:true})});
  ann.project=await request(annBase());
  if(ann.item?.id===item.id){ann.item=null;ann.image=null;ann.boxes=[];ann.suggestions=[];ann.selected=-1;ann.suggestionSelected=-1;ann.undo=[];ann.redo=[];ann.dirty=false;$('ann-canvas').hidden=true;$('ann-empty').hidden=false;$('ann-boxes').replaceChildren();$('ann-proposals').replaceChildren();$('ann-proposal-actions').hidden=true;$('ann-image-info').textContent='';$('ann-image-ai-status').textContent='Image deleted.';$('ann-dirty').textContent='';$('ann-save-folder').value='';$('ann-save').disabled=true;}
  annGallery();
 }finally{ann.busy=false;annSeedButton();await annLearningPoll()}
}

async function loadModels(){
 $('models-message').textContent='Loading models…';
 const data=await request('/api/models');$('models-list').replaceChildren();
 for(const m of data.models){const card=document.createElement('details');const summary=document.createElement('summary');summary.textContent=m.name+' · '+m.status;card.append(summary);const dl=document.createElement('dl');for(const [key,value] of Object.entries(m)){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key;dd.textContent=typeof value==='object'?JSON.stringify(value):String(value??'—');dl.append(dt,dd)}card.append(dl);$('models-list').append(card)}
 applySectionsDefault();$('models-message').textContent=data.models.length+' models · Read-only information; selecting an entry does not activate inference.';
}
$('models-refresh').onclick=safe(loadModels);

let infLoading=false,infStarting=false;let inferenceDrawTimes=[];
async function infModels(){const project=$('inf-project').value,previous=$('inf-model').value;$('inf-model').replaceChildren();if(project){const d=await request('/api/annotate/projects/'+encodeURIComponent(project)+'/learning');for(const m of d.models)$('inf-model').add(new Option(m.name||m.id,m.id));if(d.models.some(m=>m.id===previous))$('inf-model').value=previous;}renderInferenceState(state)}
async function infProjects(){if(infLoading)return;infLoading=true;try{const d=await request('/api/annotate/projects'),previous=$('inf-project').value;$('inf-project').replaceChildren();for(const p of d.projects)$('inf-project').add(new Option(p.name,p.id));if(d.projects.some(p=>p.id===previous))$('inf-project').value=previous;await infModels()}catch(e){$('inf-reason').textContent=e.message}finally{infLoading=false}}
function renderInferenceState(s){if(!s)return;renderPerformance(s);$('inf-loading').hidden=!(infStarting||(!s.error&&s.inference?.configuration&&['STARTING','RUNNING'].includes(s.acquisition)&&!s.inference.processed_frames));const active=!!s.inference?.configuration;const running=['STARTING','RUNNING'].includes(s.acquisition);const reason=s.mode==='online'&&s.connection!=='CONNECTED'?'Connect a camera.':s.mode==='offline'&&!s.metadata?.file_name?'Open an offline video.':!$('inf-model').value?'Choose a project with an available trained model.':!Number.isFinite(Number($('inf-confidence').value))||Number($('inf-confidence').value)<.01||Number($('inf-confidence').value)>.99?'Set confidence between 0.01 and 0.99.':'';$('inf-run').disabled=!!reason||active||infStarting;$('inf-stop').disabled=!active;for(const id of ['inf-algorithm','inf-project','inf-model','inf-confidence'])$(id).disabled=active||infStarting;$('inf-reason').textContent=reason||(active?'Pause/Resume with playback. Stop inference before changing configuration.':s.mode==='online'?'Ready. Run starts live inference; no recording.':'Ready. Run starts from the current video frame; Play alone shows raw video.');const f=s.inference?.processing_fps;$('inf-status').textContent=active?['Inference: '+(s.error?'Error':s.acquisition),'Model: '+s.inference.configuration.model,'Current boxes: '+(s.inference.boxes?.length||0),'Saving: Off — no files saved'].join('\n'):'Inference off';$('inference-panel').hidden=page!=='home'}
function drawInference(canvas,s){if(!s.inference?.configuration||!$('inf-boxes').checked)return;const ctx=canvas.getContext('2d');ctx.lineWidth=3;ctx.font='20px sans-serif';for(const b of s.inference.boxes||[]){ctx.strokeStyle=b.label.toUpperCase()==='NG'?'#dc2626':'#16a34a';ctx.strokeRect(b.x,b.y,b.width,b.height);if($('inf-labels').checked){const text=b.label+' '+Math.round(b.confidence*100)+'%';ctx.fillStyle=ctx.strokeStyle;ctx.fillRect(b.x,b.y,ctx.measureText(text).width+8,26);ctx.fillStyle='white';ctx.fillText(text,b.x+4,b.y+21)}}}
$('inf-project').onchange=safe(infModels);$('inf-model').onchange=()=>renderInferenceState(state);$('inf-confidence').oninput=()=>renderInferenceState(state);
$('inf-run').onclick=safe(async()=>{infStarting=true;$('inf-loading').hidden=false;$('inf-run').disabled=true;$('inf-status').textContent='Loading model and starting inference…';try{renderState(await request('/api/workbench/inference',{method:'POST',body:JSON.stringify({action:'run',algorithm:$('inf-algorithm').value,project:$('inf-project').value,model:$('inf-model').value,confidence:Number($('inf-confidence').value)})}))}catch(e){$('inf-status').textContent='Inference failed: '+e.message;throw e}finally{infStarting=false;renderInferenceState(state)}});
$('inf-stop').onclick=safe(async()=>renderState(await request('/api/workbench/inference',{method:'POST',body:JSON.stringify({action:'stop'})})));
infProjects();

function applySectionsDefault(){let expanded=true;try{expanded=localStorage.getItem('workbench-sections-expanded')!=='false'}catch{}document.querySelectorAll('#workspace details,#ann-learning,#models-list details').forEach(el=>{el.open=expanded});$('view-expand').setAttribute('aria-checked',String(expanded));}
$('view-expand').onclick=()=>{const value=$('view-expand').getAttribute('aria-checked')!=='true';try{localStorage.setItem('workbench-sections-expanded',String(value))}catch{}applySectionsDefault();$('view-menu').hidden=true;document.querySelectorAll('#menu [aria-haspopup=menu]').forEach(b=>b.setAttribute('aria-expanded','false'))};
applySectionsDefault();

function renderPerformance(s){const inf=s.inference||{},run=inf.run;const count=run&&!inf.configuration?(run.processed_frames||0):(inf.processed_frames||0);const seconds=run&&!inf.configuration?run.processing_seconds:null;const fps=seconds?count/seconds:inf.configuration?inf.processing_fps:null;const running=['STARTING','RUNNING'].includes(s.acquisition);const now=performance.now();inferenceDrawTimes=inferenceDrawTimes.filter(t=>now-t<2000);const display=running&&inferenceDrawTimes.length>1?(inferenceDrawTimes.length-1)*1000/(inferenceDrawTimes.at(-1)-inferenceDrawTimes[0]):null;const progress=run&&run.total?count+' / '+run.total+' · '+Math.min(100,Math.floor(count/run.total*100))+'%':'—';table('performance-values',{'State':s.error?'Error':run?.status||(running?'Playing':s.frame?'Paused':'Idle'),'Progress':s.mode==='online'&&run?count+' frames (live)':progress,'Source time':run?.video_time_s!=null?run.video_time_s.toFixed(3)+' s':'—','Elapsed since Run':run?run.elapsed_s.toFixed(1)+' s':'—','Processing FPS (avg)':fps?fps.toFixed(1):'—','Processing ms/frame (avg)':fps?(1000/fps).toFixed(1):'—','Display FPS (2 s)':display&&Number.isFinite(display)?display.toFixed(1):'—','Received FPS (wall)':s.mode==='online'&&running&&s.acquisition_fps?s.acquisition_fps.toFixed(1):'—'});table('run-details-values',{'Model':inf.configuration?.model||'—','Run start frame':run?.start_frame??'—','Viewer frame':s.frame?.id??'—','Viewer time':s.frame?s.frame.timestamp_s.toFixed(3)+' s':'—','Current boxes':inf.boxes?.length??0,'Averages':'Include model cold start; processing only','Elapsed':'Includes pauses; frozen while paused/done','Saving':'Off — no files saved'});}


setInterval(()=>{if(page==='home'&&!infLoading&&!infStarting&&!state.inference?.configuration&&!$('inf-model').options.length)infProjects()},3000);
