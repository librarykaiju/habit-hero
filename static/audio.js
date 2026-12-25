// Game music and sound effects, shared by every pet game.
// Web Audio (not <audio>) because iPhones ignore an <audio> element's volume.
// Nothing loads or plays until a game calls start() from a tap, since phones
// only allow sound after the person touches the page. The phone's silent
// switch mutes it too.
(function () {
  const HH = (window.HH = window.HH || {});
  const MUSIC_URL = "audio/peaceful-times-loop.mp3";
  const MUSIC_VOL = 0.32;
  const SFX_VOL = 0.5;
  const KEYS = { music: "habit_hero_game_music", sounds: "habit_hero_game_sounds" };

  let ctx = null, master = null, musicGain = null, sfxGain = null;
  let buffer = null, loading = null, source = null, wantMusic = false;

  const isOn = (kind) => localStorage.getItem(KEYS[kind]) !== "off";

  function ensureCtx() {
    if (ctx) return ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    master = ctx.createGain(); master.connect(ctx.destination);
    musicGain = ctx.createGain(); musicGain.gain.value = 0; musicGain.connect(master);
    sfxGain = ctx.createGain(); sfxGain.gain.value = SFX_VOL; sfxGain.connect(master);
    return ctx;
  }

  function loadMusic() {
    if (buffer) return Promise.resolve(buffer);
    if (loading) return loading;
    loading = fetch(MUSIC_URL)
      .then((r) => r.arrayBuffer())
      .then((data) => new Promise((ok, bad) => ctx.decodeAudioData(data, ok, bad)))
      .then((b) => { buffer = b; return b; })
      .catch(() => { loading = null; return null; });
    return loading;
  }

  function fadeTo(gain, value, secs) {
    const t = ctx.currentTime;
    gain.gain.cancelScheduledValues(t);
    gain.gain.setValueAtTime(gain.gain.value, t);
    gain.gain.linearRampToValueAtTime(value, t + secs);
  }

  function startMusic() {
    if (!ctx || !isOn("music")) return;
    wantMusic = true;
    if (source) { fadeTo(musicGain, MUSIC_VOL, 0.4); return; }
    loadMusic().then((b) => {
      if (!b || !wantMusic || source || !isOn("music")) return;
      source = ctx.createBufferSource();
      source.buffer = b;
      source.loop = true;
      source.connect(musicGain);
      source.start();
      fadeTo(musicGain, MUSIC_VOL, 1.2);
    });
  }

  function stopMusic(fade) {
    wantMusic = false;
    if (!source || !ctx) return;
    const s = source;
    source = null;
    fadeTo(musicGain, 0, fade ? 0.6 : 0.05);
    try { s.stop(ctx.currentTime + (fade ? 0.65 : 0.06)); } catch (e) { /* already stopped */ }
  }

  // Tiny synthesized blips: no sound files to load or license.
  function tone(freq, at, dur, type, vol) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type || "square";
    o.frequency.setValueAtTime(freq, at);
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(vol || 0.25, at + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    o.connect(g); g.connect(sfxGain);
    o.start(at); o.stop(at + dur + 0.02);
  }
  const SFX = {
    start: (t) => { tone(523, t, 0.08); tone(784, t + 0.08, 0.12); },
    eat: (t) => { tone(880, t, 0.05, "square", 0.18); tone(1319, t + 0.05, 0.07, "square", 0.16); },
    goal: (t) => { [523, 659, 784, 1047].forEach((f, i) => tone(f, t + i * 0.09, 0.14, "square", 0.2)); },
    bump: (t) => { tone(330, t, 0.12, "triangle", 0.3); tone(220, t + 0.1, 0.18, "triangle", 0.3); tone(147, t + 0.26, 0.3, "triangle", 0.28); },
  };

  HH.gameAudio = {
    isOn,
    // A game's own effects: addSounds((tone) => ({ hop: (t) => tone(660, t, 0.05) }))
    addSounds(make) { Object.assign(SFX, make(tone)); },
    // Call from a tap (Start): unlocks sound on phones and starts the music.
    start() {
      if (!ensureCtx()) return;
      if (ctx.state === "suspended") ctx.resume();
      startMusic();
    },
    pause() { if (ctx && source) fadeTo(musicGain, 0, 0.3); },
    resume() {
      if (!ctx) return;
      if (ctx.state === "suspended") ctx.resume();
      if (isOn("music")) { if (source) fadeTo(musicGain, MUSIC_VOL, 0.4); else startMusic(); }
    },
    stop() { stopMusic(true); },
    play(name) {
      if (!ctx || !isOn("sounds") || !SFX[name]) return;
      if (ctx.state === "suspended") ctx.resume();
      SFX[name](ctx.currentTime + 0.01);
    },
    // Flip a switch; returns the new state. "playing" says a round is under way.
    toggle(kind, playing) {
      const on = !isOn(kind);
      localStorage.setItem(KEYS[kind], on ? "on" : "off");
      if (kind === "music") {
        if (!on) stopMusic(true);
        else if (playing) { ensureCtx(); if (ctx.state === "suspended") ctx.resume(); startMusic(); }
      }
      return on;
    },
  };

  // Leaving the app or switching tabs: go quiet right away.
  document.addEventListener("visibilitychange", () => {
    if (!ctx) return;
    if (document.hidden) ctx.suspend();
  });
})();
