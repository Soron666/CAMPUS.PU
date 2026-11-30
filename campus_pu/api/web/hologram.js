/* The hologram — Megha's face in the interface.
 *
 * This is a port of the HUD of the JARVIS assistant, not an impression
 * of it.  The geometry is the same and the rules are the same:
 *
 *   • the atmosphere is one body of light, not a stack of discs;
 *   • the corner brackets and the broken crosshair set the scale;
 *   • the graduations are sparse on purpose, because restraint is what
 *     made the original look expensive;
 *   • the sweeping arcs are long strokes, and their *speed is the
 *     state* — idle drifts, thinking hurries, speaking runs;
 *   • the ring of spikes is the voice: it grows with the sound;
 *   • the name sits inside the inner ring, sized from the string.
 *
 * It is drawn on a canvas rather than in the DOM, because a thing that
 * moves sixty times a second is not a thing that should be a hundred
 * elements.
 */
(function (global) {
  "use strict";

  /* The colours of the arc reactor: the cyan of the original, the dim
     ring, the near-black it sits on, and the white of the core. */
  var DIM = "0, 100, 140";
  var DARK = "0, 6, 10";
  var WHITE = "220, 240, 255";

  function rgba(rgb, alpha) {
    return "rgba(" + rgb + "," + Math.max(0, Math.min(1, alpha)) + ")";
  }

  function hexToRgb(hex) {
    var value = String(hex || "").replace("#", "");
    if (value.length === 3) {
      value = value[0] + value[0] + value[1] + value[1] + value[2] + value[2];
    }
    if (value.length !== 6) return "0, 212, 255";
    var n = parseInt(value, 16);
    if (isNaN(n)) return "0, 212, 255";
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(", ");
  }

  function Hologram(canvas, options) {
    options = options || {};
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.name = options.name || "Megha";
    this.state = "idle";
    this.amp = 0;
    this.phase = 0;
    this.primary = options.primary || "#00d4ff";
    this.accent = options.accent || "#66e0ff";
    /* The reactor floats on whatever is behind it.  A background is
       only filled in when one is asked for -- the little orb in the top
       bar wants one, the big hologram does not. */
    this.background = options.background || "";
    this.dpr = global.devicePixelRatio || 1;
    this.running = false;
    this.last = 0;
    this._frame = this._frame.bind(this);
  }

  Hologram.prototype.setSkin = function (primary, accent) {
    if (primary) this.primary = primary;
    if (accent) this.accent = accent;
  };

  Hologram.prototype.setState = function (state) {
    this.state = state || "idle";
  };

  /* The sound level, 0 to 1.  This is what makes the ring of spikes
     grow and the atmosphere lift. */
  Hologram.prototype.setAmplitude = function (value) {
    this.amp = Math.max(0, Math.min(1, value || 0));
  };

  Hologram.prototype.start = function () {
    if (this.running) return;
    this.running = true;
    this.last = 0;
    global.requestAnimationFrame(this._frame);
  };

  Hologram.prototype.stop = function () {
    this.running = false;
  };

  Hologram.prototype._frame = function (now) {
    if (!this.running) return;
    if (!this.last) this.last = now;
    var dt = Math.min(0.05, (now - this.last) / 1000);
    this.last = now;
    this.phase += dt;
    this.draw();
    global.requestAnimationFrame(this._frame);
  };

  Hologram.prototype.resize = function () {
    var rect = this.canvas.getBoundingClientRect();
    var size = Math.max(80, Math.min(rect.width || 240, rect.height || 240));
    this.canvas.width = Math.round(size * this.dpr);
    this.canvas.height = Math.round(size * this.dpr);
    this.size = size;
  };

  Hologram.prototype.draw = function () {
    if (!this.size) this.resize();
    var ctx = this.ctx;
    var size = this.size;
    var dpr = this.dpr;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size, size);

    var main = hexToRgb(this.primary);
    var acc = hexToRgb(this.accent);
    var bg = this.background;

    var cx = size / 2;
    var cy = size / 2;
    var r = size * 0.42;
    var amp = this.amp;
    var t = this.phase;
    var live = (this.state === "speaking" || amp > 0.04);

    ctx.lineCap = "round";

    /* 1. The atmosphere.  One body of light, ending at two thirds, so it
          reads as lit rather than tinted. */
    var lift = 1.0 + 0.55 * amp + (this.state === "speaking" ? 0.18 : 0.0);
    [[r * 0.70, 0.30], [r * 0.34, 0.34]].forEach(function (layer) {
      var gr = layer[0];
      var a0 = layer[1];
      var gradient = ctx.createRadialGradient(cx, cy, 0, cx, cy, gr);
      gradient.addColorStop(0.00, rgba(main, Math.min(0.95, a0 * lift)));
      gradient.addColorStop(0.45, rgba(main, Math.min(0.95, a0 * lift * 0.52)));
      gradient.addColorStop(0.78, rgba(main, Math.min(0.95, a0 * lift * 0.18)));
      gradient.addColorStop(1.00, rgba(main, 0));
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.arc(cx, cy, gr, 0, Math.PI * 2);
      ctx.fill();
    });

    /* 2. The frame marks at the corners of the canvas, not of the
          circle.  They are what set the scale. */
    var m = size * 0.035;
    var arm = size * 0.055;
    ctx.strokeStyle = rgba(main, 0.45);
    ctx.lineWidth = 1.4;
    [[1, 1], [-1, 1], [1, -1], [-1, -1]].forEach(function (corner) {
      var sx = corner[0];
      var sy = corner[1];
      var x = cx + sx * (size / 2 - m);
      var y = cy + sy * (size / 2 - m);
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x - sx * arm, y);
      ctx.moveTo(x, y);
      ctx.lineTo(x, y - sy * arm);
      ctx.stroke();
    });

    /* 3. The crosshair, broken around the core so it frames the
          reactor rather than crossing it. */
    var gap = r * 0.62;
    ctx.strokeStyle = rgba(main, 0.16);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, cy); ctx.lineTo(cx - gap, cy);
    ctx.moveTo(cx + gap, cy); ctx.lineTo(size, cy);
    ctx.moveTo(cx, 0); ctx.lineTo(cx, cy - gap);
    ctx.moveTo(cx, cy + gap); ctx.lineTo(cx, size);
    ctx.stroke();

    /* 4. Two thin outer circles.  Sparse on purpose. */
    [[1.00, 0.34], [0.93, 0.16]].forEach(function (ring) {
      ctx.strokeStyle = rgba(main, ring[1]);
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, r * ring[0], 0, Math.PI * 2);
      ctx.stroke();
    });

    /* 5. Long, sparse graduations: 24 majors reaching well in from the
          rim, with shorter minors between them. */
    ctx.strokeStyle = rgba(main, 0.42);
    ctx.lineWidth = 1.3;
    ctx.beginPath();
    for (var i = 0; i < 72; i++) {
      if (i % 3) continue;
      var a = (i * 5.0) * Math.PI / 180;
      var ca = Math.cos(a);
      var sa = Math.sin(a);
      ctx.moveTo(cx + ca * r * 0.885, cy + sa * r * 0.885);
      ctx.lineTo(cx + ca * r * 0.985, cy + sa * r * 0.985);
    }
    ctx.stroke();
    ctx.strokeStyle = rgba(main, 0.18);
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (var j = 0; j < 72; j++) {
      if (j % 3 === 0) continue;
      var b = (j * 5.0) * Math.PI / 180;
      var cb = Math.cos(b);
      var sb = Math.sin(b);
      ctx.moveTo(cx + cb * r * 0.945, cy + sb * r * 0.945);
      ctx.lineTo(cx + cb * r * 0.985, cy + sb * r * 0.985);
    }
    ctx.stroke();

    /* 6. The sweeping arcs.  Long spans, not dashes.  The speed is the
          state: idle drifts, thinking hurries, speaking runs. */
    var rate = 1.0 + (this.state === "thinking" ? 1.9 : 0.0) +
               (this.state === "speaking" ? 1.2 : 0.0);
    var arcs = [
      [0.955, 118, 2, 1, acc, 0.75, 2.0],
      [0.845, 82, 3, -1, main, 0.38, 1.3],
      [0.760, 150, 1, 1, acc, 0.45, 1.6],
      [0.660, 64, 4, -1, main, 0.26, 1.1],
      [0.545, 128, 2, 1, main, 0.30, 1.2]
    ];
    arcs.forEach(function (arc, k) {
      var rad = r * arc[0];
      ctx.strokeStyle = rgba(arc[4], arc[5]);
      ctx.lineWidth = arc[6];
      var base = (t * rate * (9 + k * 6) * arc[3]) % 360;
      ctx.beginPath();
      for (var s = 0; s < arc[2]; s++) {
        var start = ((base + s * (360 / arc[2])) * Math.PI) / 180;
        var end = start + (arc[1] * Math.PI) / 180;
        ctx.arc(cx, cy, rad, start, end);
        ctx.moveTo(cx + rad * Math.cos(end), cy + rad * Math.sin(end));
      }
      ctx.stroke();
    });

    /* 7. The voice, as a ring of graduations that grow with it. */
    var n = 60;
    var ring = r * 0.415;
    ctx.strokeStyle = rgba(live ? acc : main, 0.25 + 0.5 * amp);
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    for (var v = 0; v < n; v++) {
      var va = (v * (360 / n)) * Math.PI / 180;
      var vca = Math.cos(va);
      var vsa = Math.sin(va);
      var wob = 0.5 + 0.5 * Math.sin(t * 2.3 + v * 0.42);
      var idle = 0.018 + 0.012 * Math.sin(t * 1.2 + v * 0.7);
      var h = r * (idle + (live ? amp * 0.20 * wob : 0));
      ctx.moveTo(cx + vca * ring, cy + vsa * ring);
      ctx.lineTo(cx + vca * (ring + h), cy + vsa * (ring + h));
    }
    ctx.stroke();

    /* 8. The inner ring the name sits in. */
    var inner = r * 0.355;
    ctx.strokeStyle = rgba(acc, 0.30 + 0.45 * amp);
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(cx, cy, inner, 0, Math.PI * 2);
    ctx.stroke();

    /* 9. The name, sized from the string rather than from the radius
          alone: "Megha" and "CAMPUS.PU" are very different widths. */
    if (this.name) {
      var space = Math.max(1, r * 0.018);
      var fontSize = Math.max(8, Math.min(
        r * 0.105,
        (inner * 1.75) / Math.max(1, this.name.length) * 1.6 - space
      ));
      ctx.fillStyle = rgba(WHITE, 0.6 + 0.4 * Math.min(1, amp * 2));
      ctx.font = "bold " + fontSize.toFixed(1) + "px 'Courier New', monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(this.name, cx, cy);
    }

    /* The background the whole thing sits on, so the atmosphere has
          something to be light *against*.  Only when one was asked for:
          the big hologram floats on the page, and the little orb wants
          its own disc. */
    if (this.background) {
      ctx.globalCompositeOperation = "destination-over";
      ctx.fillStyle = this.background;
      ctx.fillRect(0, 0, size, size);
      ctx.globalCompositeOperation = "source-over";
    }
  };

  global.CampusHologram = Hologram;
})(window);
