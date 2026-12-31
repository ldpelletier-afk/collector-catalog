"""The page served to the phone.

Kept as one self-contained string: no CDN, no build step, and nothing extra
for PyInstaller to bundle into the .app.  Plain HTML/CSS/JS so it loads
instantly over the home network and works whether or not the Wi-Fi has
internet.
"""

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Catalog">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="color-scheme" content="light dark">
<title>Collector Catalog</title>
<style>
:root{
  --bg:#ffffff; --fg:#0f172a; --sub:#475569; --line:#cdd5dd; --card:#f5f7fa;
  --primary:#1d4ed8; --on-primary:#ffffff; --ok:#166534; --warn:#92400e;
  --bad:#b91c1c; --bar:#eef2f6;
}
@media (prefers-color-scheme:dark){
  :root{
    --bg:#0f141b; --fg:#e5e9f0; --sub:#9aa7b8; --line:#2a3440; --card:#161d26;
    --primary:#3b82f6; --on-primary:#ffffff; --ok:#4ade80; --warn:#fbbf24;
    --bad:#f87171; --bar:#151c24;
  }
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%}
body{
  background:var(--bg); color:var(--fg); font:16px/1.4 -apple-system,
  BlinkMacSystemFont,"SF Pro Text",system-ui,sans-serif;
  display:flex; flex-direction:column;
  padding-top:env(safe-area-inset-top);
}
header{
  padding:10px 16px; background:var(--bar); border-bottom:1px solid var(--line);
  display:flex; align-items:center; gap:10px; position:sticky; top:0; z-index:5;
}
header h1{font-size:17px;margin:0;font-weight:600;flex:1}
#count{font-size:13px;color:var(--sub)}
main{flex:1;overflow-y:auto;-webkit-overflow-scrolling:touch}
.view{display:none;padding:12px 16px 24px}
.view.on{display:block}
input,select,textarea,button{font:inherit;font-size:16px;color:var(--fg)}
input,select,textarea{
  width:100%; padding:12px; background:var(--bg); border:1px solid var(--line);
  border-radius:10px; -webkit-appearance:none; appearance:none;
}
input:focus,select:focus,textarea:focus{outline:2px solid var(--primary);outline-offset:-1px}
label{display:block;font-size:13px;color:var(--sub);margin:14px 0 4px;font-weight:600}
button{
  border:0; border-radius:12px; padding:14px 16px; background:var(--primary);
  color:var(--on-primary); font-weight:600; width:100%; cursor:pointer;
}
button.ghost{background:var(--card);color:var(--fg);border:1px solid var(--line)}
button:active{opacity:.75}
.row{display:flex;gap:10px}
.row>*{flex:1}
ul.items{list-style:none;margin:0;padding:0}
ul.items li{
  padding:13px 4px; border-bottom:1px solid var(--line); cursor:pointer;
}
ul.items .t{font-weight:600}
ul.items .m{font-size:13px;color:var(--sub);margin-top:2px}
.log{list-style:none;margin:14px 0 0;padding:0}
.log li{
  padding:10px 12px; border-radius:10px; background:var(--card);
  margin-bottom:8px; font-size:14px; border-left:4px solid var(--line);
}
.log .added{border-left-color:var(--ok)}
.log .duplicate{border-left-color:var(--warn)}
.log .notfound,.log .invalid,.log .unreadable{border-left-color:var(--bad)}
.log b{display:block}
.log small{color:var(--sub);display:block}
.log button{width:auto;padding:8px 12px;margin-top:8px;font-size:14px}
nav{
  display:flex; border-top:1px solid var(--line); background:var(--bar);
  padding-bottom:env(safe-area-inset-bottom);
}
nav button{
  background:none; color:var(--sub); border-radius:0; padding:12px 4px;
  font-size:13px; font-weight:600;
}
nav button.on{color:var(--primary);box-shadow:inset 0 2px 0 var(--primary)}
.hint{font-size:13px;color:var(--sub);margin:10px 0}
.err{color:var(--bad);font-size:14px;margin-top:10px;min-height:1.2em}
.center{max-width:320px;margin:12vh auto 0;text-align:center}
#cam{
  position:fixed; inset:0; z-index:50; background:#000;
  display:flex; flex-direction:column;
}
/* An id rule beats the browser's own [hidden] rule, so without this the
   overlay stays laid out over the whole page and silently swallows every
   tap meant for the form underneath. */
#cam[hidden]{display:none}
#cam-video{flex:1; width:100%; object-fit:cover; background:#000}
#cam-bar{
  background:var(--bar); padding:14px 16px;
  padding-bottom:calc(14px + env(safe-area-inset-bottom));
}
#cam-msg{margin:0 0 10px; font-size:14px; color:var(--fg)}
.scanning{opacity:.6; pointer-events:none}
.actions{
  position:sticky; bottom:0; background:var(--bg); padding:12px 0 4px;
  border-top:1px solid var(--line); margin-top:18px;
}
.big{font-size:28px;letter-spacing:.12em;text-align:center;font-variant-numeric:tabular-nums}
.pill{display:inline-block;font-size:12px;color:var(--sub);border:1px solid var(--line);
  border-radius:999px;padding:2px 9px;margin-left:6px}
</style>
</head>
<body>

<header>
  <h1 id="title">Collector Catalog</h1>
  <span id="count"></span>
</header>

<main>
  <!-- Pairing -->
  <section id="v-pin" class="view on">
    <div class="center">
      <h2>Pair this phone</h2>
      <p class="hint">Enter the 6-digit PIN shown in Collector Catalog on your
        Mac. You only do this once on this phone.</p>
      <input id="pin" class="big" inputmode="numeric" autocomplete="one-time-code"
             maxlength="6" placeholder="000000" enterkeyhint="go">
      <div class="err" id="pin-err"></div>
      <button id="pair">Pair</button>
    </div>
  </section>

  <!-- Browse -->
  <section id="v-browse" class="view">
    <input id="q" type="search" placeholder="Search your collection"
           autocomplete="off" enterkeyhint="search">
    <p class="hint" id="browse-hint">Loading…</p>
    <ul class="items" id="list"></ul>
  </section>

  <!-- Add -->
  <section id="v-add" class="view">
    <label for="isbn">ISBN</label>
    <input id="isbn" class="big" inputmode="numeric" autocomplete="off"
           placeholder="978…" enterkeyhint="go">
    <p class="hint">Scan the barcode on the back of the book, or type the
      number above and press Go. Either way the box clears itself, so you
      can go straight on to the next book.</p>
    <div class="row">
      <button id="scan">Scan barcode</button>
      <button id="add-isbn" class="ghost">Add typed ISBN</button>
    </div>
    <label for="doi">DOI</label>
    <div class="row">
      <input id="doi" inputmode="url" autocomplete="off" autocapitalize="off"
             autocorrect="off" spellcheck="false" style="flex:2"
             placeholder="10.1017/…" enterkeyhint="go">
      <button id="add-doi" class="ghost">Add</button>
    </div>
    <div class="row" style="margin-top:18px">
      <button id="go-manual" class="ghost">Add by hand</button>
    </div>
    <input id="shot" type="file" accept="image/*" capture="environment" hidden>
    <ul class="log" id="log"></ul>
  </section>

  <!-- Item / manual entry -->
  <section id="v-item" class="view">
    <div id="form"></div>
    <div class="err" id="item-err"></div>
    <div class="row actions">
      <button id="save">Save</button>
      <button id="back" class="ghost">Back</button>
    </div>
  </section>
</main>

<div id="cam" hidden>
  <video id="cam-video" playsinline muted></video>
  <div id="cam-bar">
    <p id="cam-msg">Point the camera at the barcode on the back of the book.</p>
    <button id="cam-close" class="ghost">Cancel</button>
  </div>
</div>

<nav id="tabs" hidden>
  <button data-go="browse" class="on">Browse</button>
  <button data-go="add">Add</button>
</nav>

<script src="/scanner.js"></script>
<script>
"use strict";
var PIN = localStorage.getItem("pin") || "";
var META = null, EDITING = null, LAST_VIEW = "browse";

function $(id){ return document.getElementById(id); }
function show(name){
  ["pin","browse","add","item"].forEach(function(v){
    $("v-"+v).classList.toggle("on", v===name);
  });
  if(name==="browse"||name==="add") LAST_VIEW = name;
  var tabs = $("tabs");
  tabs.hidden = (name==="pin");
  [].forEach.call(tabs.children, function(b){
    b.classList.toggle("on", b.dataset.go===name);
  });
  if(name==="add") setTimeout(function(){ $("isbn").focus(); }, 60);
}
function api(path, opts){
  opts = opts || {};
  opts.headers = Object.assign({"X-Catalog-Pin": PIN,
    "Content-Type":"application/json"}, opts.headers||{});
  return fetch(path, opts).then(function(r){
    return r.json().catch(function(){ return {}; }).then(function(body){
      if(!r.ok) throw new Error(body.error || ("HTTP "+r.status));
      return body;
    });
  });
}
function esc(s){
  return String(s==null?"":s).replace(/[&<>"]/g, function(c){
    return {"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[c];
  });
}

/* ── pairing ─────────────────────────────────────────────────────────── */
function tryPair(pin){
  PIN = pin;
  return api("/api/meta").then(function(meta){
    localStorage.setItem("pin", pin);
    META = meta;
    $("count").textContent = meta.total + " items";
    show("browse");
    loadList("");
  });
}
$("pair").onclick = function(){
  var v = $("pin").value.trim();
  $("pin-err").textContent = "";
  tryPair(v).catch(function(e){
    PIN = "";
    $("pin-err").textContent = (e.message==="Wrong PIN")
      ? "That PIN didn't match. Check the Mac." : e.message;
  });
};
$("pin").addEventListener("keydown", function(e){
  if(e.key==="Enter") $("pair").click();
});

/* ── browse ──────────────────────────────────────────────────────────── */
var searchTimer = null;
$("q").addEventListener("input", function(){
  clearTimeout(searchTimer);
  var v = this.value;
  searchTimer = setTimeout(function(){ loadList(v); }, 220);
});
function loadList(q){
  $("browse-hint").textContent = "Loading…";
  api("/api/items?limit=300&q=" + encodeURIComponent(q||""))
    .then(function(d){
      $("browse-hint").textContent = d.total
        ? (d.shown < d.total ? ("Showing " + d.shown + " of " + d.total)
                             : (d.total + (d.total===1?" item":" items")))
        : "Nothing found.";
      $("list").innerHTML = d.items.map(function(it){
        var meta = [it.creator, it.year].filter(Boolean).join(" · ");
        return "<li data-id=" + it.id + "><div class=t>" + esc(it.title) +
          "</div><div class=m>" + esc(meta) +
          "<span class=pill>" + esc(it.type_name) + "</span></div></li>";
      }).join("");
    })
    .catch(function(e){ $("browse-hint").textContent = e.message; });
}
$("list").addEventListener("click", function(e){
  var li = e.target.closest("li[data-id]");
  if(li) openItem(li.dataset.id);
});

/* ── add by ISBN or DOI: the desktop's rapid loop, on the phone ──────── */
function logLine(res){
  var li = document.createElement("li");
  li.className = res.status;
  var kind = res.doi ? "doi" : "isbn", ident = res[kind] || "";
  var head, note;
  if(res.status==="added"){
    head = res.title || "(no title)";
    note = [res.creator, ident].filter(Boolean).join(" · ");
  } else if(res.status==="duplicate"){
    head = res.title || ident;
    note = "Already in your catalog · " + ident;
  } else if(res.status==="invalid"){
    head = ident || "—";
    note = res.message || "Not an ISBN";
  } else if(res.status==="unreadable"){
    head = "Couldn't read that barcode";
    note = res.message || "Try again, or type the number in.";
  } else {
    head = ident || "—";
    note = res.message || "Not found online";
  }
  li.innerHTML = "<b>" + esc(head) + "</b><small>" + esc(note) + "</small>";
  if(res.status==="notfound" && ident){
    var b = document.createElement("button");
    b.className = "ghost";
    b.textContent = "Add with just the " + kind.toUpperCase();
    b.onclick = function(){ b.disabled = true; submitBook(kind, ident, true, li); };
    li.appendChild(b);
  }
  $("log").prepend(li);
}
function submitBook(kind, ident, stub, replace){
  var body = {stub_if_missing: !!stub, skip_duplicates: true};
  body[kind] = ident;
  return api("/api/" + kind, {method:"POST", body: JSON.stringify(body)})
    .then(function(res){
      if(replace) replace.remove();
      logLine(res);
      if(res.status==="added"){
        META.total = (META.total||0) + 1;
        $("count").textContent = META.total + " items";
      }
    })
    .catch(function(e){
      var res = {status:"notfound", message:e.message};
      res[kind] = ident; logLine(res);
    });
}
function submitIsbn(isbn){ return submitBook("isbn", isbn, false, null); }
function addTyped(kind){
  var v = $(kind).value.trim();
  if(!v) return;
  $(kind).value = "";            // clear first, so the next one can go in
  $(kind).focus();
  submitBook(kind, v, false, null);
}
function addCurrentIsbn(){ addTyped("isbn"); }
$("add-doi").onclick = function(){ addTyped("doi"); };
$("doi").addEventListener("keydown", function(e){
  if(e.key==="Enter"){ e.preventDefault(); addTyped("doi"); }
});
$("add-isbn").onclick = addCurrentIsbn;

/* ── scanning ────────────────────────────────────────────────────────── */
function decodeCanvas(cv){
  var ctx = cv.getContext("2d", {willReadFrequently:true});
  try{
    return window.ISBNScanner.decodeImageData(
      ctx.getImageData(0, 0, cv.width, cv.height));
  }catch(e){ return null; }
}
function foundIsbn(isbn){
  if(navigator.vibrate) navigator.vibrate(40);
  submitIsbn(isbn);
}
/* Live camera where the browser allows it.  Safari only gives a page the
   camera over HTTPS, and this one is served over plain http on the home
   network, so on an iPhone we fall back to taking a photo — which is an
   ordinary file input and needs no such permission. */
function liveAvailable(){
  return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia &&
            window.isSecureContext);
}
var camStream = null, camTimer = null;
function closeCam(){
  if(camTimer){ clearInterval(camTimer); camTimer = null; }
  if(camStream){ camStream.getTracks().forEach(function(t){ t.stop(); });
                 camStream = null; }
  $("cam").hidden = true;
}
$("cam-close").onclick = closeCam;
function startLive(){
  var v = $("cam-video");
  $("cam").hidden = false;
  $("cam-msg").textContent = "Point the camera at the barcode.";
  navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"}})
    .then(function(stream){
      camStream = stream; v.srcObject = stream; v.play();
      var cv = document.createElement("canvas");
      camTimer = setInterval(function(){
        if(!v.videoWidth) return;
        var scale = Math.min(1, 900 / v.videoWidth);
        cv.width = Math.round(v.videoWidth * scale);
        cv.height = Math.round(v.videoHeight * scale);
        cv.getContext("2d").drawImage(v, 0, 0, cv.width, cv.height);
        var isbn = decodeCanvas(cv);
        if(isbn){ closeCam(); foundIsbn(isbn); }
      }, 180);
    })
    .catch(function(){
      closeCam();
      takePhoto();                      // permission refused: photo instead
    });
}
function takePhoto(){ $("shot").value = ""; $("shot").click(); }
$("shot").addEventListener("change", function(){
  var f = this.files && this.files[0];
  if(!f) return;
  var btn = $("scan");
  btn.classList.add("scanning"); btn.textContent = "Reading…";
  var img = new Image();
  img.onload = function(){
    // Big photos cost time and buy nothing; a barcode survives downscaling.
    var scale = Math.min(1, 1400 / img.width);
    var cv = document.createElement("canvas");
    cv.width = Math.round(img.width * scale);
    cv.height = Math.round(img.height * scale);
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    var isbn = decodeCanvas(cv);
    URL.revokeObjectURL(img.src);
    btn.classList.remove("scanning"); btn.textContent = "Scan barcode";
    if(isbn) foundIsbn(isbn);
    else logLine({status:"unreadable"});
  };
  img.onerror = function(){
    btn.classList.remove("scanning"); btn.textContent = "Scan barcode";
    logLine({status:"unreadable", message:"That photo could not be opened."});
  };
  img.src = URL.createObjectURL(f);
});
$("scan").onclick = function(){
  if(!window.ISBNScanner){
    logLine({status:"unreadable",
             message:"The scanner didn't load — type the ISBN instead."});
    return;
  }
  if(liveAvailable()) startLive(); else takePhoto();
};
$("isbn").addEventListener("keydown", function(e){
  if(e.key==="Enter"){ e.preventDefault(); addCurrentIsbn(); }
});

/* ── item form, used for editing and for adding by hand ──────────────── */
function fieldRow(f, value){
  if(f.type==="section")
    return "<h3 style='margin:22px 0 0;font-size:13px;letter-spacing:.06em;" +
           "text-transform:uppercase;color:var(--sub)'>" + esc(f.label) + "</h3>";
  var id = "f_" + f.name;
  var input = (f.type==="multiline")
    ? "<textarea id=" + id + " rows=4>" + esc(value) + "</textarea>"
    : "<input id=" + id + " value=\"" + esc(value) + "\" autocomplete=off>";
  return "<label for=" + id + ">" + esc(f.label) + "</label>" + input;
}
function renderForm(schema, values, heading){
  $("form").innerHTML = "<h2 style='margin:4px 0 0'>" + esc(heading) + "</h2>" +
    schema.map(function(f){ return fieldRow(f, values[f.name]||""); }).join("");
  $("form")._schema = schema;
}
function openItem(id){
  $("item-err").textContent = "";
  api("/api/items/" + id).then(function(it){
    EDITING = {id: it.id};
    renderForm(it.schema, it.fields, it.type_name);
    show("item");
  }).catch(function(e){ alert(e.message); });
}
$("go-manual").onclick = function(){
  var book = (META.types||[]).filter(function(t){ return t.bib_key==="book"; })[0]
             || (META.types||[])[0];
  if(!book){ alert("No categories in this catalog."); return; }
  EDITING = {id:null, type_id: book.id};
  renderForm(book.fields, {}, "New " + book.display_name);
  show("item");
};
$("back").onclick = function(){ show(LAST_VIEW); };
$("save").onclick = function(){
  var schema = $("form")._schema || [], fields = {};
  schema.forEach(function(f){
    if(!f.name) return;                 // section heading, nothing to save
    var el = $("f_" + f.name);
    if(el) fields[f.name] = el.value;
  });
  $("item-err").textContent = "Saving…";
  var req = EDITING.id
    ? api("/api/items/" + EDITING.id, {method:"POST",
        body: JSON.stringify({fields: fields})})
    : api("/api/items", {method:"POST",
        body: JSON.stringify({type_id: EDITING.type_id, fields: fields})});
  req.then(function(){
    $("item-err").textContent = "";
    if(!EDITING.id){ META.total = (META.total||0) + 1;
                     $("count").textContent = META.total + " items"; }
    show(LAST_VIEW);
    if(LAST_VIEW==="browse") loadList($("q").value);
  }).catch(function(e){ $("item-err").textContent = e.message; });
};

/* ── tabs ────────────────────────────────────────────────────────────── */
$("tabs").addEventListener("click", function(e){
  var b = e.target.closest("button[data-go]");
  if(!b) return;
  show(b.dataset.go);
  if(b.dataset.go==="browse") loadList($("q").value);
});

/* Already paired on this phone? Go straight in. */
if(PIN){
  tryPair(PIN).catch(function(){ PIN=""; localStorage.removeItem("pin");
                                 show("pin"); });
} else { show("pin"); }
</script>
</body>
</html>
"""
