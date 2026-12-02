(function () {
  "use strict";

  var room = document.getElementById("room");
  if (!room) return;

  var $ = function (id) { return document.getElementById(id); };
  var iid = room.dataset.iid;
  var turnLimit = parseInt(room.dataset.turnLimit, 10) || 30;
  var turnsLeft = parseInt(room.dataset.turnsLeft, 10);
  var hintsUsed = parseInt(room.dataset.hintsUsed, 10) || 0;
  var live = room.dataset.status === "live";
  var fresh = room.dataset.fresh === "true";

  var transcript = $("transcript"), input = $("input"), sendBtn = $("sendBtn"), micBtn = $("micBtn");
  var statusEl = $("status"), turnsEl = $("turnsLeft"), toastEl = $("toast");
  var dock = $("dock"), ended = $("endedBanner"), lobby = $("lobby");

  var busy = false, attachedImage = null;
  var isTouch = window.matchMedia("(pointer: coarse)").matches;
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
    sget: function (k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    sset: function (k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} }
  };

  // ------------------------------------------------------------ helpers
  var toastTimer;
  function toast(msg, ms) {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, ms || 3200);
  }
  function setStatus(text, isLive) { statusEl.textContent = text; statusEl.classList.toggle("live", !!isLive); }
  function updateTurns() {
    if (isNaN(turnsLeft)) return;
    turnsEl.textContent = turnsLeft <= 5 ? (turnsLeft === 1 ? "1 reply left" : turnsLeft + " replies left") : "";
    var meter = document.querySelector("#repliesMeter span");
    if (meter) meter.style.setProperty("--left", Math.max(0, Math.min(100, (turnsLeft / turnLimit) * 100)) + "%");
    $("repliesMeter").title = turnsLeft + " of " + turnLimit + " replies left";
  }
  function scrollDown() { transcript.scrollTop = transcript.scrollHeight; }
  function setHints(n) {
    hintsUsed = n;
    document.querySelectorAll("#hintMarks i").forEach(function (m, i) { m.classList.toggle("used", i < n); });
    $("hintMarks").setAttribute("aria-label", "Hints used: " + n + " of " + room.dataset.hintsTotal);
  }

  function addMessage(role, text, opts) {
    opts = opts || {};
    var wrap = document.createElement("div");
    wrap.className = "msg " + (role === "tutor" ? "msg-tutor" : role === "error" ? "msg-tutor msg-error" : "msg-you");
    var who = document.createElement("p");
    who.className = "who";
    who.textContent = role === "you" ? "You" : "Tutor";
    var body = document.createElement("div");
    body.className = "body";
    body.textContent = text || "";
    if (opts.image) {
      var note = document.createElement("span");
      note.className = "shared-note";
      note.textContent = "Showed the scratchpad";
      body.appendChild(note);
    }
    wrap.appendChild(who);
    wrap.appendChild(body);
    transcript.appendChild(wrap);
    if (text) window.renderMath && window.renderMath(body);
    scrollDown();
    return { wrap: wrap, who: who, body: body };
  }

  function addTag(whoEl, label) {
    var t = document.createElement("span");
    t.className = "tag";
    t.textContent = label;
    whoEl.appendChild(t);
  }

  function addPlay(whoEl, text) {
    if (!("speechSynthesis" in window)) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "play-btn";
    b.textContent = "Play";
    b.setAttribute("aria-label", "Read this question aloud");
    b.addEventListener("click", function () { speak(text, true); });
    whoEl.appendChild(b);
  }

  function endInterview() {
    live = false;
    dock.hidden = true;
    ended.hidden = false;
    stopListening(false);
    setTimeout(scrollDown, 50);
  }

  // ------------------------------------------------------------ timer
  var startKey = "iv_begun_" + iid;
  var startedAt = null;
  function startTimer(ts) {
    startedAt = ts;
    tick();
    setInterval(tick, 1000);
  }
  function tick() {
    if (!startedAt) return;
    var s = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
    $("timer").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  }

  // ------------------------------------------------------------ board toggle
  var board = $("problemBoard"), toggle = $("boardToggle");
  toggle.addEventListener("click", function () {
    var collapsed = board.classList.toggle("collapsed");
    toggle.textContent = collapsed ? "Show problem" : "Hide";
    toggle.setAttribute("aria-expanded", String(!collapsed));
  });

  // ------------------------------------------------------------ composer
  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 160) + "px"; }
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey && !isTouch) { e.preventDefault(); send(); }
  });
  sendBtn.addEventListener("click", function () { send(); });
  document.querySelectorAll("[data-say]").forEach(function (b) {
    b.addEventListener("click", function () {
      input.value = (input.value ? input.value.trim() + " " : "") + b.dataset.say;
      autosize();
      send();
    });
  });

  // ------------------------------------------------------------ sending + streaming
  function send(textOverride, imageOverride) {
    if (busy || !live) return;
    var text = (textOverride != null ? textOverride : input.value).trim();
    var image = imageOverride !== undefined ? imageOverride : attachedImage;
    if (!text && !image) { input.focus(); return; }

    busy = true;
    sendBtn.disabled = true;
    micBtn.disabled = true;
    stopSpeaking();
    addMessage("you", text, { image: !!image });
    // On phones the board folds away after the first reply so the conversation has room.
    if (!desk.matches && !board.classList.contains("collapsed") && !board.dataset.autoFolded) {
      board.dataset.autoFolded = "1";
      board.classList.add("collapsed");
      toggle.textContent = "Show problem";
      toggle.setAttribute("aria-expanded", "false");
    }
    input.value = "";
    autosize();
    clearAttachment();

    var tutor = addMessage("tutor", "");
    tutor.wrap.classList.add("thinking");
    setStatus("Tutor is thinking", true);
    var hintsBefore = hintsUsed;
    var full = "";
    speakStreamStart();

    fetch("/interview/api/" + encodeURIComponent(iid) + "/turn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text, image: image })
    }).then(function (res) {
      if (!res.ok || !res.body) {
        return res.json().catch(function () { return {}; }).then(function (j) {
          var err = new Error(j.error || "Something went wrong.");
          err.final = res.status === 409;
          throw err;
        });
      }
      var reader = res.body.getReader(), decoder = new TextDecoder(), buf = "", finished = false;

      function handle(block) {
        var ev = "message", data = "";
        block.split("\n").forEach(function (line) {
          if (line.indexOf("event:") === 0) ev = line.slice(6).trim();
          else if (line.indexOf("data:") === 0) data += line.slice(5).trim();
        });
        if (!data) return;
        var payload = JSON.parse(data);
        if (ev === "delta") {
          full += payload.t;
          tutor.body.textContent = full;
          speakStreamFeed(full);
          scrollDown();
        } else if (ev === "done") {
          finished = true;
          tutor.wrap.classList.remove("thinking");
          window.renderMath && window.renderMath(tutor.body);
          if (payload.hints_used > hintsBefore) addTag(tutor.who, "Hint");
          addPlay(tutor.who, full);
          setHints(payload.hints_used);
          turnsLeft = payload.turns_left;
          updateTurns();
          speakStreamEnd(full);
          if (payload.ended) endInterview();
        } else if (ev === "error") {
          throw new Error(payload.message);
        }
      }
      function pump() {
        return reader.read().then(function (r) {
          if (r.done) {
            if (buf.trim()) handle(buf);
            if (!finished) throw new Error("The connection dropped.");
            return;
          }
          buf += decoder.decode(r.value, { stream: true });
          var parts = buf.split("\n\n");
          buf = parts.pop();
          parts.forEach(handle);
          return pump();
        });
      }
      return pump();
    }).catch(function (err) {
      tutor.wrap.remove();
      // The failed message is shown with a one-tap retry rather than silently refilled.
      var sent = transcript.lastElementChild;
      if (sent && sent.classList.contains("msg-you")) sent.remove();
      var e = addMessage("error", err.message);
      if (!err.final) {
        var retry = document.createElement("button");
        retry.type = "button";
        retry.className = "btn btn-small retry";
        retry.textContent = "Send again";
        retry.addEventListener("click", function () { e.wrap.remove(); send(text, image || null); });
        e.body.appendChild(document.createElement("br"));
        e.body.appendChild(retry);
      }
      if (err.final) endInterview();
    }).finally(function () {
      busy = false;
      sendBtn.disabled = false;
      micBtn.disabled = false;
      if (live) setStatus("Your turn");
    });
  }

  // ------------------------------------------------------------ voice in
  var Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  var rec = null, listening = false, baseText = "", sendOnStop = false;

  function startListening() {
    if (!Rec) { toast("Voice input isn't available in this browser. Use Chrome, Edge or Safari, or type.", 4500); return false; }
    if (listening || busy || !live) return false;
    stopSpeaking();
    rec = new Rec();
    rec.lang = "en-GB";
    rec.continuous = true;
    rec.interimResults = true;
    baseText = input.value ? input.value.trim() + " " : "";
    rec.onresult = function (e) {
      var finalText = "", interim = "";
      for (var i = 0; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript;
        else interim += e.results[i][0].transcript;
      }
      input.value = baseText + finalText + interim;
      autosize();
    };
    rec.onerror = function (e) {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        toast("Microphone access is blocked. Allow it in your browser's site settings, or type.", 4500);
      }
    };
    rec.onend = function () {
      listening = false;
      micBtn.setAttribute("aria-pressed", "false");
      micBtn.setAttribute("aria-label", "Talk");
      if (live && !busy) setStatus("Your turn");
      if (sendOnStop && input.value.trim()) send();
      sendOnStop = false;
    };
    try {
      rec.start();
      listening = true;
      micBtn.setAttribute("aria-pressed", "true");
      micBtn.setAttribute("aria-label", "Stop and send");
      setStatus("Listening", true);
      return true;
    } catch (err) { toast("Couldn't start the microphone. Try again."); return false; }
  }
  function stopListening(andSend) {
    if (!rec || !listening) return;
    sendOnStop = !!andSend;
    rec.stop();
  }
  micBtn.addEventListener("click", function () { if (listening) stopListening(true); else startListening(); });

  // Hold Space to talk (desktop), unless typing or using a control.
  var ptt = false;
  document.addEventListener("keydown", function (e) {
    if (e.code !== "Space" || e.repeat || isTouch) return;
    var t = document.activeElement;
    if (t && (t.tagName === "TEXTAREA" || t.tagName === "INPUT" || t.tagName === "BUTTON" || t.tagName === "A" || t.isContentEditable)) return;
    if (!lobby.hidden) return;
    e.preventDefault();
    if (startListening()) ptt = true;
  });
  document.addEventListener("keyup", function (e) {
    if (e.code !== "Space" || !ptt) return;
    e.preventDefault();
    ptt = false;
    stopListening(true);
  });

  // ------------------------------------------------------------ voice out
  var ttsBtn = $("ttsToggle"), ttsLobby = $("ttsLobby");
  var ttsOn = store.get("iv_tts") === "1";
  function syncTts() {
    ttsBtn.setAttribute("aria-pressed", String(ttsOn));
    if (ttsLobby) ttsLobby.checked = ttsOn;
  }
  function setTts(on) { ttsOn = on; store.set("iv_tts", on ? "1" : "0"); syncTts(); if (!on) stopSpeaking(); }
  if (!("speechSynthesis" in window)) {
    ttsBtn.hidden = true;
    if (ttsLobby) ttsLobby.closest(".switch-row").hidden = true;
  } else { syncTts(); }
  ttsBtn.addEventListener("click", function () { setTts(!ttsOn); });
  if (ttsLobby) ttsLobby.addEventListener("change", function () { setTts(ttsLobby.checked); });

  // ---------------------------------------------------------- the tutor's voice
  // The browser's own speech engine, made to sound like a person rather than a
  // screen reader: the best voice the device has, spoken a sentence at a time
  // (starting while the reply is still arriving), at a calm pace, with maths
  // and abbreviations read the way a tutor would say them.
  var GREEK = { alpha: "alpha", beta: "beta", gamma: "gamma", delta: "delta", epsilon: "epsilon",
    theta: "theta", lambda: "lambda", mu: "mu", nu: "nu", rho: "rho", sigma: "sigma", tau: "tau",
    phi: "phi", omega: "omega", pi: "pi", Delta: "delta", Omega: "omega", Sigma: "sigma" };
  function speakable(text) {
    return text
      // maths, before the generic backslash strip
      .replace(/\\d?frac\{([^}]*)\}\{([^}]*)\}/g, " $1 over $2 ")
      .replace(/\\sqrt\{([^}]*)\}/g, " root $1 ")
      .replace(/\^\{?2\}?/g, " squared")
      .replace(/\^\{?3\}?/g, " cubed")
      .replace(/\^\{?([^}\s]+)\}?/g, " to the power $1 ")
      .replace(/_\{?([^}\s]+)\}?/g, " $1")
      .replace(/\\(le|leq)\b|≤/g, " less than or equal to ")
      .replace(/\\(ge|geq)\b|≥/g, " greater than or equal to ")
      .replace(/\\(ne|neq)\b|≠/g, " is not equal to ")
      .replace(/\\approx|≈/g, " is about ")
      .replace(/\\(times|cdot)\b|×/g, " times ")
      .replace(/\\to\b|→/g, " tends to ")
      .replace(/\\infty|∞/g, " infinity ")
      .replace(/\\(sin|cos|tan|ln|log|exp)\b/g, function (m, f) {
        return { sin: " sine ", cos: " cos ", tan: " tan ", ln: " log ", log: " log ", exp: " e to the " }[f];
      })
      .replace(/\\([A-Za-z]+)/g, function (m, w) { return GREEK[w] ? " " + GREEK[w] + " " : " "; })
      .replace(/([A-Za-z])'\(([A-Za-z])\)/g, "$1 prime of $2")
      .replace(/\s[-−]\s/g, " minus ")
      .replace(/\s\+\s/g, " plus ")
      .replace(/\s=\s/g, " equals ")
      .replace(/\s<\s/g, " is less than ")
      .replace(/\s>\s/g, " is greater than ")
      .replace(/π/g, " pi ").replace(/θ/g, " theta ").replace(/λ/g, " lambda ").replace(/ω/g, " omega ")
      .replace(/[${}]/g, "")
      // words a tutor would say in full
      .replace(/\be\.g\.,?/gi, "for example,")
      .replace(/\bi\.e\.,?/gi, "that is,")
      .replace(/\betc\./gi, "and so on.")
      .replace(/\bvs\.?\b/gi, "versus")
      // formatting that should never be read out
      .replace(/[*_#`>]+/g, " ")
      .replace(/^\s*[-•]\s+/gm, "")
      .replace(/\s*[—–]\s*/g, ", ")
      .replace(/\s+/g, " ")
      .trim();
  }

  // Rank every English voice and keep the best. Neural "Natural"/"Online"
  // voices (Edge, Windows), Enhanced/Premium/Siri voices (Apple) and Google's
  // UK voices sound human; the old compact and novelty voices do not.
  var voice = null;
  function voiceScore(v) {
    if (!/^en/i.test(v.lang)) return -1;
    var n = v.name, s = 0;
    if (/Natural|Neural|Online|Premium|Enhanced|Siri/i.test(n)) s += 100;
    if (/en[-_]GB/i.test(v.lang)) s += 40;
    if (/Google UK English/i.test(n)) s += 30;
    if (/Ryan|Sonia|Libby|Thomas|Maisie|Daniel|Serena|Arthur|Martha|Oliver|Kate/i.test(n)) s += 15;
    if (/Compact|eSpeak|Fred|Albert|Zarvox|Bells|Boing|Bubbles|Cellos|Trinoids|Whisper|Bad News|Good News|Jester|Organ|Superstar|Wobble/i.test(n)) s -= 200;
    return s;
  }
  function pickVoice() {
    var vs = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    var best = null, bestScore = -1;
    vs.forEach(function (v) { var sc = voiceScore(v); if (sc > bestScore) { best = v; bestScore = sc; } });
    voice = best;
  }
  if (window.speechSynthesis) { pickVoice(); speechSynthesis.onvoiceschanged = pickVoice; }

  // Split into sentences (long ones at a comma), so speech starts sooner, has
  // natural breaths between sentences, and dodges Chrome cutting off long
  // utterances after about 15 seconds.
  function sentences(text) {
    // Abbreviations first, so "e.g." is not taken for the end of a sentence;
    // a full stop only ends one when a space follows, so 2.5 stays whole.
    text = text.replace(/\be\.g\.,?/gi, "for example,").replace(/\bi\.e\.,?/gi, "that is,")
               .replace(/\betc\./gi, "and so on.").replace(/\b(Dr|Mr|Mrs|Ms|Prof|St)\./g, "$1");
    var parts = (text.match(/[\s\S]*?[.!?]+["')\]]*(?=\s|$)|[\s\S]+$/g) || [text])
      .map(function (p) { return p.trim(); }).filter(Boolean);
    var out = [];
    parts.forEach(function (p) {
      while (p.length > 180) {
        var cut = p.lastIndexOf(", ", 180);
        if (cut < 60) cut = p.lastIndexOf(" ", 180);
        if (cut < 1) break;
        out.push(p.slice(0, cut + 1).trim());
        p = p.slice(cut + 1).trim();
      }
      if (p) out.push(p);
    });
    return out;
  }
  function say(chunk) {
    var t = speakable(chunk);
    if (!/[A-Za-z0-9]/.test(t)) return;
    var u = new SpeechSynthesisUtterance(t);
    if (voice) u.voice = voice;
    u.lang = voice ? voice.lang : "en-GB";
    u.rate = 0.96;
    u.pitch = 1;
    speechSynthesis.speak(u);
  }
  function speak(text, force) {
    if ((!ttsOn && !force) || !window.speechSynthesis || !text) return;
    stopSpeaking();
    sentences(text).forEach(say);
  }
  // While a reply streams in: speak each sentence once it is complete, then
  // whatever is left when the reply finishes.
  var spokenUpTo = 0;
  function speakStreamStart() { spokenUpTo = 0; if (ttsOn && window.speechSynthesis) stopSpeaking(); }
  function speakStreamFeed(full) {
    if (!ttsOn || !window.speechSynthesis) return;
    var rest = full.slice(spokenUpTo), m, last = -1, re = /[.!?]["')\]]*\s/g;
    while ((m = re.exec(rest))) {
      // "e.g. " or "Dr. " is not the end of a sentence.
      if (/\b(e\.g|i\.e|etc|Dr|Mr|Mrs|Ms|Prof|St)$/i.test(rest.slice(0, m.index))) continue;
      last = m.index + m[0].length;
    }
    if (last > 0) { sentences(rest.slice(0, last)).forEach(say); spokenUpTo += last; }
  }
  function speakStreamEnd(full) {
    if (!ttsOn || !window.speechSynthesis) return;
    var rest = full.slice(spokenUpTo);
    if (rest.trim()) sentences(rest).forEach(say);
    spokenUpTo = full.length;
  }
  function stopSpeaking() { if (window.speechSynthesis) speechSynthesis.cancel(); }

  // Play buttons on tutor messages already on the page
  document.querySelectorAll(".msg-tutor .who").forEach(function (w) {
    addPlay(w, w.nextElementSibling ? w.nextElementSibling.textContent : "");
  });

  // ------------------------------------------------------------ lobby + mic test
  var micStream = null, micRaf = null, audioCtx = null;
  function stopMicTest() {
    if (micRaf) cancelAnimationFrame(micRaf);
    if (micStream) micStream.getTracks().forEach(function (t) { t.stop(); });
    if (audioCtx) audioCtx.close().catch(function () {});
    micStream = null; micRaf = null; audioCtx = null;
    var lvl = $("micLevel"); if (lvl) lvl.style.width = "0";
  }
  function micMessage(text, cls) {
    var el = $("micState");
    el.textContent = text;
    el.className = "mic-state" + (cls ? " " + cls : "");
  }
  function runMicTest() {
    if (!Rec) micMessage("Voice input isn't supported in this browser, so you'll type. Chrome, Edge and Safari support it.", "bad");
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (Rec) micMessage("Your browser can't run a mic test here, but voice input should still work.");
      return;
    }
    stopMicTest();
    micMessage("Asking for microphone access…");
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      micStream = stream;
      var Ctx = window.AudioContext || window.webkitAudioContext;
      audioCtx = new Ctx();
      var src = audioCtx.createMediaStreamSource(stream);
      var an = audioCtx.createAnalyser();
      an.fftSize = 512;
      src.connect(an);
      var data = new Uint8Array(an.fftSize), heard = false;
      micMessage(Rec ? "Say something. The bar should move." : "Your mic works, but this browser can't turn speech into text, so type your answers.", Rec ? "" : "bad");
      (function loop() {
        an.getByteTimeDomainData(data);
        var peak = 0;
        for (var i = 0; i < data.length; i++) peak = Math.max(peak, Math.abs(data[i] - 128));
        var pct = Math.min(100, peak / 64 * 100);
        $("micLevel").style.width = pct + "%";
        if (pct > 18 && !heard && Rec) { heard = true; micMessage("Working. You're ready.", "ok"); }
        micRaf = requestAnimationFrame(loop);
      })();
      setTimeout(stopMicTest, 15000);
    }).catch(function () {
      micMessage("Microphone blocked. Allow it in your browser's site settings, or just type.", "bad");
    });
  }
  $("micTest").addEventListener("click", runMicTest);

  function begin() {
    stopMicTest();
    lobby.hidden = true;
    var ts = Date.now();
    store.sset(startKey, String(ts));
    startTimer(ts);
    var opener = document.querySelector(".msg-tutor .body");
    if (opener) speak(opener.textContent);
    if (!isTouch) input.focus();
  }
  $("beginBtn").addEventListener("click", begin);

  if (fresh && !store.sget(startKey)) {
    lobby.hidden = false;
    if (!isTouch) $("beginBtn").focus();
  } else {
    var saved = parseInt(store.sget(startKey), 10);
    var server = new Date(room.dataset.started).getTime();
    startTimer(!isNaN(saved) ? saved : (!isNaN(server) ? server : Date.now()));
  }

  // ------------------------------------------------------------ scratchpad
  // Strokes are kept as vectors so undo, redo and resizing redraw exactly.
  var pad = $("pad"), canvas = $("padCanvas"), ctx = canvas.getContext("2d");
  var desk = window.matchMedia("(min-width: 900px)");
  var tool = "white", size = 2.4, strokes = [], undone = [], current = null;
  var COLORS = { white: "243,241,236", grey: "150,147,141" };

  function rand(seed) { return function () { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }; }

  function drawSegment(s, a, b, r) {
    if (s.tool === "eraser") {
      ctx.globalCompositeOperation = "destination-out";
      ctx.strokeStyle = "rgba(0,0,0,1)";
      ctx.lineWidth = s.size * 9;
      ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      ctx.globalCompositeOperation = "source-over";
      return;
    }
    var c = COLORS[s.tool] || COLORS.white;
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.strokeStyle = "rgba(" + c + ",0.92)";
    ctx.lineWidth = s.size + (b.p || 0.5) * s.size * 0.4;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    for (var i = 0; i < 3; i++) {
      var j = function () { return (r() - 0.5) * s.size; };
      ctx.strokeStyle = "rgba(" + c + ",0.16)";
      ctx.lineWidth = Math.max(1, s.size * 0.45);
      ctx.beginPath(); ctx.moveTo(a.x + j(), a.y + j()); ctx.lineTo(b.x + j(), b.y + j()); ctx.stroke();
    }
  }
  function drawStroke(s) {
    var r = rand(s.seed);
    for (var i = 1; i < s.pts.length; i++) drawSegment(s, s.pts[i - 1], s.pts[i], r);
    if (s.pts.length === 1) drawSegment(s, s.pts[0], s.pts[0], r);
  }
  function redraw() {
    ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height); ctx.restore();
    strokes.forEach(drawStroke);
    syncPadUi();
  }
  function hasInk() { return strokes.some(function (s) { return s.tool !== "eraser"; }); }
  function syncPadUi() {
    $("padUndo").disabled = !strokes.length;
    $("padRedo").disabled = !undone.length;
    $("padEmpty").hidden = hasInk();
  }
  function sizeCanvas() {
    var rect = canvas.getBoundingClientRect();
    if (!rect.width) return;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    redraw();
  }
  function padVisible() { return desk.matches || !pad.hidden; }
  function syncPadMode() {
    if (desk.matches) { pad.removeAttribute("role"); pad.removeAttribute("aria-modal"); }
    else { pad.setAttribute("role", "dialog"); pad.setAttribute("aria-modal", "true"); }
    requestAnimationFrame(sizeCanvas);
  }
  function openPad() { pad.hidden = false; requestAnimationFrame(sizeCanvas); requestAnimationFrame(placeQ); stopListening(false); }
  function closePad() { pad.hidden = true; }
  $("openPad").addEventListener("click", openPad);
  $("padClose").addEventListener("click", closePad);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !pad.hidden && !desk.matches) closePad();
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && padVisible() && document.activeElement !== input) {
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
    }
  });
  window.addEventListener("resize", function () { if (padVisible()) sizeCanvas(); });
  if (desk.addEventListener) desk.addEventListener("change", syncPadMode);
  syncPadMode();

  // ------------------------------------------------- the glass question panel
  // Pointer events cover finger, mouse and pen alike. Position is kept as a
  // fraction of the stage, so it survives rotation, and is remembered for the
  // rest of this interview. A tap on the bar (no drag) collapses or expands.
  var padQ = $("padQ"), padQBar = $("padQBar"), padQMin = $("padQMin");
  var stage = padQ ? padQ.parentNode : null;
  var Q_KEY = "padQ:" + location.pathname;
  var Q_BOTTOM = 76;                     // keep clear of the chalk toolbar
  var qPos = null;
  try { qPos = JSON.parse(sessionStorage.getItem(Q_KEY) || "null"); } catch (e) { qPos = null; }

  function qBounds() {
    return { maxX: Math.max(8, stage.clientWidth - padQ.offsetWidth - 8),
             maxY: Math.max(8, stage.clientHeight - padQ.offsetHeight - Q_BOTTOM) };
  }
  function saveQ() { try { sessionStorage.setItem(Q_KEY, JSON.stringify(qPos)); } catch (e) {} }
  function placeQ() {
    if (!padQ || !stage.clientWidth) return;
    var b = qBounds();
    var fx = qPos ? Math.min(1, Math.max(0, qPos.x)) : 0;
    var fy = qPos ? Math.min(1, Math.max(0, qPos.y)) : 0;
    padQ.style.left = Math.round(8 + fx * (b.maxX - 8)) + "px";
    padQ.style.top = Math.round(8 + fy * (b.maxY - 8)) + "px";
  }
  function setQMin(min) {
    padQ.classList.toggle("is-min", min);
    padQMin.setAttribute("aria-expanded", String(!min));
    padQMin.setAttribute("aria-label", min ? "Show the question" : "Hide the question");
    // Keep the panel where it is (top-left stays put), only pulling it back
    // inside the stage if expanding would push it past an edge.
    requestAnimationFrame(function () { clampQ(min); });
  }
  function clampQ(min) {
    if (!stage.clientWidth) return;
    var b = qBounds();
    var x = Math.min(b.maxX, Math.max(8, padQ.offsetLeft));
    var y = Math.min(b.maxY, Math.max(8, padQ.offsetTop));
    padQ.style.left = x + "px";
    padQ.style.top = y + "px";
    qPos = { x: b.maxX > 8 ? (x - 8) / (b.maxX - 8) : 0, y: b.maxY > 8 ? (y - 8) / (b.maxY - 8) : 0,
             min: min };
    saveQ();
  }
  if (padQ) {
    if (qPos && qPos.min) setQMin(true);
    padQMin.addEventListener("click", function (e) {
      e.stopPropagation();
      setQMin(!padQ.classList.contains("is-min"));
    });
    var drag = null;
    padQBar.addEventListener("pointerdown", function (e) {
      if (e.target.closest && e.target.closest("button")) return;
      drag = { id: e.pointerId, dx: e.clientX - padQ.offsetLeft, dy: e.clientY - padQ.offsetTop,
               sx: e.clientX, sy: e.clientY, moved: false };
      padQBar.setPointerCapture(e.pointerId);
      padQ.classList.add("is-dragging");
      e.preventDefault();
    });
    padQBar.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (!drag.moved && Math.abs(e.clientX - drag.sx) + Math.abs(e.clientY - drag.sy) < 6) return;
      drag.moved = true;
      var b = qBounds();
      var x = Math.min(b.maxX, Math.max(8, e.clientX - drag.dx));
      var y = Math.min(b.maxY, Math.max(8, e.clientY - drag.dy));
      padQ.style.left = x + "px";
      padQ.style.top = y + "px";
      qPos = { x: b.maxX > 8 ? (x - 8) / (b.maxX - 8) : 0, y: b.maxY > 8 ? (y - 8) / (b.maxY - 8) : 0,
               min: padQ.classList.contains("is-min") };
    });
    function endDrag(e) {
      if (!drag || e.pointerId !== drag.id) return;
      var tapped = !drag.moved;
      drag = null;
      padQ.classList.remove("is-dragging");
      if (tapped) { setQMin(!padQ.classList.contains("is-min")); return; }
      saveQ();
    }
    padQBar.addEventListener("pointerup", endDrag);
    padQBar.addEventListener("pointercancel", endDrag);
    // See-through while writing, so ink under the panel stays visible.
    canvas.addEventListener("pointerdown", function () { padQ.classList.add("is-faded"); });
    ["pointerup", "pointercancel", "pointerleave"].forEach(function (t) {
      canvas.addEventListener(t, function () { padQ.classList.remove("is-faded"); });
    });
    window.addEventListener("resize", function () { if (!pad.hidden) placeQ(); });
  }

  document.querySelectorAll(".tool[data-tool]").forEach(function (b) {
    b.addEventListener("click", function () {
      tool = b.dataset.tool;
      document.querySelectorAll(".tool[data-tool]").forEach(function (o) {
        o.classList.toggle("active", o === b);
        o.setAttribute("aria-pressed", String(o === b));
      });
    });
  });
  document.querySelectorAll(".tool[data-size]").forEach(function (b) {
    b.addEventListener("click", function () {
      size = parseFloat(b.dataset.size);
      document.querySelectorAll(".tool[data-size]").forEach(function (o) {
        o.setAttribute("aria-pressed", String(o === b));
      });
    });
  });
  function undo() { if (strokes.length) { undone.push(strokes.pop()); redraw(); } }
  function redo() { if (undone.length) { strokes.push(undone.pop()); redraw(); } }
  $("padUndo").addEventListener("click", undo);
  $("padRedo").addEventListener("click", redo);
  $("padClear").addEventListener("click", function () {
    if (!strokes.length) return;
    // Clearing is undoable: it is recorded as one stroke-set swap.
    undone = strokes.slice().reverse();
    strokes = [];
    redraw();
    toast("Board cleared. Undo brings it back.");
  });

  function pos(e) {
    var r = canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top, p: e.pressure || 0.5 };
  }
  canvas.addEventListener("pointerdown", function (e) {
    canvas.setPointerCapture(e.pointerId);
    current = { tool: tool, size: size, seed: Math.floor(Math.random() * 2147483646) + 1, pts: [pos(e)] };
    undone = [];
    drawStroke(current);
    $("padEmpty").hidden = true;
  });
  canvas.addEventListener("pointermove", function (e) {
    if (!current) return;
    var p = pos(e), prev = current.pts[current.pts.length - 1];
    current.pts.push(p);
    drawSegment(current, prev, p, rand(current.seed + current.pts.length));
  });
  ["pointerup", "pointercancel"].forEach(function (t) {
    canvas.addEventListener(t, function () {
      if (!current) return;
      strokes.push(current);
      current = null;
      redraw();
    });
  });

  function exportPad() {
    var scale = Math.min(1, 1100 / canvas.width);
    var out = document.createElement("canvas");
    out.width = Math.round(canvas.width * scale);
    out.height = Math.round(canvas.height * scale);
    var o = out.getContext("2d");
    o.fillStyle = "#151515";
    o.fillRect(0, 0, out.width, out.height);
    o.drawImage(canvas, 0, 0, out.width, out.height);
    var q = 0.72, url = out.toDataURL("image/jpeg", q);
    while (url.length > 1100000 && q > 0.3) { q -= 0.12; url = out.toDataURL("image/jpeg", q); }
    return url;
  }
  function setAttachment(url) { attachedImage = url; $("attachImg").src = url; $("attach").hidden = false; }
  function clearAttachment() { attachedImage = null; $("attach").hidden = true; }
  $("attachRemove").addEventListener("click", clearAttachment);
  $("padShow").addEventListener("click", function () {
    if (!hasInk()) { toast("Draw something first."); return; }
    setAttachment(exportPad());
    if (!desk.matches) closePad();
    toast("Attached. Explain it, then send.");
    input.focus();
  });

  // ------------------------------------------------------------ finishing
  function finish() {
    var btns = [$("finishBtn"), $("reportBtn")];
    btns.forEach(function (b) { b.disabled = true; });
    $("reportBtn").textContent = "Writing your report…";
    $("finishBtn").textContent = "Writing…";
    stopSpeaking();
    fetch("/interview/api/" + encodeURIComponent(iid) + "/finish", { method: "POST" })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok) throw new Error(res.j.error || "The report didn't generate. Try again.");
        window.location.href = res.j.url;
      })
      .catch(function (err) {
        toast(err.message, 4500);
        btns.forEach(function (b) { b.disabled = false; });
        $("reportBtn").textContent = "Get my report";
        $("finishBtn").textContent = "Finish";
      });
  }
  $("reportBtn").addEventListener("click", finish);
  $("finishBtn").addEventListener("click", function () {
    if (live && !window.confirm("End the interview now and get your report?")) return;
    stopListening(false);
    finish();
  });

  // ------------------------------------------------------------ start
  updateTurns();
  scrollDown();
  if (!live) { dock.hidden = true; ended.hidden = false; }
})();
