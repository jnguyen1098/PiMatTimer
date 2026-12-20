"use strict";

// Pixels come from Xvfb. The browser never recreates the Tk layout or runs a timer.
const $ = id => document.getElementById(id);
const canvas = $("screen");
const context = canvas.getContext("2d", {alpha: false});
const token = document.querySelector('meta[name="screen-token"]').content;
const keys = [new Set(), new Set()];
const pads = [$("left"), $("right")];
let connected = true, ready = false, queue = Promise.resolve(), frameBlob;
let recorder, chunks, clipURL, started, ticker, refreshTimer;
let windowStart = performance.now(), frames = 0;

async function api(path, event) {
  const headers = {"X-Screen-Token": token};
  const options = {headers, cache: "no-store", signal: AbortSignal.timeout(7000)};
  if (event) {
    headers["Content-Type"] = "application/json";
    Object.assign(options, {body: JSON.stringify(event), method: "POST", keepalive: true});
  }
  const r = await fetch(path, options);
  if (!r.ok) throw Error("Preview unavailable");
  return r;
}

function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

function stop(ended = false) {
  if (!connected) return;
  connected = false;
  clearTimeout(refreshTimer);
  if (recorder?.state === "recording") recorder.stop();
  for (const b of [...pads, $("reset"), $("end"), $("record")]) b.disabled = true;
  $("connection").className = "live offline";
  $("connection").textContent = ended ? "Preview ended" : "Disconnected";
  $("fps").textContent = "Last frame";
  notice(ended ? "Preview ended. The practice timer stays open." :
    "Preview connection lost. Restart the screen command and reload this page.");
}

function send(event) {
  queue = queue.then(async () => {
    if (!connected) return;
    const r = await api("/input", event);
    const result = await r.json();
    if (result.ended) stop(true);
  }).catch(() => stop());
  return queue;
}

function light() {
  keys.forEach((held, i) => {
    pads[i].setAttribute("aria-pressed", String(Boolean(held.size)));
    $("pin" + i).classList.toggle("down", Boolean(held.size));
  });
}

function change(pad, source, down) {
  if (!connected || !ready) return;
  const held = keys[pad];
  const before = Boolean(held.size);
  if (down) held.add(source);
  else held.delete(source);
  if (before !== Boolean(held.size)) {
    light();
    send({action:"pad", pad, down});
  }
}

function release() {
  if (keys.some(held => held.size)) {
    keys.forEach(held => held.clear());
    light();
    send({action:"release"});
  }
}

pads.forEach((button, i) => {
  button.addEventListener("pointerdown", e => {
    if (e.button !== 0) return;
    e.preventDefault();
    button.setPointerCapture(e.pointerId);
    change(i, e.pointerId, true);
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    button.addEventListener(type, e => change(i, e.pointerId, false));
  }
  button.oncontextmenu = e => e.preventDefault();
});
for (const type of ["keydown", "keyup"]) {
  window.addEventListener(type, e => {
    const pad = ["KeyF","KeyJ"].indexOf(e.code);
    if (pad < 0 || e.repeat || e.isComposing ||
        (type === "keydown" && (e.altKey || e.ctrlKey || e.metaKey))) return;
    e.preventDefault();
    change(pad, e.code, type === "keydown");
  });
}
window.addEventListener("blur", release);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) release();
  else { frames = 0; windowStart = performance.now(); }
});

canvas.addEventListener("click", e => {
  if (!ready || !connected) return;
  const rect = canvas.getBoundingClientRect();
  // Click coordinates are integral CSS pixels, even if a centred canvas starts
  // on a fractional pixel. Quantise the origin in the same coordinate space.
  const x = Math.min(479, Math.max(0, Math.floor((e.clientX - Math.floor(rect.left)) * 480 / rect.width)));
  const y = Math.min(319, Math.max(0, Math.floor((e.clientY - Math.floor(rect.top)) * 320 / rect.height)));
  send({action:"tap",x,y});
});

async function poll() {
  if (!connected) return;
  if (document.hidden && recorder?.state !== "recording") {
    refreshTimer = setTimeout(poll, 200);
    return;
  }
  const start = performance.now();
  try {
    const res = await api("/frame.png");
    const blob = await res.blob();
    const bitmap = await createImageBitmap(blob);
    if (!connected) { bitmap.close(); return; }
    if (bitmap.width !== 480 || bitmap.height !== 320) throw Error("Wrong display size");
    context.drawImage(bitmap, 0, 0);
    bitmap.close();
    frameBlob = blob;
    const phase = res.headers.get("X-Screen-State");
    $("phase").textContent = {idle:"Ready", armed:"Armed", running:"Timing", ready:"Armed",
      inspection:"Inspection", stopped:"Stopped", menu:"Menu"}[phase] || phase;
    if (!ready) {
      ready = true;
      $("connection").textContent = "Live";
      $("save").disabled = false;
      $("record").disabled = !canRecord;
    }
    frames++;
    const now = performance.now();
    if (now - windowStart >= 1000) {
      $("fps").textContent = Math.round(1000*frames/(now-windowStart)) + " fps";
      windowStart = now;
      frames = 0;
    }
    const interval = phase === "running" || recorder?.state === "recording" ? 33 : 100;
    refreshTimer = setTimeout(poll, Math.max(0, interval - (now-start)));
  } catch { stop(); }
}

$("reset").onclick = async () => {
  release();
  await send({action:"reset"});
};
$("end").onclick = () => send({action:"end"});
$("save").disabled = true;
$("save").onclick = () => {
  if (!frameBlob) return;
  const a = document.createElement("a");
  a.download = "pimat-screen.png";
  a.href = URL.createObjectURL(frameBlob);
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
};

const canRecord = Boolean(canvas.captureStream && window.MediaRecorder &&
  MediaRecorder.isTypeSupported("video/webm"));
$("record").disabled = true;
if (!canRecord) $("record-note").textContent = "Use a Chromium browser for WebM recording.";
$("record").onclick = () => {
  if (recorder?.state === "recording") {
    $("record").disabled = true;
    recorder.stop();
    return;
  }
  chunks = [];
  const stream = canvas.captureStream(30);
  recorder = new MediaRecorder(stream, {mimeType:"video/webm", videoBitsPerSecond:1500000});
  recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
  recorder.onstop = () => {
    clearInterval(ticker);
    stream.getTracks().forEach(t => t.stop());
    $("record").disabled = !connected;
    $("record").classList.remove("recording");
    $("record").lastElementChild.textContent = "Record clip";
    if (clipURL) URL.revokeObjectURL(clipURL);
    clipURL = URL.createObjectURL(new Blob(chunks, {type:"video/webm"}));
    $("replay").src = clipURL;
    $("download").href = clipURL;
    $("clip").hidden = false;
    $("record-note").textContent = "Save this clip before closing or recording another.";
  };
  $("clip").hidden = true;
  $("record-note").textContent = "Recording the screen only. No audio.";
  recorder.start(1000);
  started = performance.now();
  $("record").classList.add("recording");
  const label = $("record").lastElementChild;
  label.textContent = "Stop · 0s";
  ticker = setInterval(() => {
    label.textContent = "Stop · " + Math.floor((performance.now()-started)/1000) + "s";
  }, 500);
};
poll();
