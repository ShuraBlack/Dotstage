// Pyxel Live · Games: Snake, Paddle duel and Stack, drawn pixel by pixel at matrix size and streamed
// like the other Live pages (about 30 frames a second). Keyboard, gamepads and a touch gamepad.
// The game logic runs in fixed steps of one frame each.
;(() => {
  'use strict'
  const { t } = Live
  Live.translate({
    Games: 'Spiele', Game: 'Spiel', 'Paddle duel': 'Paddel-Duell', Players: 'Spieler',
    '1 player vs. computer': '1 Spieler gegen Computer', '2 players': '2 Spieler',
    Start: 'Start', Restart: 'Neu starten', Pause: 'Pause', Resume: 'Weiter', Sound: 'Ton', GAME: 'SPIEL',
    'Controller mode': 'Controller-Modus', 'Pause / resume': 'Pause / weiter', 'Leave controller mode': 'Controller-Modus verlassen',
    'Gamepads work too: the first is player 1, the second player 2. Paused or closed, the matrix goes back to its playlist.':
      'Gamepads gehen auch: das erste ist Spieler 1, das zweite Spieler 2. Pausiert oder geschlossen zeigt die Matrix wieder ihre Playlist.',
    'Arrows or WASD steer. X or Space starts, Enter pauses.':
      'Pfeiltasten oder WASD lenken. X oder Leertaste startet, Enter pausiert.',
    'Alone: arrows or W/S. Two players: W/S left, arrows right. ←/→ on the title screen switch. X or Space starts, Enter pauses.':
      'Allein: Pfeiltasten oder W/S. Zu zweit: W/S links, Pfeiltasten rechts. ←/→ im Titelbild wechselt. X oder Leertaste startet, Enter pausiert.',
    '←/→ move, ↑ or X rotate, ↓ faster, Space or Z drop. Enter pauses.':
      '←/→ schieben, ↑ oder X drehen, ↓ schneller, Leertaste oder Z fallen lassen. Enter pausiert.',
  })

  const $ = (id) => document.getElementById(id)
  const cv = $('screen'), ctx = cv.getContext('2d', { willReadFrequently: true })
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v))
  const rnd = (n) => Math.floor(Math.random() * n)
  let W = 64, H = 64

  // --- pixel drawing: bold LED colors and a 3x5 font (one digit per row, 3 bits, 4 = left) ----------
  const C = {
    white: '#ffffff', grey: '#8a8f98', wall: '#1e3a5a', red: '#ff3b30', amber: '#ffb224', yellow: '#ffe600',
    green: '#3ee58e', green2: '#1fb86a', lime: '#c8ff5a', cyan: '#00d5ff', pink: '#ff3fa0',
  }
  const FONT = {}
  for (const g of ('A25755 B65656 C34443 D65556 E74647 F74644 G34553 H55755 I72227 J11152 K55655 L44447 M57755 ' +
    'N65555 O25552 P65644 Q25563 R65655 S34716 T72222 U55557 V55552 W55775 X55255 Y55222 Z71247 075557 126227 ' +
    '271747 371717 455711 574717 674757 771111 875757 975717 :02020 !22202 -00700 .00002 <12421 >42124').split(' ')) {
    FONT[g[0]] = g.slice(1)
  }
  function rect(x, y, w, h, c) {
    ctx.fillStyle = c
    ctx.fillRect(x, y, w, h)
  }
  function text(s, x, y, c, k = 1) {
    ctx.fillStyle = c
    for (const ch of String(s)) {
      const g = FONT[ch]
      if (g) for (let r = 0; r < 5; r++) for (let b = 0; b < 3; b++) if ((g[r] >> (2 - b)) & 1) ctx.fillRect(x + b * k, y + r * k, k, k)
      x += 4 * k
    }
  }
  const center = (s, y, c, k = 1) => text(s, (W - (String(s).length * 4 - 1) * k) >> 1, y, c, k)

  // --- sound: tiny square-wave beeps -----------------------------------------------------------------
  const sound = $('sound')
  sound.checked = localStorage.getItem('pyxel.games.sound') !== 'off'
  sound.addEventListener('change', () => localStorage.setItem('pyxel.games.sound', sound.checked ? 'on' : 'off'))
  let audio = null
  function unlock() { // browsers only allow sound after a key, click or touch
    audio ??= new (window.AudioContext || window.webkitAudioContext)()
    audio.resume()
  }
  const SFX = { // [Hz, ms, end Hz]
    start: [400, 120, 800], eat: [660, 60, 990], die: [300, 500, 60], over: [220, 300, 110], hit: [520, 40],
    wall: [300, 30], point: [600, 160, 1200], move: [180, 15], turn: [420, 25], drop: [200, 70, 90], clear: [500, 250, 1500],
  }
  function sfx(name) {
    if (!sound.checked || audio?.state !== 'running') return
    const [f, ms, f2 = f] = SFX[name], now = audio.currentTime, end = now + ms / 1000
    const o = audio.createOscillator(), g = audio.createGain()
    o.type = 'square'
    o.frequency.setValueAtTime(f, now)
    o.frequency.exponentialRampToValueAtTime(f2, end)
    g.gain.setValueAtTime(0.04, now)
    g.gain.exponentialRampToValueAtTime(0.0001, end)
    o.connect(g).connect(audio.destination)
    o.start(now)
    o.stop(end)
  }

  // --- input state, shared by the games: held[player][button] ----------------------------------------
  const held = [null, {}, {}]
  const target = [null, null, null] // paddle position from a touch zone, 0..1 (Paddle duel)
  const hold = (b) => held[1][b] || held[2][b] // the one-player games listen to both
  let twoPlayers = false
  const hi = (name) => Number(localStorage.getItem(`pyxel.games.hi.${name}`)) || 0

  // --- Snake: walls around the board, 2 px cells, faster the longer it gets ------------------------
  const DIRS = { UP: [0, -1], DOWN: [0, 1], LEFT: [-1, 0], RIGHT: [1, 0] }
  const snake = {
    title: 'SNAKE', color: C.green, hi: 'snake',
    start() {
      this.gw = (W - 2) >> 1
      this.gh = (H - 2) >> 1
      this.ox = (W - this.gw * 2) >> 1
      this.oy = (H - this.gh * 2) >> 1
      const y = this.gh >> 1
      this.body = [[4, y], [3, y], [2, y]] // head first
      this.dir = [1, 0]
      this.turns = [] // up to two quick turns in a row
      this.acc = this.score = this.dead = 0
      this.food = this.place()
    },
    has(x, y, n = this.body.length) {
      for (let i = 0; i < n; i++) if (this.body[i][0] === x && this.body[i][1] === y) return true
      return false
    },
    place() {
      const free = []
      for (let y = 0; y < this.gh; y++) for (let x = 0; x < this.gw; x++) if (!this.has(x, y)) free.push([x, y])
      return free[rnd(free.length)] // undefined: no room left
    },
    press(p, b) {
      const d = DIRS[b], last = this.turns.at(-1) || this.dir
      if (d && d[0] * last[0] + d[1] * last[1] === 0 && this.turns.length < 2) this.turns.push(d) // only 90° turns
    },
    update() {
      if (this.dead) return void (++this.dead > 45 && gameOver('GAME OVER', C.red, this.score, 'snake'))
      this.acc += Math.min(14, 6 + this.score * 0.3) / 30 // cells per frame
      while (this.acc >= 1 && !this.dead) {
        this.acc--
        this.move()
      }
    },
    move() {
      if (this.turns.length) this.dir = this.turns.shift()
      const x = this.body[0][0] + this.dir[0], y = this.body[0][1] + this.dir[1]
      const eat = this.food && x === this.food[0] && y === this.food[1]
      // the tail moves on in the same step, unless the snake grows
      if (x < 0 || y < 0 || x >= this.gw || y >= this.gh || this.has(x, y, this.body.length - (eat ? 0 : 1))) {
        this.dead = 1
        return sfx('die')
      }
      this.body.unshift([x, y])
      if (!eat) return void this.body.pop()
      this.score++
      sfx('eat')
      this.food = this.place()
      if (!this.food) this.dead = 1 // the board is full: nothing left to win
    },
    draw() {
      rect(this.ox - 1, this.oy - 1, this.gw * 2 + 2, this.gh * 2 + 2, C.wall)
      rect(this.ox, this.oy, this.gw * 2, this.gh * 2, '#000')
      const cell = (x, y, c) => rect(this.ox + x * 2, this.oy + y * 2, 2, 2, c)
      if (this.food) cell(this.food[0], this.food[1], (tick >> 3) & 1 ? C.red : '#ff9a8a')
      const flash = (this.dead >> 2) & 1
      this.body.forEach(([x, y], i) => cell(x, y, flash ? C.white : this.dead ? C.red : !i ? C.lime : i % 2 ? C.green : C.green2))
    },
    deco(y0, h) { // a snake winding across the title screen
      const head = (tick % (W + 30)) - 4
      for (let i = 11; i >= 0; i--) {
        const x = head - i * 2
        rect(x, y0 + (h >> 1) - 1 + 2 * Math.round(Math.sin(x / 9) * (h / 8)), 2, 2, !i ? C.lime : i % 2 ? C.green : C.green2)
      }
    },
  }

  // --- Paddle duel: first to 5; the ball gets faster with every hit ----------------------------------
  const duel = {
    title: 'DUEL', color: C.cyan,
    start() {
      this.ph = Math.max(6, Math.round(H / 5))
      const y = (H - this.ph) / 2
      this.pads = [null, { y, score: 0, flash: 0, c: C.cyan }, { y, score: 0, flash: 0, c: C.pink }]
      this.sparks = []
      this.goal = this.end = this.aim = 0
      this.serve(Math.random() < 0.5 ? -1 : 1)
    },
    serve(dir) {
      this.ball = { x: W / 2 - 1, y: H / 2 - 1, vx: 0, vy: 0, wait: 40, dir }
      this.speed = 0.9 * W / 64 // px per frame
    },
    press() {}, // the paddles follow the held buttons in update()
    update() {
      const { ph, ball: b } = this
      if (this.end && ++this.end > 45) {
        const s1 = this.pads[1].score, s2 = this.pads[2].score, w = s1 > s2 ? 1 : 2
        return gameOver(twoPlayers ? `P${w} WINS` : w === 1 ? 'YOU WIN' : 'CPU WINS', this.pads[w].c, `${s1}-${s2}`)
      }
      for (const i of [1, 2]) {
        const pd = this.pads[i]
        let v
        if (i === 2 && !twoPlayers) { // the computer: a bit slow and aims slightly off, so it can be beaten
          const want = b.vx > 0 && b.x > W * 0.3 ? b.y + 1 + this.aim : H / 2
          const d = want - (pd.y + ph / 2)
          v = Math.abs(d) < 1 ? 0 : clamp(d, -0.85, 0.85) * H / 64
        } else if (target[i] != null) {
          v = clamp(target[i] * H - pd.y - ph / 2, -3, 3)
        } else {
          v = ((held[i].DOWN ? 1 : 0) - (held[i].UP ? 1 : 0)) * 1.6 * H / 64
        }
        pd.y = clamp(pd.y + v, 0, H - ph)
        if (pd.flash) pd.flash--
      }
      for (const s of this.sparks) {
        s.x += s.vx
        s.y += s.vy
        s.life--
      }
      this.sparks = this.sparks.filter((s) => s.life > 0)
      if (this.goal) this.goal--
      if (this.end) return
      if (b.wait) {
        if (--b.wait === 0) {
          b.vx = b.dir * this.speed
          b.vy = (Math.random() - 0.5) * this.speed
        }
        return
      }
      const n = Math.ceil(Math.max(Math.abs(b.vx), Math.abs(b.vy))) // steps of at most 1 px: never through a paddle
      for (let k = 0; k < n; k++) {
        b.x += b.vx / n
        b.y += b.vy / n
        if (b.y < 0 || b.y > H - 2) {
          b.y = clamp(b.y, 0, H - 2)
          b.vy = -b.vy
          sfx('wall')
        }
        const side = b.vx < 0 ? 1 : 2, pd = this.pads[side], px = side === 1 ? 1 : W - 3
        const front = side === 1 ? b.x >= px : b.x <= px // not once it is behind the paddle
        if (front && b.x < px + 2 && b.x + 2 > px && b.y + 2 > pd.y && b.y < pd.y + ph) this.hit(side)
        if (b.x < -2 || b.x > W) return this.point(b.x < 0 ? 2 : 1)
      }
    },
    hit(side) {
      const b = this.ball, pd = this.pads[side], ph = this.ph, dir = side === 1 ? 1 : -1
      this.speed = Math.min(this.speed * 1.07, 2.6 * W / 64)
      const off = clamp((b.y + 1 - pd.y - ph / 2) / (ph / 2), -1, 1) // the paddle's ends send it steeper
      b.vx = dir * this.speed
      b.vy = off * this.speed * 0.9
      b.x = side === 1 ? 3 : W - 5
      pd.flash = 6
      this.aim = (Math.random() - 0.5) * ph * 0.9
      for (let i = 0; i < 6; i++) {
        this.sparks.push({ x: b.x + 1, y: b.y + 1, vx: dir * Math.random() * 1.5, vy: (Math.random() - 0.5) * 2, life: 8 + rnd(6), c: pd.c })
      }
      sfx('hit')
    },
    point(side) {
      this.pads[side].score++
      this.goal = 20
      this.scorer = side
      sfx('point')
      if (this.pads[side].score >= 5) this.end = 1
      else this.serve(side === 1 ? 1 : -1) // towards the one who missed
    },
    draw() {
      for (let y = 0; y < H; y += 4) rect(W >> 1, y, 1, 2, C.wall)
      text(this.pads[1].score, (W >> 1) - 5, 2, '#0a7a90')
      text(this.pads[2].score, (W >> 1) + 3, 2, '#9a2463')
      if (this.goal & 2) {
        const c = this.pads[this.scorer].c
        rect(0, 0, W, 1, c)
        rect(0, H - 1, W, 1, c)
      }
      for (const s of this.sparks) rect(Math.round(s.x), Math.round(s.y), 1, 1, s.c)
      for (const i of [1, 2]) {
        const pd = this.pads[i]
        rect(i === 1 ? 1 : W - 3, Math.round(pd.y), 2, this.ph, pd.flash ? C.white : pd.c)
      }
      const b = this.ball
      if (!this.end && (!b.wait || (b.wait >> 2) & 1)) rect(Math.round(b.x), Math.round(b.y), 2, 2, C.yellow)
    },
    deco(y0, h) { // a rally on the title screen
      const span = W - 8, p = tick % (span * 2), x = 3 + (p < span ? p : span * 2 - p)
      const y = y0 + (h >> 1) - 1 + Math.round(Math.sin(tick / 9) * (h / 3))
      rect(1, y - 3, 2, 8, C.cyan)
      rect(W - 3, y - 3, 2, 8, C.pink)
      rect(x, y, 2, 2, C.yellow)
    },
  }

  // --- Stack: falling blocks, 10 wide; 3 px cells on 64 rows, 2 px (16 rows high) on 32 ---------------
  const PIECES = [ // [box size, cells]; turning: (x, y) -> (size - 1 - y, x)
    [4, [[0, 1], [1, 1], [2, 1], [3, 1]]], [2, [[0, 0], [1, 0], [0, 1], [1, 1]]], [3, [[1, 0], [0, 1], [1, 1], [2, 1]]],
    [3, [[1, 0], [2, 0], [0, 1], [1, 1]]], [3, [[0, 0], [1, 0], [1, 1], [2, 1]]], [3, [[0, 0], [0, 1], [1, 1], [2, 1]]],
    [3, [[2, 0], [0, 1], [1, 1], [2, 1]]],
  ]
  const BLOCK = ['#ff3b30', '#ffd60a', '#3ee58e', '#2f6bff', '#ff8a00', '#c05bff', '#00d5ff']
  const SHADE = ['#a3221b', '#a68a00', '#1f8a52', '#1c3fa0', '#a35800', '#7a32a8', '#0088a8']
  const stack = {
    title: 'STACK', color: C.amber, hi: 'stack',
    start() {
      this.cs = Math.max(2, Math.floor(H / 20))
      this.rows = Math.min(20, Math.floor(H / this.cs))
      this.bx = Math.max(2, (W >> 1) - 10 * this.cs - 2)
      this.by = (H - this.rows * this.cs) >> 1
      this.board = Array.from({ length: this.rows }, () => new Array(10).fill(0))
      this.bag = []
      this.next = this.deal()
      this.score = this.lines = this.level = this.clearing = this.dying = 0
      this.das = { LEFT: 0, RIGHT: 0 }
      this.spawn()
    },
    deal() { // a shuffled bag of all seven: no long wait for a piece
      if (!this.bag.length) {
        this.bag = [0, 1, 2, 3, 4, 5, 6]
        for (let i = 6; i > 0; i--) {
          const j = rnd(i + 1)
          ;[this.bag[i], this.bag[j]] = [this.bag[j], this.bag[i]]
        }
      }
      return this.bag.pop()
    },
    spawn() {
      const k = this.next, [n, cells] = PIECES[k]
      this.next = this.deal()
      this.p = { k, n, cells, x: (10 - n) >> 1, y: k === 0 ? -1 : 0 }
      this.g = this.lock = 0
      if (!this.fits(cells, this.p.x, this.p.y)) {
        this.dying = 1
        sfx('die')
      }
    },
    fits(cells, x, y) {
      return cells.every(([cx, cy]) => {
        const X = x + cx, Y = y + cy
        return X >= 0 && X < 10 && Y < this.rows && (Y < 0 || !this.board[Y][X])
      })
    },
    move(dx, dy) {
      if (!this.fits(this.p.cells, this.p.x + dx, this.p.y + dy)) return false
      this.p.x += dx
      this.p.y += dy
      if (dx) this.lock = 0
      return true
    },
    rotate() {
      const { n, x, y } = this.p, cells = this.p.cells.map(([cx, cy]) => [n - 1 - cy, cx])
      for (const [dx, dy] of [[0, 0], [-1, 0], [1, 0], [-2, 0], [2, 0], [0, -1]]) { // nudged away from walls
        if (this.fits(cells, x + dx, y + dy)) {
          Object.assign(this.p, { cells, x: x + dx, y: y + dy })
          this.lock = 0
          return sfx('turn')
        }
      }
    },
    press(p, b) {
      if (this.dying || this.clearing) return
      if (b === 'LEFT' || b === 'RIGHT') {
        if (this.move(b === 'LEFT' ? -1 : 1, 0)) sfx('move')
        this.das[b] = 0
      } else if (b === 'UP' || b === 'A') {
        this.rotate()
      } else if (b === 'B') {
        while (this.move(0, 1)) this.score += 2
        sfx('drop')
        this.land()
      }
    },
    update() {
      if (this.dying) return void (++this.dying > this.rows * 2 + 30 && gameOver('GAME OVER', C.red, this.score, 'stack'))
      if (this.clearing) {
        if (--this.clearing) return
        this.board = this.board.filter((row) => !row.every(Boolean))
        while (this.board.length < this.rows) this.board.unshift(new Array(10).fill(0))
        return this.spawn()
      }
      for (const b of ['LEFT', 'RIGHT']) { // held: moves on after a short pause
        if (!hold(b)) this.das[b] = 0
        else if (++this.das[b] > 6 && this.das[b] % 2 === 0) this.move(b === 'LEFT' ? -1 : 1, 0)
      }
      const soft = hold('DOWN')
      this.g += soft ? 0.5 : 1 / Math.max(2, 24 - this.level * 2) // rows per frame
      for (; this.g >= 1; this.g--) if (this.move(0, 1) && soft) this.score++
      if (this.fits(this.p.cells, this.p.x, this.p.y + 1)) this.lock = 0
      else if ((this.lock += soft ? 3 : 1) >= 15) this.land() // a moment to slide it on the ground
    },
    land() {
      for (const [cx, cy] of this.p.cells) {
        if (this.p.y + cy < 0) { // stacked out of the top
          this.dying = 1
          return sfx('die')
        }
        this.board[this.p.y + cy][this.p.x + cx] = this.p.k + 1
      }
      this.p = null
      const full = this.board.filter((row) => row.every(Boolean)).length
      if (!full) return this.spawn()
      this.lines += full
      this.score += [0, 100, 300, 500, 800][full] * (this.level + 1)
      this.level = Math.floor(this.lines / 10)
      this.clearing = 12
      sfx('clear')
    },
    cell(x, y, k, s, ox, oy) {
      rect(ox + x * s, oy + y * s, s, s, BLOCK[k])
      if (s < 3) return
      rect(ox + x * s + s - 1, oy + y * s, 1, s, SHADE[k])
      rect(ox + x * s, oy + y * s + s - 1, s, 1, SHADE[k])
    },
    draw() {
      const { cs, rows, bx, by } = this, bw = 10 * cs
      rect(bx - 1, by, 1, rows * cs, C.wall)
      rect(bx + bw, by, 1, rows * cs, C.wall)
      if (by + rows * cs < H) rect(bx - 1, by + rows * cs, bw + 2, 1, C.wall)
      this.board.forEach((row, y) => {
        if (this.dying && y >= rows - (this.dying >> 1)) return rect(bx, by + y * cs, bw, cs, '#3a3f47') // curtain from below
        const flash = this.clearing && row.every(Boolean)
        row.forEach((v, x) => {
          if (flash) rect(bx + x * cs, by + y * cs, cs, cs, (this.clearing >> 1) & 1 ? C.white : '#000')
          else if (v) this.cell(x, y, v - 1, cs, bx, by)
        })
      })
      if (this.p && !this.dying) {
        for (const [cx, cy] of this.p.cells) if (this.p.y + cy >= 0) this.cell(this.p.x + cx, this.p.y + cy, this.p.k, cs, bx, by)
      }
      // next piece, score, level
      const px = bx + bw + 4, big = H >= 48, ns = Math.min(cs, 3)
      if (big) text('NEXT', px, 2, C.grey)
      for (const [x, y] of PIECES[this.next][1]) this.cell(x, y - (this.next === 0 ? 1 : 0), this.next, ns, px, big ? 9 : 1)
      if (big) text('SCORE', px, 21, C.grey)
      text(this.score, px, big ? 28 : 9, C.white)
      text(`LV ${this.level + 1}`, px, big ? 39 : 17, C.amber)
      if (big) text(`LN ${this.lines}`, px, 47, C.grey)
    },
    deco(y0, h) { // all seven pieces bobbing on the title screen
      const ox = (W - 63) >> 1
      PIECES.forEach(([, cells], k) => {
        const y = y0 + (h >> 1) - 2 + Math.round(Math.sin(tick / 8 + k) * 3)
        for (const [x, cy] of cells) this.cell(x, cy - (k === 0 ? 1 : 0), k, 2, ox + k * 9, y)
      })
    },
  }

  // --- screens around the games: title, game over, pause -------------------------------------------
  const GAMES = { snake, duel, stack }
  let game = snake, state = 'title', paused = false, tick = 0, overAt = 0, result = null

  function drawTitle() {
    const big = H >= 48
    center(game.title, big ? 6 : 3, game.color, 2)
    if (big) game.deco(20, 22)
    if ((tick >> 4) & 1) center('PRESS A', big ? 46 : 17, C.white)
    center(game === duel ? (twoPlayers ? '< 2 PLAYERS >' : '< VS CPU >') : `HI ${hi(game.hi)}`, big ? 55 : 25, C.grey)
  }
  function drawOver() {
    const big = H >= 48, r = result
    center(r.title, big ? 6 : 2, r.color)
    center(r.score, big ? 20 : 10, C.white, r.score.length * 8 - 2 <= W ? 2 : 1)
    if (r.hi !== undefined) center(r.best ? 'NEW HI!' : `HI ${r.hi}`, big ? 38 : 24, r.best ? ((tick >> 3) & 1 ? C.amber : C.yellow) : C.grey)
    if (big && tick - overAt > 20 && (tick >> 4) & 1) center('PRESS A', 52, C.white)
  }
  function gameOver(title, color, score, hiName) {
    result = { title, color, score: String(score) }
    if (hiName) {
      const old = hi(hiName)
      result.best = score > old
      result.hi = Math.max(old, score)
      if (result.best) localStorage.setItem(`pyxel.games.hi.${hiName}`, score)
    }
    state = 'over'
    overAt = tick
    sfx('over')
    ui()
  }

  function begin() {
    game.start()
    state = 'play'
    setPaused(false)
    sfx('start')
  }
  function setPaused(on) {
    paused = on
    if (on) stream.stop() // back to the playlist right away
    ui()
  }
  function pick(name) {
    game = GAMES[name]
    state = 'title'
    for (const b of document.querySelectorAll('[data-game]')) b.classList.toggle('on', b.dataset.game === name)
    $('modefield').hidden = game !== duel
    document.body.classList.toggle('duel', game === duel) // touch: drag the paddles instead of a D-pad
    $('keys').textContent = t({
      snake: 'Arrows or WASD steer. X or Space starts, Enter pauses.',
      duel: 'Alone: arrows or W/S. Two players: W/S left, arrows right. ←/→ on the title screen switch. X or Space starts, Enter pauses.',
      stack: '←/→ move, ↑ or X rotate, ↓ faster, Space or Z drop. Enter pauses.',
    }[name])
    setPaused(false)
  }
  function setMode(two) {
    twoPlayers = two
    $('mode').value = two ? '2' : '1'
  }
  function ui() {
    $('start').textContent = t(state === 'play' ? 'Restart' : 'Start')
    $('pause').textContent = t(paused ? 'Resume' : 'Pause')
  }

  // one button press, from any input: START pauses, A/B start a game, the rest goes to the game
  function onPress(p, b) {
    if (b === 'START') return paused ? setPaused(false) : state === 'play' ? setPaused(true) : begin()
    if (paused) return
    if (state === 'play') return game.press(p, b)
    if (state === 'over' && tick - overAt < 20) return // a late button press doesn't skip the score
    if (b === 'A' || b === 'B') return begin()
    if (b === 'SELECT') return pick(Object.keys(GAMES)[(Object.values(GAMES).indexOf(game) + 1) % 3])
    if (game === duel && state === 'title' && (b === 'LEFT' || b === 'RIGHT')) setMode(!twoPlayers)
  }
  function press(p, b, on) {
    if (!!held[p][b] === on) return
    held[p][b] = on
    if (on) onPress(p, b)
  }

  // --- keyboard: two players share it in the duel (W/S left, arrows right) ----------------------------
  const KEYS = {
    ArrowUp: 'UP', ArrowDown: 'DOWN', ArrowLeft: 'LEFT', ArrowRight: 'RIGHT', KeyW: 'UP', KeyS: 'DOWN', KeyA: 'LEFT', KeyD: 'RIGHT',
    KeyX: 'A', KeyZ: 'B', KeyY: 'B', Space: 'B', Enter: 'START', NumpadEnter: 'START', KeyP: 'START',
  }
  for (const type of ['keydown', 'keyup']) {
    document.addEventListener(type, (e) => {
      const b = KEYS[e.code]
      if (!b || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('select, input')) return
      e.preventDefault() // arrows would scroll, Space would click the focused button
      if (type === 'keydown') unlock()
      if (e.repeat) return
      press(game === duel && twoPlayers && e.code.startsWith('Arrow') ? 2 : 1, b, type === 'keydown')
    })
  }

  // --- touch gamepad (as on the Retro page) ------------------------------------------------------
  const buzz = () => navigator.vibrate?.(8)
  for (const btn of document.querySelectorAll('#pad [data-b]:not(.dpad *)')) {
    const set = (on) => (e) => {
      e.preventDefault()
      if (on) {
        unlock()
        buzz()
      }
      btn.classList.toggle('on', on)
      press(1, btn.dataset.b, on)
    }
    btn.addEventListener('pointerdown', set(true))
    for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) btn.addEventListener(ev, set(false))
  }
  const dpad = document.querySelector('.dpad')
  const dirs = { UP: false, DOWN: false, LEFT: false, RIGHT: false }
  function setDirs(next) {
    for (const k of Object.keys(dirs)) {
      const on = !!next[k]
      if (on === dirs[k]) continue
      dirs[k] = on
      if (on) buzz()
      dpad.querySelector(`[data-b="${k}"]`).classList.toggle('on', on)
      press(1, k, on)
    }
  }
  function thumb(e) { // the whole cross reads where the thumb is
    const r = dpad.getBoundingClientRect()
    const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5
    const ax = Math.abs(x), ay = Math.abs(y), dead = 0.1
    return { LEFT: x < -dead && ax > ay * 0.4, RIGHT: x > dead && ax > ay * 0.4,
             UP: y < -dead && ay > ax * 0.4, DOWN: y > dead && ay > ax * 0.4 }
  }
  dpad.addEventListener('pointerdown', (e) => { e.preventDefault(); unlock(); dpad.setPointerCapture(e.pointerId); setDirs(thumb(e)) })
  dpad.addEventListener('pointermove', (e) => { if (dpad.hasPointerCapture(e.pointerId)) setDirs(thumb(e)) })
  for (const ev of ['pointerup', 'pointercancel']) dpad.addEventListener(ev, () => setDirs({}))
  $('pad').addEventListener('contextmenu', (e) => e.preventDefault())

  // Paddle duel on a phone: drag up and down in the left or right half; a tap starts
  for (const z of document.querySelectorAll('[data-zone]')) {
    const player = () => (twoPlayers ? Number(z.dataset.zone) : 1)
    const follow = (e) => {
      const r = z.getBoundingClientRect()
      target[player()] = clamp((e.clientY - r.top) / r.height, 0, 1)
    }
    z.addEventListener('pointerdown', (e) => {
      e.preventDefault()
      unlock()
      z.setPointerCapture(e.pointerId)
      z.classList.add('on')
      if (state !== 'play') onPress(player(), 'A')
      follow(e)
    })
    z.addEventListener('pointermove', (e) => { if (z.hasPointerCapture(e.pointerId)) follow(e) })
    for (const ev of ['pointerup', 'pointercancel']) z.addEventListener(ev, () => { z.classList.remove('on'); target[player()] = null })
  }

  // controller mode: fullscreen, landscape, big buttons; the matrix is the screen
  async function setController(on) {
    document.body.classList.toggle('controller', on)
    if (on) {
      try {
        await document.documentElement.requestFullscreen?.({ navigationUI: 'hide' })
        await window.screen.orientation?.lock?.('landscape') // Android; iPhones: turn the phone yourself
      } catch { /* not supported: the layout works without */ }
    } else if (document.fullscreenElement) {
      document.exitFullscreen?.()
    }
  }
  $('ctrlmode').addEventListener('click', () => setController(true))
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement) document.body.classList.remove('controller')
  })
  for (const btn of document.querySelectorAll('[data-do]')) {
    btn.addEventListener('click', () => (btn.dataset.do === 'exit' ? setController(false) : setPaused(!paused)))
  }

  // gamepads with the standard layout, as on the Retro page: right/top face button = A, bottom/left = B
  const PAD = { 0: 'B', 2: 'B', 1: 'A', 3: 'A', 8: 'SELECT', 9: 'START', 12: 'UP', 13: 'DOWN', 14: 'LEFT', 15: 'RIGHT' }
  const padHeld = new Map()
  function pollGamepads() {
    for (const gp of navigator.getGamepads?.() ?? []) {
      if (!gp || gp.mapping !== 'standard' || gp.index > 1) continue
      const player = gp.index + 1
      const [x = 0, y = 0] = gp.axes
      const on = { UP: y < -0.5, DOWN: y > 0.5, LEFT: x < -0.5, RIGHT: x > 0.5 }
      for (const [i, name] of Object.entries(PAD)) on[name] = on[name] || !!gp.buttons[i]?.pressed
      for (const [name, pressed] of Object.entries(on)) {
        const key = `${player}:${name}`
        if (pressed === !!padHeld.get(key)) continue
        padHeld.set(key, pressed)
        press(player, name, pressed)
      }
    }
  }

  // --- page controls ------------------------------------------------------------------------------
  for (const b of document.querySelectorAll('[data-game]')) b.addEventListener('click', () => pick(b.dataset.game))
  $('mode').addEventListener('change', (e) => setMode(e.target.value === '2'))
  $('start').addEventListener('click', () => { unlock(); begin() })
  $('pause').addEventListener('click', () => setPaused(!paused))
  document.addEventListener('visibilitychange', () => { if (document.hidden && state === 'play' && !paused) setPaused(true) })

  // --- the loop: one game step, draw, send ------------------------------------------------------------
  Live.sizeCanvas(cv, W, H)
  const stream = Live.connect({
    stopWhenHidden: true,
    onSize(w, h) {
      if (w === W && h === H) return
      W = w
      H = h
      Live.sizeCanvas(cv, w, h)
      state = 'title' // a game laid out for the old size can't go on
      ui()
    },
  })
  pick('snake')

  Live.every(30, () => {
    if (document.hidden) return
    pollGamepads()
    if (!paused) {
      tick++
      if (state === 'play') game.update()
    }
    rect(0, 0, W, H, '#000')
    if (state === 'title') drawTitle()
    else if (state === 'over') drawOver()
    else game.draw()
    if (!paused) return void stream.send(ctx.getImageData(0, 0, W, H).data)
    rect((W >> 1) - 13, (H >> 1) - 5, 27, 11, '#000') // only on this page: the matrix shows its playlist
    center('PAUSE', (H >> 1) - 2, C.amber)
  })
})()
