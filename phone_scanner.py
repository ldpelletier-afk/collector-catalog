"""Barcode decoding for the phone page.

ISBN barcodes are EAN-13 without exception, which is a small, exactly
specified encoding — so this decodes it directly rather than shipping a
general-purpose scanning library. That keeps the page self-contained (no
CDN, nothing extra for PyInstaller to bundle) and means it works on a
home network with no internet.

The decoder reads pixels, so it serves both ways of getting an image:
a live camera frame where the browser allows the camera, and a photo the
person takes where it doesn't — notably Safari on iOS, which only grants
camera access over HTTPS and so can't use the live path over the home
network's plain HTTP.
"""

SCANNER_JS = r"""
"use strict";
(function (global) {

/* Each digit of EAN-13 is 7 modules, written as four runs of bar and
   space.  The widths are what we measure, so the tables are widths. */
var L = [[3,2,1,1],[2,2,2,1],[2,1,2,2],[1,4,1,1],[1,1,3,2],
         [1,2,3,1],[1,1,1,4],[1,3,1,2],[1,2,1,3],[3,1,1,2]];
var G = [[1,1,2,3],[1,2,2,2],[2,2,1,2],[1,1,4,1],[2,3,1,1],
         [1,3,2,1],[4,1,1,1],[2,1,3,1],[3,1,2,1],[2,1,1,3]];
/* The right-hand digits are the complement of the left, which leaves the
   run widths identical — so they share L. */
var PARITY = ["LLLLLL","LLGLGG","LLGGLG","LLGGGL","LGLLGG",
              "LGGLLG","LGGGLL","LGLGLG","LGLGGL","LGGLGL"];

function checksumOk(d) {
  var s = 0;
  for (var i = 0; i < 12; i++) s += d[i] * (i % 2 ? 3 : 1);
  return (10 - (s % 10)) % 10 === d[12];
}

/* How badly a set of four measured widths matches a table entry. */
function diff(widths, total, pattern) {
  var unit = total / 7, bad = 0;
  for (var i = 0; i < 4; i++) {
    var e = Math.abs(widths[i] / unit - pattern[i]);
    if (e > 0.75) return Infinity;      // no amount of leniency saves this
    bad += e;
  }
  return bad;
}

function bestDigit(widths, tables) {
  var total = widths[0] + widths[1] + widths[2] + widths[3];
  var best = null, bestScore = 1.6;     // anything worse is not a digit
  for (var t = 0; t < tables.length; t++) {
    for (var d = 0; d < 10; d++) {
      var score = diff(widths, total, tables[t].table[d]);
      if (score < bestScore) { bestScore = score; best = {digit: d, set: tables[t].name}; }
    }
  }
  return best;
}

/* A scan line of 0/1 becomes alternating run lengths. */
function runsOf(bits) {
  var runs = [], n = bits.length, i = 0;
  var startsDark = bits[0] === 1;
  while (i < n) {
    var j = i;
    while (j < n && bits[j] === bits[i]) j++;
    runs.push(j - i);
    i = j;
  }
  return {runs: runs, startsDark: startsDark};
}

/* EAN-13 is 59 runs: 3 guard, 24 (six digits), 5 centre, 24, 3 guard. */
function readAt(runs, start) {
  if (start + 59 > runs.length) return null;
  var span = 0, k;
  for (k = start; k < start + 59; k++) span += runs[k];
  var unit = span / 95;
  if (unit <= 0) return null;

  function guard(at, count) {           // count runs, each one module wide
    for (var i = 0; i < count; i++) {
      var w = runs[at + i] / unit;
      if (w < 0.45 || w > 1.75) return false;
    }
    return true;
  }
  if (!guard(start, 3) || !guard(start + 27, 5) || !guard(start + 56, 3))
    return null;

  var digits = [], parity = "", p = start + 3, i;
  for (i = 0; i < 6; i++, p += 4) {
    var got = bestDigit(runs.slice(p, p + 4),
                        [{name: "L", table: L}, {name: "G", table: G}]);
    if (!got) return null;
    digits.push(got.digit); parity += got.set;
  }
  var first = PARITY.indexOf(parity);
  if (first < 0) return null;

  p = start + 32;
  for (i = 0; i < 6; i++, p += 4) {
    var r = bestDigit(runs.slice(p, p + 4), [{name: "R", table: L}]);
    if (!r) return null;
    digits.push(r.digit);
  }
  digits.unshift(first);
  return checksumOk(digits) ? digits.join("") : null;
}

/* Try every plausible starting run, in both directions — a barcode read
   back to front is still a barcode. */
function decodeBits(bits) {
  var r = runsOf(bits), runs = r.runs, i;
  var firstDark = r.startsDark ? 0 : 1;
  for (i = firstDark; i + 59 <= runs.length; i += 2) {
    var got = readAt(runs, i);
    if (got) return got;
  }
  var rev = runs.slice().reverse();
  var revFirstDark = ((runs.length - 1) % 2 === 0) === r.startsDark ? 0 : 1;
  for (i = revFirstDark; i + 59 <= rev.length; i += 2) {
    var got2 = readAt(rev, i);
    if (got2) return got2;
  }
  return null;
}

/* Turn a line of grey values into candidate black/white readings.
   A photo is lit unevenly and may be soft, and where the threshold falls
   decides whether two narrow bars merge into one — so rather than commit
   to a single cut, offer several and let the decoder find one that reads.
   Both polarities are tried too, which costs almost nothing and copes
   with a frame that has come back inverted. */
function bitsVariants(line) {
  var min = 255, max = 0, i, n = line.length;
  for (i = 0; i < n; i++) {
    if (line[i] < min) min = line[i];
    if (line[i] > max) max = line[i];
  }
  if (max - min < 35) return [];        // flat: no barcode here
  var out = [], cuts = [0.5, 0.42, 0.58, 0.35, 0.65];
  for (var c = 0; c < cuts.length; c++) {
    var t = min + (max - min) * cuts[c];
    var dark = new Uint8Array(n), light = new Uint8Array(n);
    for (i = 0; i < n; i++) {
      var d = line[i] < t ? 1 : 0;
      dark[i] = d; light[i] = d ? 0 : 1;
    }
    out.push(dark, light);
  }
  return out;
}

/* Sweep horizontal lines across the middle of the frame, then vertical
   ones, so the phone can be held either way round. */
function decodeImageData(img, opts) {
  opts = opts || {};
  var w = img.width, h = img.height, data = img.data;
  var lines = opts.lines || 24, i, x, y;

  var grey = new Uint8Array(w * h);
  for (i = 0; i < w * h; i++) {
    var o = i * 4;
    grey[i] = (data[o] * 299 + data[o + 1] * 587 + data[o + 2] * 114) / 1000;
  }
  var row = new Uint8Array(w);
  for (i = 0; i < lines; i++) {
    y = Math.floor(h * (0.5 + ((i % 2 ? 1 : -1) * Math.ceil(i / 2)) / (lines + 2)));
    if (y < 0 || y >= h) continue;
    for (x = 0; x < w; x++) row[x] = grey[y * w + x];
    var vs = bitsVariants(row);
    for (var v = 0; v < vs.length; v++) {
      var got = decodeBits(vs[v]);
      if (got) return got;
    }
  }
  var col = new Uint8Array(h);
  for (i = 0; i < lines; i++) {
    x = Math.floor(w * (0.5 + ((i % 2 ? 1 : -1) * Math.ceil(i / 2)) / (lines + 2)));
    if (x < 0 || x >= w) continue;
    for (y = 0; y < h; y++) col[y] = grey[y * w + x];
    var cvs = bitsVariants(col);
    for (var cv = 0; cv < cvs.length; cv++) {
      var cgot = decodeBits(cvs[cv]);
      if (cgot) return cgot;
    }
  }
  return null;
}

global.ISBNScanner = {
  decodeImageData: decodeImageData,
  decodeBits: decodeBits                 // exposed so it can be tested
};
})(window);
"""
