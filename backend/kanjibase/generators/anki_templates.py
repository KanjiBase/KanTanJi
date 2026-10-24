"""Anki card templates, ported verbatim from the old KanTanJi generator.

The stroke-order quiz (HanziWriter), the tap-to-reveal furigana and the
tap-to-copy behaviour are kept byte-for-byte where possible: the note type is
merged by id when people import a new pack, so its templates must stay stable
(see ``MODEL_ID`` in :mod:`kanjibase.generators.anki`).
"""

from __future__ import annotations

import json


def escape_json_for_html_script(text: str) -> str:
    """Safely embed JSON inside ``<script type="application/json">``."""
    return text.replace("</", "<\\/")


def hanziwriter_widget_html(ch: str, show_outline: bool, kind: str, strings: dict, data_json: str) -> str:
    """
    Inline widget HTML for one kanji.

    kind:
      - 'quiz'   -> interactive quiz for the FRONT side only
      - 'result' -> non-interactive result + correct output for the BACK side only

    Ordering (as requested):
      - cards[] (first) uses show_outline=True  (hint mode)
      - cards_translation[] (second) uses show_outline=False (recall mode)

    Vocabulary cards are not touched (no widget injected).
    """
    data_json = escape_json_for_html_script(data_json)
    outline = "1" if show_outline else "0"

    if kind == "quiz":
        return f"""
<div class="hw hw-quiz" data-hw-char="{ch}" data-hw-outline="{outline}">
  <div class="hw-grid"><div class="hw-target"></div></div>
  <div class="hw-status"></div>
  <script type="application/json" class="hw-data">{data_json}</script>
</div>
"""

    # kind == 'result'
    return f"""
<div class="hw hw-result" data-hw-char="{ch}" data-hw-outline="{outline}">
  <div class="hw-grid hw-composite">
    <div class="hw-correct"></div>
    <div class="hw-user"></div>
  </div>
  <div class="hw-status" style="margin-top:8px;"></div>
  <div style="margin-top:6px;font-size:9pt;color:gray;">{strings['correct_label']}</div>
  <script type="application/json" class="hw-data">{data_json}</script>
</div>
"""


CSS = """
.rl {padding:3px 9px;background:rgba(238,238,228,0.35);margin:0 5px;border-radius:3px;font-weight:bold;}
.rld {color: lightgray;font-weight:auto;background:rgba(238,238,228,0.25);}
.rldt {color: lightgray;}
.rlbl {visibility:hidden}
.qa {opacity:0.4;margin-bottom:15px}
.c {display: flex;flex-direction: column;justify-content: center; align-items: center;gap: 5px;width: 100%;text-align:center;}
.t {font-size:15pt;color: gray;font-weight: bold;}
.a {white-space: nowrap; font-size: 10pt;display:block;margin-bottom:10px;}
.o {background-color:rgba(188,188,188,0.1);color:gray!important;width: 100%;margin-top:25px;padding:5px 12px;border-radius:5px;text-align:left;}
.g {color:gray!important}
.u {background-color:rgba(50,50,50,0.2);border-radius:5px;padding:5px 12px;font-size:14pt;}

/* HanziWriter widget */
.hw {margin-top: 10px; width: 100%; display:flex; flex-direction:column; align-items:center;}
.hw-target {width: 240px; height: 240px;}
.hw-status {margin-top: 6px; font-size: 10pt; color: gray;}


/* HanziWriter practice block */
.hw { margin-top: 12px; }
.hw-grid {
  width: 260px;
  height: 260px;
  position: relative;
  border: 1px dashed rgba(242,242,242,0.25);
  border-radius: 6px;
  box-sizing: border-box;
}
.hw-grid::before, .hw-grid::after {
  content: "";
  position: absolute;
  left: 0; top: 0; right: 0; bottom: 0;
  pointer-events: none;
}
.hw-grid::before {
  /* center cross */
  background:
    linear-gradient(to right, rgba(242,242,242,0.18) 1px, transparent 1px) 50% 0 / 2px 100% no-repeat,
    linear-gradient(to bottom, rgba(242,242,242,0.18) 1px, transparent 1px) 0 50% / 100% 2px no-repeat;
}
.hw-target { width: 100%; height: 100%; }

/* Make user drawing thicker (SVG paths) */
.hw svg path {
  stroke-width: 28px !important;         /* tune: 20–45 */
  stroke-linecap: round !important;
  stroke-linejoin: round !important;
  vector-effect: non-scaling-stroke;     /* important if SVG gets scaled */
}
.hw .hw-user svg path {
  stroke-width: 15px !important;
}
.hw-target svg path {
  stroke-width: 14px !important;
  stroke-linecap: round !important;
  stroke-linejoin: round !important;
}

/* HanziWriter practice styling */
.hw { margin-top: 14px; }
.hw-grid { position: relative; width: 240px; height: 240px; margin: 0 auto; border: 2px dashed rgba(242,242,242,0.18); border-radius: 10px; }
.hw-grid:before, .hw-grid:after { content: ""; position: absolute; left: 50%; top: 0; width: 1px; height: 100%; background: rgba(242,242,242,0.10); transform: translateX(-0.5px); }
.hw-grid:after { left: 0; top: 50%; width: 100%; height: 1px; transform: translateY(-0.5px); }
.hw-target { position:absolute; inset:0; }
.hw-status { margin-top: 8px; font-size: 10pt; color: gray; }
.hw-panels { display:flex; gap: 22px; justify-content:center; margin-top: 14px; flex-wrap: wrap; }
.hw-panel-label { font-size: 9pt; color: gray; margin-top: 6px; }
.hw-glyph { width:240px; height:240px; display:flex; align-items:center; justify-content:center; }
.hw-glyph-char { font-size: 160px; line-height: 1; color: #f2f2f2; font-family: 'Hiragino Mincho ProN','Yu Mincho','MS Mincho',serif; }

/* Composite result overlay: red correct underneath, user drawing on top */
.hw-composite { position: relative; }
.hw-composite .hw-correct,
.hw-composite .hw-user {
  position: absolute;
  inset: 0;
}
.hw-composite .hw-correct { opacity: 1; }
.hw-composite .hw-user { pointer-events: none; } /* don't block taps */

/* Tap-to-copy (mirrors html_generator.py copyable styles) */
.copyable { position: relative; cursor: pointer; }
.copyable::after {
  content: 'Copied!'; position: absolute; top: -25px; right: -50px;
  background-color: #d9f9e6; color: #363636; font-size: 12px;
  padding: 2px 8px; border-radius: 4px;
  opacity: 0; visibility: hidden;
  transition: opacity 0.3s ease, visibility 0.3s ease;
  pointer-events: none;
}
.copyable.copied::after { opacity: 1; visibility: visible; }
"""


_HANZIWRITER_INIT_BODY = r"""
 function safeJsonParse(txt) {
  try { return JSON.parse(txt || '{}'); } catch(e) { return {}; }
 }
 function isBackSide() {
  return !!document.getElementById('hw-back-marker');
 }
 function initQuizBlocks() {
  var blocks = document.querySelectorAll('.hw.hw-quiz[data-hw-char]');
  if (!blocks || blocks.length === 0) return;
   blocks.forEach(function(block, idx) {
   if (block.dataset.hwInited === '1') return;
   block.dataset.hwInited = '1';
   var ch = block.dataset.hwChar;
   var outline = block.dataset.hwOutline === '1';
   var target = block.querySelector('.hw-target');
   var status = block.querySelector('.hw-status');
   var dataEl = block.querySelector('script.hw-data');
   if (!ch || !target || !status || !dataEl) return;

   var charData = safeJsonParse(dataEl.textContent);
   if (!charData || !charData.strokes) {
    status.textContent = T.stroke_data_missing + ch;
    return;
   }
   // Unique target id
   var tid = 'hw-target-' + idx + '-' + Math.floor(Math.random() * 1e9);
   target.setAttribute('id', tid);

   function parseRgb(rgb) {
    const m = rgb.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
    return m ? [parseInt(m[1],10), parseInt(m[2],10), parseInt(m[3],10)] : null;
   }

   function isDarkBg() {
    const bg = getComputedStyle(document.body).backgroundColor || "";
    const rgb = parseRgb(bg);
    if (!rgb) return false; // fallback: assume light
    const [r,g,b] = rgb;
    const lum = (0.2126*r + 0.7152*g + 0.0722*b) / 255;
    return lum < 0.5;
   }

   const dark = isDarkBg();
   const palette = dark ? {
    strokeColor:  "#f2f2f2",
    outlineColor: "rgba(255,255,255,0.22)",
    drawingColor: "#ffffff",
    highlightColor:"#ffd166",
    radicalColor: "#ffffff"
   } : {
    strokeColor:  "#111111",
    outlineColor: "rgba(0,0,0,0.18)",
    drawingColor: "#000000",
    highlightColor:"#f77f00",
    radicalColor: "#000000"
   };

   var writer = HanziWriter.create(tid, ch, {
    ...palette,
    width: 240,
    height: 240,
    padding: 10,
    showCharacter: false,
    showOutline: outline,
    charDataLoader: function() { return charData; }
   });

   var drawn = [];
   var mistakes = 0;
   var totalStrokes = (charData && charData.strokes) ? charData.strokes.length : null;
   var key = 'hw_last_' + ch + '_' + (outline ? 'o' : 'r');
   status.textContent = outline ? T.instruction_outline : T.instruction_recall;

   function saveProgress(complete) {
    try {
     localStorage.setItem(key, JSON.stringify({
      ch: ch,
      outline: outline,
      totalMistakes: mistakes,
      drawn: drawn,
      totalStrokes: totalStrokes,
      complete: !!complete
     }));
    } catch(e) {}
   }

   writer.quiz({
    showOutline: outline,
    showCharacter: false,
    highlightOnComplete: true,
    showHintAfterMisses: 1,
    onMistake: function(strokeData) {
     mistakes = strokeData && typeof strokeData.totalMistakes === 'number' ? strokeData.totalMistakes : (mistakes + 1);
     status.textContent = T.mistakes_prefix + mistakes;
     saveProgress(false);
    },
    onCorrectStroke: function(strokeData) {
     if (strokeData && strokeData.drawnPath && strokeData.drawnPath.pathString) {
      drawn.push(strokeData.drawnPath.pathString);
     }
     if (strokeData && typeof strokeData.totalMistakes === 'number') {
      mistakes = strokeData.totalMistakes;
     }
     saveProgress(false);
    },
    onComplete: function(summary) {
     if (summary && typeof summary.totalMistakes === 'number') {
      mistakes = summary.totalMistakes;
     }
     status.textContent = T.done_prefix + mistakes;
     saveProgress(true);
    }
   });
  });
 }

 function renderUserSvg(paths, strokeColor) {
  function inferBoxSize(ps) {
   var maxVal = 0;
   (ps || []).forEach(function(d) {
    if (!d) return;
    var nums = d.match(/-?\d*\.?\d+/g) || [];
    nums.forEach(function(n) {
     var v = Math.abs(parseFloat(n));
     if (!isNaN(v) && v > maxVal) maxVal = v;
    });
   });
   // Heuristic: if it's near 1024 assume 1024-space, otherwise use max (min 240) with padding.
   if (maxVal > 600) return 1024;
   if (maxVal < 10) return 240;
   return Math.max(240, Math.ceil(maxVal * 1.05));
  }

  var box = inferBoxSize(paths);
  var color = strokeColor || "#f2f2f2";
  var p = (paths || []).map(function(d) {
   return '<path d="' + d.replace(/"/g,'&quot;') + '" fill="none" stroke="' + color +
    '" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>';
  }).join('');

  return ('<svg viewBox="0 0 ' + box + ' ' + box + '" width="240" height="240" style="display:block;margin:auto">' + p + '</svg>');
 }

 function initBackResults() {
  var blocks = document.querySelectorAll('.hw.hw-result[data-hw-char]');
  if (!blocks || blocks.length === 0) return;
  try {
   document.querySelectorAll('.qa').forEach(function(el){ el.style.display = 'none'; });
   document.querySelectorAll('.qa + br').forEach(function(el){ el.style.display='none'; });
   document.querySelectorAll('.qa + br + br').forEach(function(el){ el.style.display='none'; });
  } catch(e) { console.error(e); }

  var block = blocks[0];
  for (var i = 1; i < blocks.length; i++) {
   try { blocks[i].remove(); } catch(e) { console.error(e); }
  }

  (function(block, idx) {
   if (block.dataset.hwInited === '1') return;
   block.dataset.hwInited = '1';
   var ch = block.dataset.hwChar;
   var outline = block.dataset.hwOutline === '1';
   var userEl = block.querySelector('.hw-user');
   var correctEl = block.querySelector('.hw-correct');
   var status = block.querySelector('.hw-status');
   var dataEl = block.querySelector('script.hw-data');
   if (!ch || !userEl || !correctEl || !status || !dataEl) return;

   var charData = safeJsonParse(dataEl.textContent);
   var key = 'hw_last_' + ch + '_' + (outline ? 'o' : 'r');
   var saved = {};
   try { saved = safeJsonParse(localStorage.getItem(key) || '{}'); } catch(e) { console.error(e); }

   function parseRgb(rgb) {
    const m = rgb.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
    return m ? [parseInt(m[1],10), parseInt(m[2],10), parseInt(m[3],10)] : null;
   }
   function isDarkBg() {
    const bg = getComputedStyle(document.body).backgroundColor || "";
    const rgb = parseRgb(bg);
    if (!rgb) return false;
    const [r,g,b] = rgb;
    const lum = (0.2126*r + 0.7152*g + 0.0722*b) / 255;
    return lum < 0.5;
   }
   const dark = isDarkBg();
   const palette = dark ? {
    userInk: "#f2f2f2",
    correctRed: "rgb(255, 80, 80)"
   } : {
    userInk: "#111111",
    correctRed: "rgb(200, 0, 0)"
   };

   var savedDrawn = (saved && Array.isArray(saved.drawn)) ? saved.drawn : null;
   var drawnCount = savedDrawn ? savedDrawn.length : 0;
   if (saved && saved.complete === false) {
    var total = saved.totalStrokes;
    status.textContent = total
     ? T.unfinished_with_total.replace('{drawn}', drawnCount).replace('{total}', total)
     : T.unfinished_no_total.replace('{drawn}', drawnCount);
   } else if (saved && typeof saved.totalMistakes === 'number') {
    status.textContent = T.result_prefix + saved.totalMistakes;
   } else {
    status.textContent = T.mistakes_unknown;
   }

   if (drawnCount > 0) {
    userEl.innerHTML = renderUserSvg(savedDrawn, palette.userInk);
   } else {
    userEl.innerHTML = '<div style="color:gray;font-size:10pt;">' + T.no_drawing + '</div>';
   }

   try { localStorage.removeItem(key); } catch(e) {}

   var cid = 'hw-correct-' + idx + '-' + Math.floor(Math.random() * 1e9);
   correctEl.setAttribute('id', cid);
   correctEl.innerHTML = ''; 
   try {
    var w = HanziWriter.create(cid, ch, {
     width: 240,
     height: 240,
     padding: 10,
     showOutline: false,
     showCharacter: true,
     strokeColor: palette.correctRed,
     outlineColor: 'rgba(0,0,0,0)',
     drawingColor: 'rgba(0,0,0,0)',
     highlightColor: 'rgba(0,0,0,0)',
     charDataLoader: function() { return charData; }
    });
    if (w && typeof w.showCharacter === 'function') w.showCharacter();
   } catch(e) {
    correctEl.innerHTML = '<div style="color:gray;font-size:10pt;">' + T.cannot_render + '</div>';
    console.error(e);
   }
  })(block, 0);
 }

function initAll() {
 if (typeof HanziWriter === 'undefined') {
  setTimeout(initAll, 30);
  return;
 }
 if (isBackSide()) {
  initBackResults();
 } else {
  initQuizBlocks();
 }
}

setTimeout(initAll, 1);
})();
</script>
"""


def hanziwriter_init_js(strings: dict) -> str:
    """Global HanziWriter set-up; ``strings`` are the on-card messages."""
    return (
        "\n<script>\n(function() {\n var T = "
        + escape_json_for_html_script(json.dumps(strings, ensure_ascii=False))
        + ";\n"
        + _HANZIWRITER_INIT_BODY
    )



# Tap-to-copy delegate. Capture-phase so it coexists with the bubble-phase
# furigana-toggle handler. Idempotent across Q->A re-parses.
#
# AnkiDroid's WebView usually does NOT expose navigator.clipboard (no secure
# context), so we fall back to a hidden-textarea + document.execCommand('copy').
COPY_JS = r"""
<script>
if(!window.__ktjCopyInit){
  window.__ktjCopyInit = true;
  function __ktjExtractText(node){
    if(node.nodeType===Node.TEXT_NODE) return node.textContent;
    if(node.nodeType===Node.ELEMENT_NODE && node.tagName!=='RT')
      return Array.from(node.childNodes).map(__ktjExtractText).join('');
    return '';
  }
  function __ktjCopy(text){
    // execCommand first: works in Anki Desktop's unfocused WebView (where
    // navigator.clipboard.writeText rejects with "Document is not focused")
    // and in AnkiDroid's non-secure WebView (where clipboard API is absent).
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly','');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '0';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      if(ok) return Promise.resolve();
    } catch(e) { console.error(e); }
    if(navigator.clipboard && navigator.clipboard.writeText){
      try { return navigator.clipboard.writeText(text); } catch(e) { console.error(e); }
    }
    return Promise.reject(new Error('copy failed'));
  }
  document.addEventListener('click', function(e){
    var el = e.target.closest && e.target.closest('.copyable');
    if(!el) return;
    var txt = __ktjExtractText(el).trim();
    if(!txt) return;
    __ktjCopy(txt).then(function(){
      el.classList.add('copied');
      setTimeout(function(){ el.classList.remove('copied'); }, 1200);
    }).catch(console.error);
  }, true);
}
</script>
"""


# Furigana / hidden-label toggle. Each tap flips visibility of `ruby rt` and
# `.rlbl` so accidentally revealing them can be undone with another tap.
# The shown-state flag is reset on every card parse (sits outside the init
# guard) because each Q->A flip rebuilds the DOM with defaults hidden.
FURIGANA_TOGGLE_JS = r"""
<script>
window.__ktjFurShown = false;
if(!window.__ktjFurInit){
  window.__ktjFurInit = true;
  document.addEventListener('click', function(e){
    if(e.target.closest && e.target.closest('.copyable')) return;
    window.__ktjFurShown = !window.__ktjFurShown;
    var v = window.__ktjFurShown ? 'visible' : 'hidden';
    document.querySelectorAll('ruby rt, .rlbl').forEach(function(x){
      x.style.visibility = v;
    });
  });
}
</script>
"""
