// Weapon templates for the Workshop's gear design: ready-made shapes to start
// a drawing from, so nobody has to begin with an empty canvas.
//
// Each one is placed on the 34x42 avatar grid so its grip lands in the human
// hero's right hand (columns 24 and 25, rows 29 and 30). `x` and `y` are the top
// left corner. Rows are strings of paint letters: m main, l light, d dark,
// a accent (handles), w white, and a dot for empty. [row, n] repeats a row.
// Nothing goes below row 38, because halflings wear gear 3 rows lower.
(function () {
  const HH = (window.HH = window.HH || {});

  const SHAPES = [
    ["sword", "Sword", 21, 8, [
      "....l....", ["...lmd...", 18], ".lmmmmmd.", ".d.....d.",
    ], [["...aaa...", 1], ["...mmm...", 1], ["...aaa...", 1], ["...mmm...", 1], ["...lmd...", 1], ["....d....", 1]], 28],
    ["dagger", "Dagger", 21, 18, [
      "....l....", ["...lmd...", 8], "..lmmmd..",
    ], [["...aaa...", 1], ["...mmm...", 1], ["...aaa...", 1], ["....d....", 1]], 28],
    ["axe", "Axe", 22, 8, [
      "..aa.......", "..aa..lll..", "..aammmmml.", "..aadmmmmml", ["..aadmmmmml", 4], "..aadmmmmml", "..aammmmml.", "..aa..ddd..",
    ], [["..aa.......", 9], ["..mm.......", 1], ["..aa.......", 3], ["..mm.......", 1], ["..aa.......", 4], ["..dd.......", 1]], 19],
    ["hammer", "Hammer", 19, 3, [
      ".llllllllll.", "lmmmmmmmmmmd", ["lmdmmmmmmdmd", 4], "lmmmmmmmmmmd", ".dddddddddd.",
    ], [[".....aa.....", 13], [".....mm.....", 1], [".....aa.....", 1], [".....mm.....", 1], [".....aa.....", 9], [".....dd.....", 1]], 11],
    ["mace", "Mace", 20, 4, [
      "....ll....", "..d.mm.d..", "...lmmm...", "..lwmmmd..", "llmmmmmmdd", "llmmmmmmdd", "..mmmmdd..", "...mmdd...", "..d.dd.d..", "....dd....",
    ], [["....aa....", 13], ["....mm....", 1], ["....aa....", 5], ["....mm....", 1]], 14],
    ["spear", "Spear", 21, 3, [
      "...lm...", "...lm...", "..lmmd..", "..lmmd..", [".lmmmmd.", 3], "..lmmd..", "..lmmd..", "...md...", "..dddd..",
    ], [["...aa...", 13], ["...mm...", 1], ["...aa...", 3], ["...mm...", 1], ["...aa...", 5], ["...dd...", 1]], 14],
    ["trident", "Trident", 20, 3, [
      "l...lm...d", ["lm..lm..md", 5], "lmm.lm.mmd", ".mmmmmmmd.", "..dddddd..", "....md....",
    ], [["....aa....", 14], ["....mm....", 1], ["....aa....", 3], ["....mm....", 1], ["....aa....", 5], ["....dd....", 1]], 13],
    ["staff", "Staff", 21, 3, [
      "...mm...", "..lwmm..", ".lwmmmd.", ".lmmmmd.", "a.mmdd.a", "aa.dd.aa", ".aaaaaa.", "..aaaa..",
    ], [["...aa...", 16], ["...mm...", 1], ["...aa...", 3], ["...mm...", 1], ["...aa...", 5], ["...dd...", 1]], 11],
    ["wand", "Wand", 21, 17, [
      "...ll...", "...lm...", "llmmmmmm", ".lwmmmd.", "..mmmm..", ".lmmmmd.", ".ld..dd.",
    ], [["...aa...", 3], ["...mm...", 1], ["...aa...", 5], ["...mm...", 1]], 24],
    ["bow", "Bow", 24, 14, [
      "....lm", "...lmw", "..lm.w", ".lm..w", ".lm..w", ["lm...w", 8],
    ], [["aa...w", 6], ["md...w", 1], [".md..w", 2], ["..md.w", 1], ["...mdw", 1], ["....md", 1]], 27],
  ];

  function cells(x0, y0, rows) {
    const out = [];
    let y = y0;
    rows.forEach((r) => {
      const [row, n] = Array.isArray(r) ? r : [r, 1];
      for (let i = 0; i < n; i++, y++) [...row].forEach((p, x) => { if (p !== ".") out.push([x0 + x, y, p]); });
    });
    return out;
  }

  // The head of the weapon, then its handle starting at row `hy`.
  HH.WEAPON_TEMPLATES = SHAPES.map(([key, name, x, y, head, handle, hy]) => ({
    key, name, slot: "weapon", pixels: cells(x, y, head).concat(cells(x, hy, handle)),
  }));
})();
