const socket = io({ transports: ['websocket'], reconnection: true, reconnectionAttempts: Infinity, timeout: 20000 });

let playlist = [];
let idx = 0;
let timer = null;
let playing = true;
let fitMode = 'contain';
let wakeLock = null;

const stage = document.getElementById("stage");
const statusEl = document.getElementById("status");
const countEl = document.getElementById("count");
const durInput = document.getElementById("duration");
const vidDurInput = document.getElementById("videoDuration");
const playPauseBtn = document.getElementById("playPause");
const fitSelect = document.getElementById("fitMode");
const fsBtn = document.getElementById("goFullscreen");

// 1 único <video> reutilizado
const videoEl = document.createElement('video');
videoEl.preload = 'metadata';     // leve p/ TV box fraca
videoEl.muted = true;
videoEl.playsInline = true;
videoEl.controls = true;
videoEl.style.width = '100%';
videoEl.style.height = '100%';
videoEl.style.objectFit = 'contain';

function stableUrl(it){ return `${it.url}?v=${it.ver}`; }
function setStatus(m){ statusEl.textContent = m; }
function clearTimer(){ if (timer) clearTimeout(timer); timer = null; }
function scheduleNext(ms){ clearTimer(); if (playing) timer = setTimeout(next, ms); }
function applyFitMode(el){ el.style.objectFit = fitMode; el.style.objectPosition = 'center center'; }

function cleanupStage(){
  const old = stage.querySelector('video');
  if (old){ try{ old.pause(); old.removeAttribute('src'); old.load(); }catch{} }
  stage.innerHTML = '';
}

// Fullscreen/WakeLock
async function enterFullscreen(){ try{ if(!document.fullscreenElement) await document.documentElement.requestFullscreen(); }catch{} }
document.addEventListener('keydown', e => { if ((e.key||'').toLowerCase()==='f') enterFullscreen(); });
async function requestWakeLock(){ try{ if('wakeLock' in navigator){ const wl=await navigator.wakeLock.request('screen'); wl.addEventListener('release',()=>{});} }catch{} }
document.addEventListener('visibilitychange', ()=>{ if(document.visibilityState==='visible' && wakeLock===null) requestWakeLock(); });
fsBtn.addEventListener('click', async ()=>{ fsBtn.hidden = true; await enterFullscreen(); await requestWakeLock(); });
stage.addEventListener('dblclick', ()=> enterFullscreen());

// Playlist
async function fetchPlaylist(){
  const r = await fetch('/api/files', { cache: 'no-store' });
  const data = await r.json();
  updatePlaylist(data.items || []);
}
function updatePlaylist(items){
  playlist = items;
  countEl.textContent = `${playlist.length} arquivo(s)`;
  if (!playlist.length){ stage.innerHTML = `<div style="opacity:.7">Coloque arquivos em media/</div>`; return; }
  idx = Math.min(idx, playlist.length - 1);
  show(idx);
}
function next(){ if (!playlist.length) return; idx = (idx + 1) % playlist.length; show(idx); }
function prev(){ if (!playlist.length) return; idx = (idx - 1 + playlist.length) % playlist.length; show(idx); }

function preloadNext(i){
  if (!playlist.length) return;
  const next = playlist[(i + 1) % playlist.length];
  if (!next) return;
  if (next.type === 'image'){
    const im = new Image();
    im.decoding = 'async';
    im.src = `/thumb/1280x720/${encodeURIComponent(next.name)}?v=${next.ver}`;
  } else {
    const v = document.createElement('video');
    v.preload = 'metadata';
    v.src = stableUrl(next);
  }
}

// MDN: buffered/TimeRanges para saber segundos à frente
function bufferedAheadSec(video){
  try{
    const t = video.currentTime, br = video.buffered;
    for (let i=0;i<br.length;i++){
      const start = br.start(i), end = br.end(i);
      if (t >= start && t <= end) return Math.max(0, end - t);
    }
  }catch{}
  return 0;
}

// Espera robusta: readyState + canplay/canplaythrough + polling leve
async function waitUntilBuffered(video, {minBufferSec=3, timeoutMs=12000}={}){
  return new Promise((resolve)=>{
    let done = false;
    const deadline = Date.now() + timeoutMs;

    const tryResolve = ()=>{
      if (done) return;
      const rs = video.readyState; // 0..4
      const ahead = bufferedAheadSec(video);
      // HAVE_FUTURE_DATA (3), HAVE_ENOUGH_DATA (4)
      if ((rs >= 3 && ahead >= minBufferSec) || rs === 4){ done = true; cleanup(); resolve(); }
      else if (Date.now() > deadline){ done = true; cleanup(); resolve(); }
    };

    const onCanPlay = tryResolve;
    const onCanPlayThrough = tryResolve;
    const onProgress = tryResolve;
    const onLoadedData = tryResolve;
    const poll = setInterval(tryResolve, 150);

    function cleanup(){
      clearInterval(poll);
      video.removeEventListener('canplay', onCanPlay);
      video.removeEventListener('canplaythrough', onCanPlayThrough);
      video.removeEventListener('progress', onProgress);
      video.removeEventListener('loadeddata', onLoadedData);
    }

    video.addEventListener('canplay', onCanPlay);
    video.addEventListener('canplaythrough', onCanPlayThrough);
    video.addEventListener('progress', onProgress);
    video.addEventListener('loadeddata', onLoadedData);
    tryResolve();
  });
}

function show(i){
  const it = playlist[i];
  if (!it) return;
  setStatus(`${i+1}/${playlist.length} — ${decodeURIComponent(it.name)}`);
  cleanupStage();
  clearTimer();

  // IMAGENS: sempre via /thumb (já vem do tamanho da tela)
  if (it.type === 'image'){
    const img = document.createElement('img');
    img.alt = it.name;
    img.decoding = 'async';
    img.src = `/thumb/1280x720/${encodeURIComponent(it.name)}?v=${it.ver}`;
    applyFitMode(img);
    stage.appendChild(img);
    scheduleNext((Number(durInput.value)||8)*1000);
    preloadNext(i);
    return;
  }

  // VÍDEO: esperar buffer suficiente, tocar completo e avançar NO 'ended'
  if (it.type === 'video'){
    const url = stableUrl(it);

    // recria listeners limpos mantendo o mesmo <video> global
    const clone = videoEl.cloneNode(true);
    videoEl.replaceWith(clone);
    Object.assign(videoEl, clone);

    videoEl.preload = 'metadata';  // leve
    videoEl.src = url;
    applyFitMode(videoEl);
    stage.appendChild(videoEl);

    videoEl.addEventListener('ended', () => next(), { once:true });

    // backup "pelo tempo restante", recalculado (nunca corta antes do fim)
    let backupTimer = null;
    const clearBackup = ()=>{ if (backupTimer){ clearTimeout(backupTimer); backupTimer = null; } };
    const scheduleBackup = ()=>{
      clearBackup();
      if (isFinite(videoEl.duration)){
        const remain = Math.max(0, videoEl.duration - videoEl.currentTime);
        backupTimer = setTimeout(()=>{ if(!videoEl.ended) next(); }, (remain + 0.5) * 1000);
      }
    };
    videoEl.addEventListener('playing', scheduleBackup, { once:true });
    videoEl.addEventListener('timeupdate', scheduleBackup);
    videoEl.addEventListener('ended', clearBackup, { once:true });

    videoEl.addEventListener('loadedmetadata', async ()=>{
      const minBuf = Math.min(5, Math.max(3, isFinite(videoEl.duration) ? Math.min(5, videoEl.duration/10) : 3));
      await waitUntilBuffered(videoEl, { minBufferSec: minBuf, timeoutMs: 12000 });
      try{ await videoEl.play(); }catch{}
    }, { once:true });

    videoEl.load();
    preloadNext(i);
    return;
  }
}

// Controles
document.getElementById("next").onclick  = ()=>{ playing = true; next(); };
document.getElementById("prev").onclick  = ()=>{ playing = true; prev(); };
playPauseBtn.onclick = ()=>{
  playing = !playing;
  playPauseBtn.textContent = playing ? "Pausar" : "Reproduzir";
  if (playing) scheduleNext(300); else clearTimer();
};
durInput.onchange = ()=> scheduleNext(Number(durInput.value)*1000);
vidDurInput.onchange = ()=> scheduleNext(Number(vidDurInput.value)*1000);
fitSelect.onchange = e => { fitMode = e.target.value; const m = stage.querySelector('img,video'); if (m) applyFitMode(m); };

socket.on("playlist", items => updatePlaylist(items));
fetchPlaylist();
