// Castle crossing, a frogger-style pet game (id road_crossing in games.py). The pet hops
// from the forest up to a royal bed: past enchanted coaches and hay wagons, over the moat
// on flying carpets, and through the castle past baby dragons and wisps. A bump or a dip
// sends it back to the start; the third one ends the round. Score = beds reached.
// games.js runs the rounds and gameframe.js the screen; this file has the art and rules.
//
// Rows are counted from the bottom (0) to the bed (10). A lane's x positions and speeds are
// in squares, so the game plays the same at every size: only the board gets wider, from 9
// to 15 squares.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const T = 16, ROWS = 11, TRIES = 3;
  const HOP = 0.12;            // seconds a hop takes
  const FASTER = 0.1, TOP_SPEED = 2; // each bed adds a tenth, up to twice the first speed

  // ---- art: shapes on a 16 px tile grid; ink() adds the one-pixel outline
  function spr(w,h,paint,ink=true){
    const c=document.createElement("canvas");c.width=w;c.height=h;const g=Array.from({length:h},()=>Array(w).fill(null));
    const P=(x,y,W,H,col)=>{for(let j=y;j<y+H;j++)for(let i=x;i<x+W;i++)if(g[j]&&i>=0&&i<w)g[j][i]=col};
    const E=(cx,cy,rx,ry,col)=>{for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(((i+.5-cx)/rx)**2+((j+.5-cy)/ry)**2<=1)g[j][i]=col};
    paint(P,E);const x=c.getContext("2d"),at=(i,j)=>g[j]&&g[j][i];
    for(let j=0;j<h;j++)for(let i=0;i<w;i++){const v=g[j][i]||(ink&&(at(i-1,j)||at(i+1,j)||at(i,j-1)||at(i,j+1))?INK:null);if(v){x.fillStyle=v;x.fillRect(i,j,1,1)}}
    return c}
  const mix = HH.mix, li=(c,t=.45)=>mix(c,"#ffffff",t),dk=(c,t=.3)=>mix(c,INK,t);
  const coach=c=>spr(16,16,(P,E)=>{ // an enchanted coach, faces right
    E(8,7,6.4,5.2,c);P(1,10,14,6,null);E(6.5,4.6,3.4,1.8,li(c));P(5,1,6,1,"#f9c076");P(7,0,2,1,"#fff3a8");
    P(3,5,3,3,"#fff3c4");P(3,5,1,1,"#fff");P(10,5,3,3,"#fff3c4");P(10,5,1,1,"#fff");P(7,4,2,6,dk(c,.18));P(8,7,1,1,"#fff3a8");
    P(1,9,14,2,"#f9c076");P(1,10,14,1,"#c98b45");P(14,6,1,3,"#fff3a8");
    for(const x of[4,12]){E(x,12.5,2.9,2.9,"#c98b45");E(x,12.5,1.6,1.6,"#7d4f27");P(x-1,12,2,1,"#fff3a8")}});
  const hay=c=>spr(32,16,(P,E)=>{
    E(16,8,12.5,6.6,"#f7d56b");E(13,5,7,2.6,"#fdeba6");for(const[x,y]of[[8,6],[20,5],[24,7],[14,3],[17,7]])P(x,y,3,1,"#d6a63f");
    P(0,12,32,4,null);P(2,8,28,4,"#a9713d");P(2,8,28,1,"#cf9559");for(const x of[8,15,22])P(x,9,1,3,"#7d4f27");P(13,9,6,3,c);P(13,9,6,1,li(c));
    for(const x of[5,20]){E(x+3.5,12,3.6,3.2,INK);E(x+3.5,12,2.4,2.1,"#cf9559");P(x+3,11,1,2,"#7d4f27")}});
  const dragon=c=>spr(32,16,(P,E)=>{ // a baby dragon out for a walk, faces right
    P(1,8,3,2,c);P(3,9,4,2,c);P(5,10,4,2,c);P(1,7,2,1,"#f9c076");
    E(14,9.5,7.5,4.4,c);E(13,7.6,5,1.6,li(c));E(15,12,6,1.8,"#fdeba6");
    P(19,5,5,6,c);E(25,5.4,5,3.9,c);E(24,3.6,3,1.3,li(c));P(27,6,4,3,c);P(29,6,1,1,INK);P(24,4,2,3,INK);P(24,4,1,1,"#fff");P(27,8,4,1,dk(c));P(22,7,2,1,"#f9769b");
    P(21,1,1,2,"#fdeba6");P(25,1,1,1,"#fdeba6");for(const x of[7,11])P(x,4,2,2,"#f9c076");
    P(12,2,2,6,"#f9c076");P(14,3,2,5,"#f9c076");P(16,4,2,4,"#fdeba6");P(18,5,1,2,"#fdeba6");
    for(const x of[9,17]){P(x,12,4,3,dk(c,.18));P(x+3,14,1,1,"#fff")}});
  const wisp=spr(16,16,(P,E)=>{
    E(8,9.4,5.6,5.4,"#76d4f9");P(6,3,4,3,"#76d4f9");P(8,1,2,3,"#76d4f9");P(3,5,2,3,"#76d4f9");P(11,4,2,3,"#76d4f9");
    E(8,10,4,3.8,"#c9f1ff");E(8,11,2.4,2.2,"#fff");P(5,8,2,3,INK);P(9,8,2,3,INK);P(5,8,1,1,"#fff");P(9,8,1,1,"#fff");P(7,12,2,1,"#f9769b")});
  const carpet=c=>spr(32,16,(P,E)=>{ // flying carpet with a gold border and tassels
    P(3,3,26,9,"#f9c076");P(4,4,24,7,c);P(4,4,24,1,li(c,.3));P(3,11,26,1,"#c98b45");
    for(let y=3;y<12;y+=2){P(1,y,2,1,"#fff3a8");P(29,y,2,1,"#fff3a8")}
    P(14,5,4,5,"#fff3a8");P(13,6,6,3,"#fff3a8");P(15,6,2,3,dk(c,.15));
    for(const x of[7,23]){P(x,6,2,3,"#f9c076");P(x-1,7,4,1,"#f9c076")}
    P(5,13,8,1,"#fffcf6");P(19,13,8,1,"#fffcf6")});
  const bed=spr(48,22,(P,E)=>{ // a royal bed; rows 14 and down are the blanket, drawn over the pet
    E(24,8,19,6.6,"#f9c076");E(24,8.6,17,5.4,"#8a63d2");E(17,5.4,8,1.8,"#b494ee");P(5,8,38,8,"#8a63d2");
    E(24,11,11,4,"#fffcf6");P(14,12,20,2,"#e6e0f2");
    P(5,14,38,6,"#e0506f");P(5,14,38,2,"#fffcf6");P(5,19,38,1,"#a93350");for(const x of[9,17,29,37]){P(x,17,2,1,"#fff3a8")}P(22,17,4,2,"#f9c076");P(22,16,1,1,"#f9c076");P(25,16,1,1,"#f9c076");
    for(const x of[2,42]){P(x,5,4,15,"#f9c076");P(x,5,1,15,"#fff3a8");P(x+3,5,1,15,"#c98b45");P(x,2,4,3,"#fff3a8");P(x+1,1,2,1,"#fff3a8")}});
  const speck=(P,l,c)=>{for(const[x,y,w]of l)P(x,y,w,1,c)};
  const grass=n=>spr(16,16,P=>{P(0,0,16,16,"#aee59b");speck(P,n?[[3,4,2],[11,10,2]]:[[9,3,2],[2,12,2]],"#c6efb4");speck(P,n?[[10,3,1],[9,4,1],[11,4,1],[4,12,1],[3,13,1],[5,13,1]]:[[4,6,1],[3,7,1],[5,7,1],[12,12,1],[11,13,1],[13,13,1]],"#84cc7c")},false);
  const flowers=n=>spr(16,16,P=>{P(0,0,16,16,"#8fd488");P(0,0,16,1,"#5fae62");P(0,15,16,1,"#5fae62");const f=(x,y,c)=>{P(x,y+1,3,1,c);P(x+1,y,1,3,c);P(x+1,y+1,1,1,"#fff3a8")};if(n){f(2,3,"#fff");f(10,8,"#f9769b")}else{f(9,3,"#f9b3dc");f(3,9,"#fff")}speck(P,[[n?7:14,12,1],[n?6:1,5,1],[n?14:7,4,1]],"#6cbf6b")},false);
  const dirt=n=>spr(16,16,(P,E)=>{P(0,0,16,16,"#dcb98a");P(0,n?0:14,16,2,"#a98253");speck(P,[[2,4,3],[10,7,3],[5,11,2]],"#c9a273");speck(P,[[12,3,2],[1,8,2]],"#ecd2ab");P(n?12:6,n?11:4,2,2,"#b9ad9c");P(n?12:6,n?11:4,2,1,"#d6ccbd")},false);
  const moat=n=>spr(16,16,P=>{P(0,0,16,16,"#4f7fe0");speck(P,n?[[2,3,5],[9,10,5]]:[[8,4,5],[1,12,5]],"#76a8f5");speck(P,n?[[4,4,4]]:[[10,5,4]],"#3f6bc8");P(n?12:4,n?5:8,1,1,"#fff");P(n?5:13,13,1,1,"#cfe6ff")},false);
  const royal=n=>spr(16,16,P=>{P(0,0,16,16,"#c94a6b");P(0,0,16,1,"#7d2741");P(0,15,16,1,"#7d2741");P(0,1,16,2,"#f9c076");P(0,13,16,2,"#f9c076");P(7,6,2,4,"#e27a93");P(6,7,4,2,"#e27a93")},false);
  const flag=n=>spr(16,16,P=>{P(0,0,16,16,n?"#d5d1e4":"#c6c1d9");P(0,0,16,1,n?"#e6e3f0":"#d8d4e6");P(0,0,1,16,n?"#e6e3f0":"#d8d4e6");P(0,15,16,1,"#aaa4c2");P(15,0,1,16,"#aaa4c2");speck(P,n?[[4,6,3],[10,11,2]]:[[8,5,3],[3,10,2]],"#b6b0cc")},false);
  const wall=spr(16,16,P=>{P(0,0,16,16,"#8f88ad");for(const y of[7,15])P(0,y,16,1,"#6f688f");P(0,0,16,1,"#a49ec0");P(0,8,16,1,"#a49ec0");P(5,0,1,7,"#6f688f");P(13,8,1,7,"#6f688f");P(8,3,3,1,"#7f789f")},false);
  const trees=spr(16,16,(P,E)=>{P(0,0,16,16,"#2f7a48");E(5,5,5,4.5,"#4c9f5b");E(4,3.6,2.6,1.8,"#7cc877");E(12.5,12,4.6,4,"#4c9f5b");E(11.6,10.6,2.4,1.6,"#7cc877");E(2,14,2.6,2.2,"#3d8c51")},false);
  const pane=spr(20,30,(P,E)=>{E(10,10,8.5,8.5,"#d5d1e4");P(2,10,17,17,"#d5d1e4");E(10,10,6.5,6.5,"#2f3a78");P(4,10,13,15,"#2f3a78");E(12.5,9,2.8,2.8,"#fff3a8");E(11.4,8,2.2,2.2,"#2f3a78");P(6,15,1,1,"#fff");P(13,18,1,1,"#fff");P(8,21,1,1,"#fff");P(10,4,1,21,"#d5d1e4");P(1,26,18,2,"#aaa4c2")});
  const banner=spr(14,22,P=>{P(1,1,12,2,"#f9c076");P(2,3,10,14,"#8a63d2");P(2,3,2,14,"#b494ee");P(2,17,3,2,"#8a63d2");P(9,17,3,2,"#8a63d2");P(2,19,1,1,"#8a63d2");P(11,19,1,1,"#8a63d2");P(5,8,4,4,"#fff3a8");P(6,7,2,6,"#fff3a8");P(4,9,6,2,"#fff3a8")});
  const torch=spr(10,20,(P,E)=>{E(5,5.5,3.2,4,"#f99176");P(4,1,2,3,"#f99176");E(5,6.4,1.9,2.6,"#fff3a8");P(2,9,6,2,"#6f688f");P(4,11,2,7,"#a9713d");P(4,11,1,7,"#cf9559")});
  const mat=spr(48,16,(P,E)=>{E(24,8.4,21,5.8,"#8fd488");E(24,8.4,17,4,"#c6efb4");
    for(const[x,y,c]of[[3,5,"#e0506f"],[12,1,"#8a63d2"],[32,1,"#e0506f"],[41,5,"#8a63d2"],[9,10,"#e0506f"],[35,10,"#8a63d2"]]){P(x,y,5,2,c);P(x+1,y,1,1,"#fff");P(x+3,y+1,1,1,"#fff");P(x+1,y+2,3,2,"#fffcf6")}});
  const star=spr(7,7,P=>{P(3,1,1,5,"#fff3a8");P(1,3,5,1,"#fff3a8");P(2,2,3,3,"#f9c076")});

  const C=["#f976c4","#76d4f9","#b494ee","#f99176"].map(coach),
   H=["#e0506f","#7692f9"].map(hay),D=["#f99176","#b494ee"].map(dragon),
   Q=["#8a63d2","#e0506f","#2fa39a"].map(carpet);
  const LANES=[{f:"grass"},{f:"road0",v:1.3,w:1,every:4,art:C},{f:"road1",v:-1.8,w:1,every:4.5,art:C},{f:"grass",v:1,w:2,every:5.5,art:H},
   {f:"flowers"},{f:"moat",v:.8,w:2,every:3.5,art:Q,ride:1},{f:"moat",v:-1,w:2,every:3.8,art:Q,ride:1},{f:"royal"},
   {f:"stone",v:-1.3,w:2,every:6,art:D},{f:"stone",v:2.2,w:1,every:6,art:[wisp]},{f:"stone"}];
  const FLOOR={grass:[grass(0),grass(1)],road0:[dirt(0),dirt(0)],road1:[dirt(1),dirt(1)],moat:[moat(0),moat(1)],royal:[royal(0),royal(1)],flowers:[flowers(0),flowers(1)],stone:[flag(0),flag(1)]};

  // Pieces the other games' castles use too (paddle.js).
  HH.gameArt = { spr, img, flag, royal, wall, banner, torch, star };

  // The picker's little castle.
  const icon = spr(16, 16, (P) => {
    P(2, 5, 3, 9, "#b6b0cc"); P(11, 5, 3, 9, "#b6b0cc"); P(5, 8, 6, 6, "#d5d1e4");
    P(1, 4, 5, 2, "#d5d1e4"); P(10, 4, 5, 2, "#d5d1e4"); P(3, 1, 3, 2, "#e0506f"); P(12, 1, 3, 2, "#e0506f"); P(3, 1, 1, 3, INK); P(12, 1, 1, 3, INK);
    P(6, 7, 1, 1, "#d5d1e4"); P(9, 7, 1, 1, "#d5d1e4"); P(7, 10, 2, 4, "#7d4f27"); P(3, 7, 1, 2, INK); P(12, 7, 1, 2, INK);
  });

  // ---------------------------------------------------------------- the board

  const speed = (G) => Math.min(TOP_SPEED, 1 + FASTER * G.score);
  const mid = (G) => (G.cols - 1) / 2;
  const rowY = (G, r) => G.oy + (ROWS - 1 - r) * G.cell;
  const bedY = (G) => rowY(G, ROWS - 1) - 6 * G.px;

  function img(G, c, i, x, y, flip) {
    const snap = (v) => Math.round(v * G.dpr) / G.dpr, w = i.width * G.px, h = i.height * G.px;
    if (!flip) { c.drawImage(i, snap(x), snap(y), w, h); return; }
    c.save();
    c.translate(snap(x) + w, snap(y));
    c.scale(-1, 1);
    c.drawImage(i, 0, 0, w, h);
    c.restore();
  }

  // Things in a lane go round a loop longer than the board, so nothing pops in or out.
  function setLanes(G) {
    G.lanes = LANES.map((l) => {
      if (!l.v) return null;
      const n = Math.ceil((G.cols + l.w + 1) / l.every), from = Math.random() * l.every;
      const at = Array.from({ length: n }, (_, i) => ({ x: from + i * l.every + (l.ride ? 0 : Math.random() * 0.8), art: l.art[i % l.art.length] }));
      return { ...l, len: n * l.every, at };
    });
  }

  function home(G) {
    const x = mid(G);
    G.p = { x, fromX: x, r: 0, fromR: 0, t: -1 }; // t: seconds into a hop, -1 when standing
    G.next = null;
  }

  function reset(G) {
    G.tries = TRIES;
    G.hold = null; // a short stop after a bump, a dip or a bed: { kind, t, len }
    G.lanes = null;
    layout(G);
    home(G);
    draw(G);
  }

  function layout(G) {
    const { width, height, dpr } = G.frame.size(), c = G.frame.canvas, was = G.cols;
    G.dpr = dpr;
    G.px = Math.max(1, Math.floor(Math.min(width / 9, height / (ROWS + 0.5)) / T * dpr)) / dpr;
    G.cell = G.px * T;
    let cols = Math.min(15, Math.floor(width / G.cell + 0.01));
    cols -= 1 - cols % 2; // odd, so the bed sits in the middle
    G.cols = Math.max(9, cols);
    c.width = Math.round(width * dpr);
    c.height = Math.round(height * dpr);
    c.style.width = width + "px";
    c.style.height = height + "px";
    G.ox = Math.round((width - G.cols * G.cell) / 2 * dpr) / dpr;
    G.oy = Math.round((height - ROWS * G.cell) * dpr) / dpr;
    if (!G.lanes || was !== G.cols) { setLanes(G); home(G); }
    paintBoard(G, width, height);
    G.pets = {};
    for (const mood of ["happy", "napping"]) G.pets[mood] = HH.bakePet(G.petImgs[mood] || G.petImgs.happy, G.px, dpr);
    draw(G);
  }

  function paintBoard(G, W, H) {
    const { cell, px, ox, oy, cols } = G, right = ox + cols * cell;
    G.bg = document.createElement("canvas");
    G.bg.width = G.frame.canvas.width;
    G.bg.height = G.frame.canvas.height;
    const c = G.bg.getContext("2d");
    c.setTransform(G.dpr, 0, 0, G.dpr, 0, 0);
    c.imageSmoothingEnabled = false;
    // the castle wall above the path, with torches and banners where there is room
    for (let y = oy - cell; y > -cell; y -= cell) for (let x = ox - Math.ceil(ox / cell) * cell; x < W; x += cell) img(G, c, wall, x, y);
    if (oy >= 1.5 * cell) {
      const m = ox + cols * cell / 2, y = (oy - 22 * px) / 2 - 2 * px, tall = oy >= 2.4 * cell;
      for (const k of [-1, 1]) {
        img(G, c, torch, m + k * 2.4 * cell - 5 * px, y + px);
        if (tall) img(G, c, pane, m + k * 3.7 * cell - 10 * px, (oy - 34 * px) / 2);
        else img(G, c, banner, m + k * 3.7 * cell - 7 * px, y);
        if (cols > 11) img(G, c, banner, m + k * 5.6 * cell - 7 * px, y);
      }
    }
    c.fillStyle = "#d5d1e4"; c.fillRect(0, oy - 4 * px, W, 4 * px);
    c.fillStyle = "#6f688f"; c.fillRect(0, oy - px, W, px);
    LANES.forEach((l, r) => { for (let x = 0; x < cols; x++) img(G, c, FLOOR[l.f][(x + r) % 2], ox + x * cell, rowY(G, r)); });
    c.fillStyle = "rgb(35 33 54 / .16)";
    for (const r of [4, 7]) c.fillRect(ox, rowY(G, r) + cell, cols * cell, 2 * px);
    img(G, c, mat, ox + (mid(G) - 1) * cell, rowY(G, 0));
    c.fillStyle = "rgb(35 33 54 / .12)"; c.fillRect(ox, oy, cols * cell, 2 * px);
    // either side: castle wall by the castle, trees by the forest
    for (let r = 0; r < ROWS; r++) {
      const tile = r > 6 ? wall : trees, y = rowY(G, r);
      for (let x = ox - cell; x > -cell; x -= cell) img(G, c, tile, x, y);
      for (let x = right; x < W; x += cell) img(G, c, tile, x, y);
    }
    if (ox >= px) for (const [y, h, color] of [[oy, 4 * cell, "#55507a"], [oy + 4 * cell, H, "#245f3a"]]) {
      c.fillStyle = color;
      c.fillRect(ox - px * 2, y, px * 2, h);
      c.fillRect(right, y, px * 2, h);
    }
  }

  // ---------------------------------------------------------------- drawing

  function where(p) {
    const part = p.t < 0 ? 1 : p.t / HOP;
    return { x: p.fromX + (p.x - p.fromX) * part, r: p.fromR + (p.r - p.fromR) * part, part };
  }

  function draw(G) {
    if (!G.bg || !G.p) return;
    const { ctx, px, cell, ox, dpr, hold } = G, left = ox + (mid(G) - 1) * cell;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(G.bg, 0, 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.save();
    ctx.beginPath();
    ctx.rect(ox, 0, G.cols * cell, G.frame.canvas.height);
    ctx.clip();
    img(G, ctx, bed, left, bedY(G));
    G.lanes.forEach((l, r) => { if (l) for (const m of l.at) img(G, ctx, m.art, ox + m.x * cell, rowY(G, r), l.v < 0 && !l.ride); });
    const at = where(G.p), x = ox + at.x * cell, y = rowY(G, at.r) - 2 * px;
    if (hold && hold.kind === "splash") drawSplash(G, x, y);
    else if (hold && hold.kind === "bed") drawAsleep(G, x, left);
    else {
      ctx.fillStyle = "rgb(35 33 54 / .22)";
      ctx.fillRect(x + 3 * px, y + 16 * px, 10 * px, 2 * px);
      const hop = Math.sin(at.part * Math.PI) * 5 * px;
      if (hold) drawBump(G, x, y);
      else drawPet(G, "happy", x, y - hop);
    }
    ctx.restore();
  }

  function drawPet(G, mood, x, y, height) {
    if (G.pets[mood]) G.ctx.drawImage(G.pets[mood], x, y, 16 * G.px, height || 18 * G.px);
  }

  function drawBump(G, x, y) {
    const { px, cell, hold } = G;
    const shake = Math.round(Math.sin(hold.t * 40) * Math.max(0, 1 - hold.t * 2.5) * 2) * px;
    drawPet(G, "napping", x + shake, y);
    for (let i = 0; i < 3; i++) {
      const a = hold.t * 5 + i * 2.1;
      img(G, G.ctx, star, x + cell / 2 + Math.cos(a) * 8 * px - 3.5 * px, y + Math.sin(a) * 3 * px - 5 * px);
    }
  }

  function drawSplash(G, x, y) {
    const { ctx, px, cell, hold } = G, k = hold.t / hold.len;
    if (k < 0.35) drawPet(G, "happy", x, y + k * 10 * px, 18 * px * (1 - k));
    for (let i = 0; i < 9; i++) {
      const a = i * 2.4, far = (0.2 + k) * cell * 0.9, size = (i % 3 + 2) * px;
      ctx.fillStyle = i % 2 ? "#fff" : "#a8ccff";
      ctx.fillRect(x + cell / 2 + Math.cos(a) * far - size / 2, y + 2 * px + cell * 0.6 + Math.sin(a) * far * 0.6 - k * cell * 0.5 - size / 2, size, size);
    }
  }

  function drawAsleep(G, x, left) {
    const { ctx, px, hold } = G, y = bedY(G);
    drawPet(G, "napping", x, y + px);
    ctx.drawImage(bed, 0, 14, 48, 8, left, y + 14 * px, 48 * px, 8 * px); // the blanket goes over the pet
    ctx.font = `700 ${8 * px}px "Space Mono", monospace`;
    ctx.fillStyle = INK;
    for (let i = 0; i <= Math.min(2, Math.floor(hold.t / 0.28)); i++) ctx.fillText("z", x + (34 + i * 5) * px, y + (17 - i * 4) * px);
  }

  // ---------------------------------------------------------------- rules

  // One press is one hop. A press during a hop waits for it to land.
  function hop(G, dir) {
    if (G.hold) return;
    const p = G.p;
    if (p.t >= 0) { G.next = dir; return; }
    const r = p.r + (dir === "up" ? 1 : dir === "down" ? -1 : 0);
    if (r < 0 || r >= ROWS) return;
    let x = p.x + (dir === "left" ? -1 : dir === "right" ? 1 : 0);
    // Off the carpets, the pet lines up with the floor squares again.
    if (!LANES[r].ride) x = Math.max(0, Math.min(G.cols - 1, Math.round(x)));
    if (x === p.x && r === p.r) return;
    G.p = { x, fromX: p.x, r, fromR: p.r, t: 0 };
    sound("hop");
  }

  const sound = (name) => { if (HH.gameAudio) HH.gameAudio.play(name); };
  function stop(G, kind, len) {
    G.hold = { kind, t: 0, len };
    G.next = null;
    sound(kind);
  }
  function lose(G, kind) {
    G.tries -= 1;
    G.hud();
    stop(G, kind, 0.9);
  }

  function tick(G, ms) {
    for (let left = ms / 1000; left > 0 && G.state === "running"; left -= 1 / 60) step(G, Math.min(left, 1 / 60));
  }

  function step(G, dt) {
    const pace = speed(G) * dt;
    for (const l of G.lanes) if (l) for (const m of l.at) {
      m.x += l.v * pace;
      if (l.v > 0 && m.x > G.cols + 0.5) m.x -= l.len;
      if (l.v < 0 && m.x < -l.w - 0.5) m.x += l.len;
    }
    const p = G.p, hold = G.hold;
    if (hold) {
      hold.t += dt;
      if (hold.t < hold.len) return;
      G.hold = null;
      if (G.tries < 1) { G.finish(); return; }
      home(G);
      return;
    }
    if (LANES[p.r].ride) p.x += LANES[p.r].v * pace;
    let landed = false;
    if (p.t >= 0) {
      p.t += dt;
      if (p.t >= HOP) { p.t = -1; landed = true; }
    }
    const at = where(p), lane = G.lanes[at.part < 0.5 ? p.fromR : p.r];
    // Bumps are a little forgiving: only the middle of the pet and the thing count.
    if (lane && !lane.ride && lane.at.some((m) => at.x + 0.8 > m.x + 0.12 && at.x + 0.2 < m.x + lane.w - 0.12)) { lose(G, "bump"); return; }
    if (p.t >= 0) return;
    if (lane && lane.ride) {
      const c = p.x + 0.5;
      const dry = c > 0 && c < G.cols && lane.at.some((m) => c > m.x - 0.15 && c < m.x + lane.w + 0.15);
      if (!dry) { lose(G, "splash"); return; }
    }
    if (landed && p.r === ROWS - 1 && Math.abs(p.x - mid(G)) <= 1) {
      G.score += 1;
      p.x = p.fromX = mid(G);
      G.hud();
      stop(G, "bed", 1.1);
      if (G.score === G.goal) sound("goal");
      return;
    }
    if (G.next) { const dir = G.next; G.next = null; hop(G, dir); }
  }

  function hud(G) {
    const heart = HH.gameHeart();
    G.frame.extra.innerHTML = Array.from({ length: TRIES }, (_, i) => `<span class="${i < G.tries ? "" : "off"}">${heart}</span>`).join("");
    G.frame.extra.setAttribute("role", "img");
    G.frame.extra.setAttribute("aria-label", `${G.tries} ${G.tries === 1 ? "try" : "tries"} left`);
  }

  if (HH.gameAudio) HH.gameAudio.addSounds((tone) => ({
    hop: (t) => { tone(420, t, 0.05, "square", 0.1); tone(620, t + 0.04, 0.05, "square", 0.1); },
    splash: (t) => { [700, 520, 640, 430].forEach((f, i) => tone(f, t + i * 0.07, 0.09, "sine", 0.3)); },
    bed: (t) => { [659, 784, 988].forEach((f, i) => tone(f, t + i * 0.1, 0.16, "triangle", 0.3)); },
  }));

  const HOW = "Dodge the coaches and dragons, and ride the flying carpets over the moat. You get three tries.";
  HH.petGames = HH.petGames || {};
  HH.petGames.road_crossing = {
    icon: () => `<img src="${icon.toDataURL()}" alt="">`,
    barIcon: () => "", // the hearts need the room
    label: "Castle crossing board",
    how: { touch: `One press of the pad is one hop. ${HOW}`, keys: `Hop with W A S D or the arrow keys. Space pauses. ${HOW}` },
    words: { counting: "Counting your beds...", some: "Every bed counts.", none: "Every quest starts with one hop." },
    reset, layout, draw, tick, dir: hop, hud,
  };
})();
