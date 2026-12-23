"use strict";
const offline = OFFLINE_MODE;
const poly = POLY_MATRIX,
  files = DATA_BYTES;
const $ = (id) => document.getElementById(id),
  maps = [...document.querySelectorAll("canvas")],
  outputs = [...document.querySelectorAll("output")];
const ranges = [6, 14, 35, 10, 100, 60, 3, 0.5];
const palettes = {
  alpine: "eff5ee b4e1cd 56bdb8 1e809d 33487d 54275e 260c34",
  viridis:
    "440154 470d60 48186a 482374 472e7c 453882 424186 3e4a89 3a548c 365d8d 32658e 2e6d8e 2b758e 287d8e 25848e 228c8d 1f948c 1e9c89 20a386 25ab82 2eb37c 3aba76 48c16e 58c765 6ccd5a 7fd34e 93d741 a8db34 c0df25 d5e21a eae51a fde725",
  cividis:
    "00224e 00285b 002e6a 053371 1c396f 293f6e 33446d 3c4a6c 45506c 4d556c 555b6d 5c616e 646770 6b6d72 727274 787877 807f78 888578 908b78 979177 a09875 a89e73 b0a571 b9ab6d c2b369 cbb965 d3c05f dcc859 e6d051 efd748 f8df3c fee838",
  inferno:
    "000004 040312 0b0724 150b37 230c4c 310a5c 3e0966 4c0c6b 5a116e 67166e 741a6e 801f6c 8f2469 9b2964 a82e5f b43359 c13a50 cc4248 d74b3f e05536 e9612b ef6e21 f57b17 f8890c fb9906 fca80d fbb81d f9c72f f5d949 f2e865 f3f586 fcffa4",
  turbo:
    "30123b 392a73 4040a2 4456c7 476ee6 4682f8 4196ff 35abf8 25c0e7 1ad2d2 18e0bd 22ebaa 3cf58e 59fb73 79fe59 96fe44 affa37 c3f134 d7e535 e7d739 f5c53a fcb336 fe9e2f fc8725 f66c19 ed5510 e2430a d43305 c12302 ac1701 950d01 7a0403",
  bands:
    "edf7fa b4e4eb 65ccce 2698ab 315790 51427b d25258 f58634 f7c447 fff58a",
};
let cx,
  cy,
  width,
  k = 0,
  field,
  drag,
  serial = 0,
  frames = [],
  px,
  py;
const presets = [
  [2659000, 1187000, 378000],
  [2632814, 1104892, 9500],
  [2759600, 1194200, 58000],
  [2534000, 1214000, 58000],
  [2686000, 1156000, 59000],
  [2522000, 1143000, 85000],
];
function preset(j) {
  [cx, cy, width] = presets[j];
  px = cx;
  py = cy;
  draw();
}
function evaluate(c, x, y) {
  return (
    c[0] +
    x * (c[1] + x * (c[3] + x * c[6] + y * c[7]) + y * c[4]) +
    y * (c[2] + y * (c[5] + x * c[8] + y * c[9]))
  );
}
function lookup(i, X, Y) {
  let x = (X - 2659000) / 200000,
    y = (Y - 1191500) / 200000,
    r = i
      ? Math.floor((Y - 1059000) / 250)
      : Math.round(evaluate(poly[0], x, y)),
    c = i
      ? Math.floor((X - 2474000) / 250)
      : Math.round(evaluate(poly[1], x, y)),
    w = i ? 1480 : 2061;
  if (c < 0 || c >= w || r < 0 || r >= (i ? 1060 : 1431)) return 0;
  return field[i][r * w + c];
}
const stats = [...document.querySelectorAll(".stats")];
const hSize = 1431 * 2061,
  mSize = 1060 * 1480;
let centres,
  summary,
  pooled,
  scheduled = 0;
const units = () => (k < 4 ? "m/s" : "%");

async function unpack(idx) {
  let body;
  if (offline) {
    const binary = atob(files[idx]),
      bytes = new Uint8Array(binary.length);
    for (let j = 0; j < binary.length; j++) bytes[j] = binary.charCodeAt(j);
    body = new Blob([bytes]).stream();
  } else {
    const result = await fetch(files[idx]);
    if (!result.ok) throw new Error("Grid unavailable");
    body = result.body;
  }
  return new Response(
    body.pipeThrough(new DecompressionStream("gzip")),
  ).arrayBuffer();
}
async function geometry() {
  if (centres) return centres;
  const v = new Int32Array(await unpack(8));
  if (v.length !== hSize * 2) throw new Error("Grid geometry");
  for (const offset of [0, hSize]) {
    let d = 0,
      p = 0;
    for (let j = offset; j < offset + hSize; j++) {
      d += v[j];
      p += d;
      v[j] = p;
    }
  }
  return (centres = v);
}
async function load() {
  const n = ++serial,
    idx = $("metric").selectedIndex;
  $("progress").textContent = "Loading grids…";
  $("retry").hidden = true;
  document.querySelector(".maps").style.opacity = 0.45;
  try {
    const [buffer] = await Promise.all([unpack(idx), geometry()]);
    if (n !== serial) return;
    const all = new Uint16Array(buffer);
    if (all.length !== hSize + 2 * mSize) throw new Error("Grid length");
    field = [
      all.subarray(0, hSize),
      all.subarray(hSize, hSize + mSize),
      all.subarray(hSize + mSize),
    ];
    k = idx;
    $("progress").textContent = "";
    summary = null;
    draw();
  } catch (err) {
    if (n !== serial) return;
    $("progress").textContent = "Unable to load grids. Try again.";
    $("retry").hidden = false;
    if (field) $("metric").selectedIndex = k;
  } finally {
    if (n === serial) document.querySelector(".maps").style.opacity = 1;
  }
}
$("retry").onclick = load;

// One entry per valid cell centre, even when its screen footprint is subpixel.
// Bin 0 is the Swiss mask. Bin 1 represents a genuine zero.
function distribution(hist) {
  let count = 0,
    sum = 0,
    min = Infinity,
    max = -Infinity;
  for (let i = 1; i < hist.length; i++)
    if (hist[i]) {
      sum += hist[i] * (i - 1);
      count += hist[i];
      min = Math.min(min, i - 1);
      max = i - 1;
    }
  if (!count) return null;
  function quantile(p) {
    const rank = p * (count - 1),
      lo = Math.floor(rank),
      hi = Math.ceil(rank);
    let seen = 0,
      lower;
    for (let i = min + 1; i <= max + 1; i++) {
      seen += hist[i];
      if (seen > lo && lower === undefined) lower = i - 1;
      if (seen > hi) return lower + (rank - lo) * (i - 1 - lower);
    }
  }
  return {
    count,
    min,
    max,
    mean: sum / count,
    median: quantile(0.5),
    p95: quantile(0.95),
    p2: quantile(0.02),
    p98: quantile(0.98),
    p90: quantile(0.9),
  };
}
function measure() {
  const left = cx - width / 2,
    right = cx + width / 2,
    top = cy + width / 2 / 1.39,
    bottom = cy - width / 2 / 1.39;
  const bins = field.map(() => new Uint32Array(10002));
  const h = field[0],
    b = bins[0];
  for (let j = 0; j < hSize; j++) {
    if (!h[j]) continue;
    const e = centres[j] / 16,
      n = centres[j + hSize] / 16;
    if (e >= left && e < right && n >= bottom && n < top) b[h[j]]++;
  }
  const x0 = Math.max(0, Math.ceil((left - 2474125) / 250)),
    x1 = Math.min(1480, Math.ceil((right - 2474125) / 250));
  const y0 = Math.max(0, Math.ceil((bottom - 1059125) / 250)),
    y1 = Math.min(1060, Math.ceil((top - 1059125) / 250));
  for (let y = y0; y < y1; y++)
    for (let x = x0; x < x1; x++) {
      const j = 1480 * y + x;
      bins[1][field[1][j]]++;
      bins[2][field[2][j]]++;
    }
  summary = bins.map(distribution);
  const joint = bins[0];
  for (let j = 1; j < joint.length; j++) joint[j] += bins[1][j] + bins[2][j];
  pooled = distribution(joint);
  summary.forEach((s, i) => {
    const fields = {
      min: "Min",
      mean: "Mean",
      median: "Median",
      p95: "P95",
      max: "Max",
    };
    const count = s
      ? s.count.toLocaleString("en-US") + " cells"
      : "No cells in view";
    stats[i].innerHTML =
      '<div class="summary"><span>In view · ' +
      units() +
      "</span><span>" +
      count +
      "</span></div><dl>" +
      Object.entries(fields)
        .map(
          ([key, label]) =>
            "<div><dt>" +
            label +
            "</dt><dd>" +
            (s ? (s[key] / 100).toFixed(2) : "—") +
            "</dd></div>",
        )
        .join("") +
      "</dl>";
  });
}
function colourScale() {
  const mode = $("stretch").value,
    name = $("palette").value;
  let lo = 0,
    hi = 100 * ranges[k];
  if (k === 2 && width < 50000) hi = 10000;
  if (pooled && mode !== "standard") {
    const { min, max, p2, p98, p90 } = pooled;
    [lo, hi] =
      mode === "detail"
        ? [p2, p98]
        : mode === "upper"
          ? [p90, max]
          : [min, max];
    if (hi - lo < 1) [lo, hi] = [min, max];
    if (hi === lo) {
      lo = Math.max(0, lo - 1);
      hi = Math.min(10000, hi + 1);
    }
  }
  const stops = palettes[name].split(" "),
    bands = name === "bands";
  const rgb = stops.map((s) => s.match(/../g).map((x) => parseInt(x, 16)));
  const lut = new Uint8ClampedArray(10002 * 3);
  for (let j = 1; j < 10002; j++) {
    const t = Math.max(0, Math.min(1, (j - 1 - lo) / (hi - lo)));
    const index = t * (rgb.length - 1),
      i = Math.min(Math.floor(index), rgb.length - 2),
      f = index - i;
    for (let l = 0; l < 3; l++)
      lut[3 * j + l] = bands
        ? rgb[Math.min(9, Math.floor(t * 10))][l]
        : rgb[i][l] * (1 - f) + rgb[i + 1][l] * f;
  }
  $("gradient").style.background =
    "linear-gradient(90deg," +
    stops
      .map(
        (s, j) =>
          "#" + s + (bands ? " " + j * 10 + "% " + (j + 1) * 10 + "%" : ""),
      )
      .join(",") +
    ")";
  const ticks = bands ? 5 : 4;
  $("ticks").innerHTML = Array.from({ length: ticks + 1 }, (_, j) => {
    const v = (lo + (j * (hi - lo)) / ticks) / 100;
    const sign =
      !j && pooled && pooled.min < lo
        ? "≤"
        : j === ticks && pooled && pooled.max > hi
          ? "≥"
          : "";
    return (
      "<span>" +
      sign +
      Number(v.toFixed(hi - lo < 5 ? 3 : 2)) +
      (j === ticks ? " " + units() : "") +
      "</span>"
    );
  }).join("");
  return lut;
}
function draw(remeasure = true) {
  if (!field) return;
  if (maps.some((m) => m.clientWidth < 1)) return;
  if (remeasure || !summary) measure();
  const lut = colourScale();
  maps.forEach((m, i) => {
    const w = (m.width = Math.min(1400, Math.round(m.clientWidth * 2))),
      h = (m.height = Math.round(w / 1.39));
    const ctx = m.getContext("2d"),
      im = ctx.createImageData(w, h),
      a = im.data;
    for (let v = 0; v < h; v++) {
      const Y = cy + ((h / 2 - v - 0.5) * width) / h / 1.39;
      for (let u = 0; u < w; u++) {
        const z = lookup(i, cx + ((u + 0.5 - w / 2) * width) / w, Y);
        if (!z) continue;
        const p = (v * w + u) * 4;
        a[p] = lut[3 * z];
        a[p + 1] = lut[3 * z + 1];
        a[p + 2] = lut[3 * z + 2];
        a[p + 3] = 255;
      }
    }
    frames[i] = im;
  });
  mark(px, py);
}
function redraw() {
  if (!scheduled)
    scheduled = requestAnimationFrame(() => {
      scheduled = 0;
      draw();
    });
}
$("palette").onchange = $("stretch").onchange = () => draw(false);
function mark(X, Y) {
  if (!field || !frames.length) return;
  px = X;
  py = Y;
  maps.forEach((m, i) => {
    let ctx = m.getContext("2d"),
      w = m.width,
      h = m.height,
      u = ((X - cx) * w) / width + w / 2,
      v = ((cy - Y) * h * 1.39) / width + h / 2;
    ctx.putImageData(frames[i], 0, 0);
    {
      ctx.beginPath();
      ctx.arc(u, v, 10, 0, Math.PI * 2);
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 5;
      ctx.stroke();
      ctx.strokeStyle = "#132739";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    let a = lookup(i, X, Y);
    outputs[i].value = a
      ? ((a - 1) / 100).toFixed(2) + (k < 4 ? " m/s" : "%")
      : "—";
  });
  $("status").textContent =
    "E " +
    Math.round(X) +
    " · N " +
    Math.round(Y) +
    "   /   " +
    (width / 1000).toFixed(1) +
    " km across";
}
function zoom(f, X = cx, Y = cy) {
  let w = Math.max(3000, Math.min(430000, width * f));
  cx = X + ((cx - X) * w) / width;
  cy = Y + ((cy - Y) * w) / width;
  width = w;
  px = X;
  py = Y;
  redraw();
}
maps.forEach((m) => {
  function pos(e) {
    let r = m.getBoundingClientRect();
    return [
      cx + ((e.clientX - r.left - r.width / 2) * width) / r.width,
      cy - ((e.clientY - r.top - r.height / 2) * width) / r.width,
    ];
  }
  m.onpointermove = (e) => {
    if (drag) {
      cx = drag[0] - ((e.clientX - drag[2]) * width) / m.clientWidth;
      cy = drag[1] + ((e.clientY - drag[3]) * width) / m.clientWidth;
      redraw();
    } else mark(...pos(e));
  };
  m.onpointerdown = (e) => {
    m.setPointerCapture(e.pointerId);
    drag = [cx, cy, e.clientX, e.clientY];
    mark(...pos(e));
  };
  m.onpointerup = m.onpointercancel = () => (drag = null);
  m.onwheel = (e) => {
    e.preventDefault();
    zoom(e.deltaY < 0 ? 0.76 : 1.32, ...pos(e));
  };
});
$("plus").onclick = () => zoom(0.55);
$("minus").onclick = () => zoom(1.8);
$("reset").onclick = () => {
  $("place").selectedIndex = 0;
  preset(0);
};
$("metric").onchange = load;
$("place").onchange = () => preset($("place").selectedIndex);
new ResizeObserver(redraw).observe(maps[0]);
preset(0);
load();
