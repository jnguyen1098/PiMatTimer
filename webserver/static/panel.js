"use strict";

// Read exact framebuffer snapshots. The browser never redraws a timer or interpolates digits.
const byId = id => document.getElementById(id);
const record = JSON.parse(byId("record").textContent);
const controls = byId("time"), speed = byId("speed"), clock = byId("clock");
const frameSize = 480 * 320 * 2;
let current = 0, begin = 0, finish = 0, until = 0, last = 0, animation = 0, playing = false;

async function load(trial, index) {
  const packed = Uint8Array.from(atob(trial.bytes), c => c.charCodeAt(0));
  const stream = new Blob([packed]).stream().pipeThrough(new DecompressionStream("deflate"));
  const data = new Uint8Array(await new Response(stream).arrayBuffer());
  if (data.byteLength !== frameSize * trial.frames.length) throw Error("Recording length mismatch");
  // Each scan is XORed with the prior reading to keep the upload small.
  for (let p = frameSize; p < data.length; p++) data[p] ^= data[p - frameSize];

  const canvas = document.querySelectorAll("canvas")[index];
  const ctx = canvas.getContext("2d", {alpha: false});
  const image = ctx.createImageData(480, 320);
  let active = -1;
  trial.render = ms => {
    let i = trial.frames.length - 1;
    while (i > 0 && trial.frames[i] > ms) i--;
    if (active === i) return;
    active = i;
    // Expand little-endian RGB565 by repeating the high bits.
    for (let a = i * frameSize, b = 0; a < (i + 1) * frameSize; a += 2) {
      const pixel = data[a] + 256 * data[a + 1];
      const r = pixel >> 11, g = (pixel >> 5) & 63, blue = pixel & 31;
      image.data[b++] = (r << 3) | (r >> 2);
      image.data[b++] = (g << 2) | (g >> 4);
      image.data[b++] = (blue << 3) | (blue >> 2);
      image.data[b++] = 255;
    }
    ctx.putImageData(image, 0, 0);
    byId("cnt" + index).textContent = "Flush " + (i + 1) + " / " + trial.frames.length;
  };
  const metrics = [
    ["Updates/s", trial.fps.toFixed(1)],
    ["First red", Math.round(trial.first) + " ms"],
    ["All rows", Math.round(trial.all) + " ms"]
  ];
  for (const [key, value] of metrics) {
    const node = document.createElement("div");
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = key;
    dd.textContent = value;
    node.append(dt, dd);
    byId("stats" + index).append(node);
  }
}

function show(ms) {
  current = Math.max(begin, Math.min(finish, ms));
  controls.value = Math.round(current);
  record.trials.forEach(t => t.render(current));
  clock.textContent = (current < 0 ? "−" : "+") + Math.round(Math.abs(current)) +
    (current < 0 ? " ms before stop" : " ms after stop");
  clock.classList.toggle("hit", current >= 0);
}

function pause() {
  cancelAnimationFrame(animation);
  playing = false;
  byId("play").textContent = "Play";
}

function step(time) {
  const advance = Math.max(0, time - last) * Number(speed.value);
  last = time;
  show(Math.min(until, current + advance));
  if (current >= until) pause();
  else animation = requestAnimationFrame(step);
}

function start(ms, end) {
  pause();
  until = end;
  show(ms);
  last = performance.now();
  playing = true;
  byId("play").textContent = "Pause";
  animation = requestAnimationFrame(step);
}

async function main() {
  await Promise.all(record.trials.map(load));
  begin = Math.ceil(Math.max(...record.trials.map(t => t.frames[0])));
  finish = Math.ceil(Math.max(...record.trials.map(t => t.frames.at(-1)))) + 600;
  controls.min = begin;
  controls.max = finish;
  byId("start").textContent = (begin / 1000).toFixed(2) + " s";
  byId("finish").textContent = "+" + (finish / 1000).toFixed(2) + " s";
  // The thumb moves between the two 8 px insets. Follow layout even before a resize event.
  const stopFraction = -begin / (finish - begin);
  byId("edge").style.left = `calc(8px + (100% - 16px) * ${stopFraction})`;
  const [left, right] = record.trials;
  const delta = Math.round(left.first - right.first);
  const faster = delta > 0 ? "changed rows" : "a full redraw";
  const comparison = delta
    ? "The digits turned red " + Math.abs(delta) + " ms earlier with " + faster + " in these two runs."
    : "The two runs tied to the nearest millisecond.";
  byId("note").textContent = comparison +
    " These frames came from display memory. They cannot show how fast the glass reacted.";
  byId("raw").textContent = record.details;
  controls.oninput = () => { pause(); show(Number(controls.value)); };
  byId("slow").onclick = () => {
    speed.value = "0.125";
    start(Math.max(begin, -360), Math.min(finish, Math.max(left.all, right.all) + 110));
  };
  byId("full").onclick = () => { speed.value = "1"; start(begin, finish); };
  byId("play").onclick = () => {
    if (playing) pause();
    else start(current >= finish ? begin : current, finish);
  };
  document.querySelectorAll("button,input").forEach(el => { el.disabled = false; });
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
  show(Math.min(...record.trials.map(t => t.frames.find(ms => ms >= t.first) ?? t.first)));
  document.body.dataset.ready = "1";
}

main().catch(error => {
  byId("note").textContent = "Could not decode the recording. Open this file in a recent browser. " + error.message;
});
