import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { agents, closeOverlay, focused, hc, nextCommand, panes, props, run, spaces, theme } from "herdr";

// herdrdev/herdr-layout-examples tmux-prefix, remapped to the Herdr TUI keymap:
// its defaults with herdr/.config/herdr/config.toml on top (Ctrl+A prefix, s/v
// splits, H/J/K/L resize, `,` settings, Ctrl+P/N and Ctrl+1-9 agents). TUI keys
// with no app equivalent are left out: a, i (proqi) and space (layout cycle). Only repeatable
// actions start a timer: the first key after Ctrl+A can take as long as you like.
const REPEAT_MS = 500;
const HC = '"$HOME/.local/bin/hc"'; // expanded by the zsh that runs it

// Focuses the next (by = 1) or previous (by = -1) pane of the shown tab.
function cyclePane(by) {
  const tab = focused()?.tab;
  const list = panes().filter((p) => p.tab === tab);
  if (list.length < 2) return;
  const i = list.findIndex((p) => p.focused);
  run("pane.focus", { pane: list[(i + by + list.length) % list.length].pane });
}

// Focuses the agent that needs you most: blocked before done, most recent
// first. From maxjkfc/herdr-max mods/tmux-prefix/urgent.js (Apache-2.0).
const URGENT = { blocked: 2, done: 1 };
function focusUrgent() {
  let best = null;
  for (const a of agents()) {
    const rank = URGENT[a.status];
    if (rank && (!best || rank > URGENT[best.status] || (rank === URGENT[best.status] && a.seq > best.seq))) best = a;
  }
  if (best) run("agent.focus", { terminal: best.address });
}

// Opens the focused terminal's screen and scrollback in nvim, in a new tab.
function editScrollback() {
  const terminal = focused()?.terminal;
  if (!terminal) return;
  const script = `f=$(mktemp -t scrollback); ${HC} read ${terminal} > "$f"; exec nvim "$f"`;
  run("terminal.open", { argv: ["/bin/zsh", "-lc", script], place: "tab", name: "scrollback" });
}

// [key, label, command or function, args, repeatable, mode to enter]
const BINDINGS = [
  ["?", "Help: every key, / to search", null, {}, false, "help"],
  [",", "Settings", "app.settings"],
  ["N", "New workspace", "space.new"],
  ["G", "New worktree", "mod.open", { name: "worktree" }],
  ["W", "Rename workspace", "space.rename"],
  ["D", "Close workspace", "space.close"],
  ["w", "Navigate workspaces and agents", null, {}, false, "nav"],
  ["g", "Go to (navigate, searching)", null, {}, false, "goto"],
  ["q", "Detach (hide window)", "app.hide"],
  ["o", "Agent that needs you", focusUrgent],
  ["R", "Review commits and branches, comment lines (Juhas)", "pane.split", { direction: "right", mod: "juhas" }],
  ["c", "New tab", "tab.new"],
  ["T", "Rename tab", "tab.rename"],
  ["n", "Next tab", "tab.next"],
  ["p", "Previous tab", "tab.prev"],
  ["X", "Close tab", "tab.close"],
  ["P", "Rename pane", "pane.rename"],
  ["e", "Scrollback in nvim", editScrollback],
  ["[", "Copy mode", null, {}, false, "copy"],
  ["tab", "Next pane", () => cyclePane(1), {}, true],
  ["shift-tab", "Previous pane", () => cyclePane(-1), {}, true],
  ["h", "Focus left", "pane.go", { direction: "left" }, true],
  ["j", "Focus down", "pane.go", { direction: "down" }, true],
  ["k", "Focus up", "pane.go", { direction: "up" }, true],
  ["l", "Focus right", "pane.go", { direction: "right" }, true],
  ["left", "Focus left", "pane.go", { direction: "left" }, true],
  ["down", "Focus down", "pane.go", { direction: "down" }, true],
  ["up", "Focus up", "pane.go", { direction: "up" }, true],
  ["right", "Focus right", "pane.go", { direction: "right" }, true],
  ["H", "Resize left", "pane.resize", { direction: "left" }, true],
  ["J", "Resize down", "pane.resize", { direction: "down" }, true],
  ["K", "Resize up", "pane.resize", { direction: "up" }, true],
  ["L", "Resize right", "pane.resize", { direction: "right" }, true],
  ["r", "Resize mode", null, {}, false, "resize"],
  ["v", "Split right", "pane.split", { direction: "right" }],
  ["s", "Split down", "pane.split", { direction: "down" }],
  ["-", "Split down", "pane.split", { direction: "down" }],
  ["x", "Close pane", "pane.close"],
  ["z", "Zoom pane", "pane.zoom"],
  ["b", "Toggle sidebar", "layout.toggle", { id: "sidebar" }],
  ...Array.from({ length: 10 }, (_, i) => [String(i), `Tab ${i === 0 ? 10 : i}`, "tab.select", { index: i === 0 ? 10 : i }]),
];
// Keys pressed with Ctrl after the prefix.
const CTRL_BINDINGS = [
  ["p", "Previous agent", "agent.prev"],
  ["n", "Next agent", "agent.next"],
  ...Array.from({ length: 9 }, (_, i) => [String(i + 1), `Agent ${i + 1}`, "agent.select", { index: i + 1 }]),
];
const DIRECTIONS = { h: "left", j: "down", k: "up", l: "right", left: "left", down: "down", up: "up", right: "right" };
// Copy mode keys, as in the TUI: move the selection's end, then y or Enter copies.
const COPY_MOVES = { ...DIRECTIONS, "0": "line_start", "$": "line_end", g: "home", G: "end" };

// Korean 2-set jamo -> the QWERTY letter on the same key, so the prefix works
// with the Korean input source on, as it does in the Herdr TUI.
const JAMO = Object.fromEntries([..."ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡ"].map((c, i) => [c, "qwertyuiopasdfghjklzxcvbnm"[i]]));
Object.assign(JAMO, { "ㅃ": "q", "ㅉ": "w", "ㄸ": "e", "ㄲ": "r", "ㅆ": "t", "ㅒ": "o", "ㅖ": "p" });

// The key a plain keypress names: letters by the key pressed (uppercase with
// Shift) whatever the input source; named keys by name; others by the character.
function plainKey(e) {
  const m = e.modifiers;
  const letter = /^[a-z]$/i.test(e.key) ? e.key.toLowerCase() : JAMO[e.key_char ?? e.key];
  if (letter) return m.shift ? letter.toUpperCase() : letter;
  if (e.key === "tab") return m.shift ? "shift-tab" : "tab";
  if (["left", "right", "up", "down", "enter", "space"].includes(e.key)) return e.key;
  return e.key_char ?? (m.shift && e.key.length === 1 ? e.key.toUpperCase() : e.key);
}

function forwardKey(e, key) {
  if (["enter", "tab", "backspace", "left", "right", "up", "down", "space"].includes(e.key)) return e.key;
  if (key === " ") return "space";
  if (/^[A-Z]$/.test(key)) return `shift+${key.toLowerCase()}`;
  if (key.length === 1 && "abcdefghijklmnopqrstuvwxyz0123456789`\\[],=-.';/".includes(key)) return key === "\\" ? "backslash" : key;
  return null;
}

const STATUS_FILTER = { b: "blocked", w: "working", i: "idle", d: "done" };

// Every pane as a navigate row, space by space, in tab order.
function navRows() {
  const all = panes();
  return spaces().flatMap((space) => space.tabs.flatMap((tab) => all.filter((p) => p.tab === tab.id).map((p) => ({
    space: space.id, spaceName: space.name, tab: tab.id, pane: p.pane, terminal: p.terminal,
    label: `${space.name} › ${tab.name} › ${p.name || p.title || "pane"}`, status: p.status, focused: p.focused,
  }))));
}

// Help rows: every prefix key, Ctrl keys as ^key.
const HELP_ROWS = [...BINDINGS.map(([key, label]) => [key, label]), ...CTRL_BINDINGS.map(([key, label]) => [`^${key}`, label])];

export default class TmuxPrefix extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.repeat = false;
    this.mode = null;
    this.generation = 0;
    this.query = "";
    this.searching = false;
    this.filter = null;
    this.cursor = 0;
    // The mod-specific key binding beats the global opener while we're open.
    cx.spawn(async (cx) => {
      for (;;) {
        await nextCommand();
        this.sendPrefix(cx);
      }
    });
  }

  dismiss() {
    if (this.mode === "copy") run("terminal.clear_selection", {});
    closeOverlay(props().overlay);
  }

  send(key, cx) {
    this.generation++;
    const terminal = focused()?.terminal;
    if (!terminal) return this.dismiss();
    // hc starts its subprocess at the call, before closing cancels this view's tasks.
    const pending = hc(["keys", terminal, key]);
    cx.spawn(async () => {
      const result = await pending;
      if (result.code !== 0) console.log(`tmux-prefix: ${result.stderr}`);
    });
    this.dismiss();
  }

  sendPrefix(cx) {
    this.send("ctrl+a", cx);
  }

  enter(mode, cx) {
    this.mode = mode === "goto" ? "nav" : mode;
    this.repeat = false;
    this.generation++;
    this.query = "";
    this.searching = mode === "goto";
    this.filter = null;
    if (mode === "copy") run("terminal.select", { at: "cursor", mode: "cell" });
    if (this.mode === "nav") this.cursor = Math.max(0, navRows().findIndex((r) => r.focused));
    cx.notify();
  }

  // Typing into the search field; returns true when the key was taken.
  searchKey(e, key, cx) {
    if (!this.searching) return false;
    const m = e.modifiers;
    if (e.key === "enter") this.searching = false;
    else if (e.key === "backspace") this.query = this.query.slice(0, -1);
    else if (m.control && e.key === "u") this.query = "";
    else if (!m.control && !m.platform && (e.key_char ?? "").length === 1) this.query += e.key_char;
    else return false;
    this.cursor = 0;
    cx.notify();
    return true;
  }

  matches(text) {
    return !this.query || text.toLowerCase().includes(this.query.toLowerCase());
  }

  helpRows() {
    return HELP_ROWS.filter(([key, label]) => this.matches(`${key} ${label}`));
  }

  navList() {
    return navRows().filter((r) => (!this.filter || r.status === this.filter) && this.matches(`${r.label} ${r.status ?? ""}`));
  }

  // Help: / searches; a bound key runs as after the prefix.
  helpKey(e, key, cx) {
    if (this.searchKey(e, key, cx)) return true;
    if (key === "/") { this.searching = true; cx.notify(); return true; }
    if (key === "?") { this.dismiss(); return true; }
    this.mode = null;
    return false;
  }

  // Navigate: j/k or arrows move, left/right jump between spaces, / searches,
  // b/w/i/d show blocked/working/idle/done, a shows all, Enter jumps.
  navKey(e, key, cx) {
    if (this.searchKey(e, key, cx)) return;
    const list = this.navList();
    if (key === "j" || key === "down") this.cursor = Math.min(this.cursor + 1, list.length - 1);
    else if (key === "k" || key === "up") this.cursor = Math.max(this.cursor - 1, 0);
    else if (key === "left" || key === "right") {
      const space = list[this.cursor]?.space;
      const firsts = list.map((r, i) => (i === 0 || list[i - 1].space !== r.space ? i : -1)).filter((i) => i >= 0);
      const at = firsts.findIndex((i) => list[i].space === space);
      const next = firsts[at + (key === "right" ? 1 : -1)];
      if (next !== undefined) this.cursor = next;
    } else if (key === "/") this.searching = true;
    else if (STATUS_FILTER[key]) { this.filter = STATUS_FILTER[key]; this.cursor = 0; }
    else if (key === "a") { this.filter = null; this.cursor = 0; }
    else if (key === "enter") {
      const row = list[this.cursor];
      this.dismiss();
      if (row) {
        run("space.select", { id: row.space });
        run("tab.select", { id: row.tab });
        run("pane.focus", { pane: row.pane });
      }
      return;
    } else return this.dismiss();
    cx.notify();
  }

  // Resize mode: h/j/k/l or arrows resize until Esc, Enter or q.
  resizeKey(key) {
    if (DIRECTIONS[key]) return run("pane.resize", { direction: DIRECTIONS[key] });
    this.dismiss();
  }

  // Copy mode: move with h/j/k/l, 0/$, g/G, Ctrl+U/D; V selects lines; y or Enter copies.
  copyKey(e, key) {
    const m = e.modifiers;
    if (m.control && (e.key === "u" || e.key === "b")) return run("terminal.adjust_selection", { direction: "page_up" });
    if (m.control && (e.key === "d" || e.key === "f")) return run("terminal.adjust_selection", { direction: "page_down" });
    if (COPY_MOVES[key]) return run("terminal.adjust_selection", { direction: COPY_MOVES[key] });
    if (key === "V") return run("terminal.select", { at: "cursor", mode: "line" });
    if (key === "v" || key === "space") return run("terminal.select", { at: "cursor", mode: "cell" });
    if (key === "y" || key === "enter") {
      run("terminal.copy", {});
      this.mode = null;
      return this.dismiss();
    }
    this.dismiss();
  }

  key(e, cx) {
    cx.stop_propagation();
    const m = e.modifiers;
    if (e.key === "escape") {
      if (this.searching || this.query) {
        this.searching = false;
        this.query = "";
        return cx.notify();
      }
      return this.dismiss();
    }
    const plain = !m.control && !m.alt && !m.platform;
    const key = plain ? plainKey(e) : e.key;
    if (this.mode === "resize") return this.resizeKey(key);
    if (this.mode === "copy") return this.copyKey(e, key);
    if (this.mode === "nav") return this.navKey(e, key, cx);
    if (this.mode === "help" && this.helpKey(e, key, cx)) return;
    if (m.control && e.key === "a") return this.sendPrefix(cx);
    const ctrl = m.control && !m.alt && !m.platform && CTRL_BINDINGS.find((b) => b[0] === e.key);
    if (ctrl) {
      this.dismiss();
      return run(ctrl[2], ctrl[3] ?? {});
    }
    const binding = plain && BINDINGS.find((b) => b[0] === key);
    if (!binding) {
      const forwarded = this.repeat && plain && forwardKey(e, key);
      if (forwarded) return this.send(forwarded, cx);
      return this.dismiss();
    }
    const [, , command, args = {}, repeatable = false, mode] = binding;
    if (mode) return this.enter(mode, cx);
    if (!repeatable) this.dismiss();
    if (typeof command === "function") command();
    else run(command, args);
    if (repeatable) {
      this.repeat = true;
      const generation = ++this.generation;
      cx.timer.after(REPEAT_MS, () => {
        if (this.generation === generation) this.dismiss();
      });
      cx.notify();
    }
  }

  render() {
    const t = theme();
    const search = this.searching || this.query ? ` · /${this.query}${this.searching ? "▏" : ""}` : "";
    let heading, rows;
    if (this.mode === "resize") [heading, rows] = ["Resize mode · h j k l · Esc to leave", []];
    else if (this.mode === "copy") [heading, rows] = ["Copy mode · h j k l 0 $ g G ^U ^D · v V · y copy · Esc", []];
    else if (this.mode === "help") [heading, rows] = [`Keys · / search${search}`, this.helpRows().map(([key, label]) => [key, label, ""])];
    else if (this.mode === "nav") {
      const filter = this.filter ? ` · ${this.filter}` : "";
      heading = `Navigate · j k ← → · / b w i d a · Enter${filter}${search}`;
      rows = this.navList().map((r, i) => [i === this.cursor ? "›" : "", r.label, r.status ?? ""]);
    } else {
      heading = this.repeat ? `Repeat · ${REPEAT_MS} ms` : "Ctrl+A · waiting for a key";
      rows = BINDINGS.filter(([key]) => !["left", "right", "up", "down"].includes(key) && !/^\d$/.test(key))
        .map(([key, label, , , repeatable]) => [key, label, repeatable ? "repeat" : ""]);
    }
    return v_flex().id("tmux-prefix").track_focus(this.handle)
      .on_key_down((e, cx) => this.key(e, cx))
      .p(14).gap(8).bg(t.popover).text_color(t.foreground).text_size(12)
      .child(h_flex().justify_between().child(div().font_semibold().child(heading))
        .child(div().text_color(t.muted).child("Esc cancel · ^A send prefix")))
      .child(v_flex().h(280).min_h(0).overflow_y_scrollbar().children(rows.map(([key, label, note]) =>
        h_flex().h(20).flex_none().items_center().gap(12).child(div().w(70).text_color(t.accent).child(key))
          .child(div().flex_1().child(label)).child(div().text_color(t.dim).child(note)))))
      .child(div().text_color(t.muted).child("? keys · w navigate · r resize · [ copy · ^P/^N/^1–9 agents"));
  }
}
