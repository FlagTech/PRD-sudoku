"""Pure-tkinter Sudoku desktop application."""
import tkinter as tk
from tkinter import messagebox
import threading
import datetime
from copy import deepcopy

from sudoku_generator import generate_puzzle
import storage
from themes import THEMES

# ── Layout constants ────────────────────────────────────────
CELL  = 50               # pixels per grid cell
CS    = CELL * 9 + 4    # canvas size: 454 px
WIN_W = 500

FUI  = 'Microsoft YaHei UI'
FNUM = 'Segoe UI'

DIFF_NAMES  = {'easy':'簡單','medium':'中等','hard':'困難','expert':'專家'}
DIFF_COLORS = {'easy':'#16a34a','medium':'#d97706','hard':'#dc2626','expert':'#7c3aed'}
DIFF_DESCS  = {'easy':   '唯一值 · 隱藏單一',
               'medium': '數對 · 指向組',
               'hard':   'X-Wing · 劍魚形',
               'expert': '高階技巧 · 試探法'}


def fmt(s):
    m, ss = divmod(int(s), 60)
    return f'{m}:{ss:02d}'


# ── Canvas grid ─────────────────────────────────────────────
class SudokuGrid(tk.Canvas):
    NOTE_POS = [8, 25, 42]

    def __init__(self, parent, on_click, get_theme):
        super().__init__(parent, width=CS, height=CS,
                         highlightthickness=0, bd=0, cursor='hand2')
        self._on_click  = on_click
        self._get_theme = get_theme
        self._bgs   = {}
        self._nums  = {}
        self._notes = {}
        self._lines = []
        self._ov_rect = None
        self._ov_text = None
        self._build()
        self.bind('<Button-1>', self._click)

    def _build(self):
        t = self._get_theme()
        self.configure(bg=t['border_thick'])

        for r in range(9):
            for c in range(9):
                x1, y1, x2, y2 = self._coords(r, c)
                self._bgs[(r, c)] = self.create_rectangle(
                    x1, y1, x2, y2, fill=t['surface'], outline='')

        for i in range(10):
            thick = (i % 3 == 0)
            col   = t['border_thick'] if thick else t['border']
            w     = 3 if thick else 1
            x = y = 2 + i * CELL
            self._lines.append(self.create_line(x, 0, x, CS, fill=col, width=w))
            self._lines.append(self.create_line(0, y, CS, y, fill=col, width=w))

        for r in range(9):
            for c in range(9):
                x1, y1, *_ = self._coords(r, c)
                for n in range(1, 10):
                    nr, nc = (n - 1) // 3, (n - 1) % 3
                    nx = x1 + self.NOTE_POS[nc]
                    ny = y1 + self.NOTE_POS[nr]
                    self._notes[(r, c, n)] = self.create_text(
                        nx, ny, text='', font=(FNUM, 7), fill=t['note'])

        for r in range(9):
            for c in range(9):
                x1, y1, x2, y2 = self._coords(r, c)
                self._nums[(r, c)] = self.create_text(
                    (x1 + x2) // 2, (y1 + y2) // 2,
                    text='', font=(FNUM, 18, 'bold'), fill=t['given'])

        # Pause overlay items (always on top)
        self._ov_rect = self.create_rectangle(
            0, 0, CS, CS, fill='#0f111a', outline='', state='hidden')
        self._ov_text = self.create_text(
            CS // 2, CS // 2,
            text='⏸  遊戲暫停中\n\n點擊此處或按 Esc 繼續',
            font=(FUI, 14, 'bold'), fill='white',
            state='hidden', justify='center')

    def _coords(self, r, c):
        x1 = 2 + c * CELL
        y1 = 2 + r * CELL
        return x1, y1, x1 + CELL, y1 + CELL

    def _click(self, event):
        # If pause overlay is visible, resume instead of selecting a cell
        if self._ov_rect and self.itemcget(self._ov_rect, 'state') == 'normal':
            if self._resume_cb:
                self._resume_cb()
            return
        x, y = event.x - 2, event.y - 2
        c, r = x // CELL, y // CELL
        if 0 <= r < 9 and 0 <= c < 9:
            self._on_click(r, c)

    _resume_cb = None  # set by GameFrame

    def show_pause(self):
        self.itemconfigure(self._ov_rect, state='normal')
        self.itemconfigure(self._ov_text, state='normal')
        self.tag_raise(self._ov_rect)
        self.tag_raise(self._ov_text)

    def hide_pause(self):
        self.itemconfigure(self._ov_rect, state='hidden')
        self.itemconfigure(self._ov_text, state='hidden')

    # ── Full state redraw ───────────────────────────────────
    def draw_state(self, gf):
        t   = self._get_theme()
        sel = gf.selected
        sr, sc = sel if sel else (-1, -1)
        sv   = gf.board[sr][sc] if sel and gf.board[sr][sc] != 0 else 0
        sbr  = (sr // 3) * 3 if sel else -1
        sbc  = (sc // 3) * 3 if sel else -1

        for r in range(9):
            for c in range(9):
                val      = gf.board[r][c]
                notes    = gf.notes[r][c]
                is_giv   = gf.puzzle[r][c] != 0
                is_hint  = gf.is_hint[r][c]
                is_err   = (val != 0 and not is_giv and not is_hint
                            and val != gf.solution[r][c])
                in_cross = sel and (
                    r == sr or c == sc
                    or (r // 3 * 3 == sbr and c // 3 * 3 == sbc))

                # Background
                if sel and r == sr and c == sc:
                    bg = t['hl_selected']
                elif sel and sv and val == sv:
                    bg = t['hl_same']
                elif in_cross:
                    bg = t['hl_cross']
                elif is_err:
                    bg = t['error_bg']
                elif is_hint:
                    bg = t['hint_bg']
                else:
                    bg = t['surface']
                self.itemconfigure(self._bgs[(r, c)], fill=bg)

                is_sel = sel and r == sr and c == sc
                if val != 0:
                    if is_sel:
                        fg = t['hl_sel_fg']
                    elif is_giv:
                        fg = t['given']
                    elif is_hint:
                        fg = t['hint']
                    elif is_err:
                        fg = t['error']
                    else:
                        fg = t['user']
                    self.itemconfigure(self._nums[(r, c)], text=str(val), fill=fg)
                    for n in range(1, 10):
                        self.itemconfigure(self._notes[(r, c, n)], text='')
                elif notes:
                    self.itemconfigure(self._nums[(r, c)], text='')
                    nfg = t['hl_sel_fg'] if is_sel else t['note']
                    for n in range(1, 10):
                        self.itemconfigure(
                            self._notes[(r, c, n)],
                            text=str(n) if n in notes else '', fill=nfg)
                else:
                    self.itemconfigure(self._nums[(r, c)], text='')
                    for n in range(1, 10):
                        self.itemconfigure(self._notes[(r, c, n)], text='')

    def apply_theme(self, t):
        self.configure(bg=t['border_thick'])
        for i, lid in enumerate(self._lines):
            lnum  = i // 2
            thick = (lnum % 3 == 0)
            self.itemconfigure(lid,
                               fill=t['border_thick'] if thick else t['border'],
                               width=3 if thick else 1)


# ── Home screen ─────────────────────────────────────────────
class HomeFrame(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.rebuild()

    def rebuild(self):
        for w in self.winfo_children():
            w.destroy()
        t = self.app.theme()
        self.configure(bg=t['bg'])
        self._build(t)

    def _build(self, t):
        # ── Header ───────────────────────────────────────
        hdr = tk.Frame(self, bg=t['bg'], padx=20, pady=14)
        hdr.pack(fill='x')

        title_f = tk.Frame(hdr, bg=t['bg'])
        title_f.pack(side='left')
        tk.Label(title_f, text='數獨', font=(FUI, 36, 'bold'),
                 fg=t['primary'], bg=t['bg']).pack(side='left')
        tk.Label(title_f, text='Sudoku', font=(FNUM, 13),
                 fg=t['text_muted'], bg=t['bg']).pack(
                     side='left', padx=(8, 0), anchor='s', pady=4)

        tk.Button(hdr, text='🎨 主題', font=(FUI, 9, 'bold'),
                  fg=t['primary'], bg=t['primary_light'], relief='flat', bd=0,
                  padx=12, pady=6, cursor='hand2',
                  activebackground=t['primary_light'],
                  command=lambda: ThemeDialog(self, self.app)
                  ).pack(side='right', anchor='center')

        # ── Card (soft 1px border via bg frame) ──────────
        card_wrap = tk.Frame(self, bg=t['border'])
        card_wrap.pack(fill='x', padx=16, pady=(0, 12))
        card = tk.Frame(card_wrap, bg=t['surface'], padx=20, pady=16)
        card.pack(fill='x', padx=1, pady=1)

        # ── Daily challenge ───────────────────────────────
        streak = storage.get_streak().get('streak', 0)
        today  = datetime.date.today().strftime('%Y年%m月%d日')

        daily_f = tk.Frame(card, bg=t['primary'], cursor='hand2')
        daily_f.pack(fill='x', pady=(0, 14))

        inner = tk.Frame(daily_f, bg=t['primary'], padx=16, pady=12)
        inner.pack(fill='x')

        top_row = tk.Frame(inner, bg=t['primary'])
        top_row.pack(fill='x')
        tk.Label(top_row, text='📅 每日挑戰', font=(FUI, 12, 'bold'),
                 fg='white', bg=t['primary']).pack(side='left')
        if streak > 0:
            tk.Label(top_row, text=f' · 🔥 連續 {streak} 天', font=(FUI, 10),
                     fg='#fde68a', bg=t['primary']).pack(side='left')
        tk.Label(inner, text=today, font=(FUI, 9),
                 fg='#c8d8f8', bg=t['primary']).pack(anchor='w', pady=(2, 0))

        _daily_ws = ([daily_f, inner, top_row]
                     + list(top_row.winfo_children())
                     + list(inner.winfo_children()))
        for w in _daily_ws:
            w.bind('<Button-1>', lambda e: self.app.show_game('medium', 'daily'))

        # ── Continue last game ────────────────────────────
        saved = storage.get_save('current')
        if saved and saved.get('is_daily'):
            if saved.get('saved_date', '') != datetime.date.today().isoformat():
                saved = None  # stale daily save — ignore

        if saved:
            _diff  = saved.get('difficulty', 'medium')
            _daily = saved.get('is_daily', False)
            _time  = saved.get('time', 0)
            _errs  = saved.get('errors', 0)

            cont_wrap = tk.Frame(card, bg=t['border'])
            cont_wrap.pack(fill='x', pady=(0, 14))
            cont_f = tk.Frame(cont_wrap, bg=t['surface2'], cursor='hand2',
                              padx=14, pady=10)
            cont_f.pack(fill='x', padx=1, pady=1)
            cont_f.grid_columnconfigure(1, weight=1)

            tk.Label(cont_f, text='▶', font=(FNUM, 13, 'bold'),
                     fg=t['primary'], bg=t['surface2']
                     ).grid(row=0, column=0, rowspan=2, padx=(0, 12), sticky='w')

            tk.Label(cont_f, text='繼續上次遊戲', font=(FUI, 11, 'bold'),
                     fg=t['text'], bg=t['surface2']
                     ).grid(row=0, column=1, sticky='w')

            _parts = ['每日挑戰' if _daily else DIFF_NAMES.get(_diff, ''),
                      fmt(_time)]
            if _errs:
                _parts.append(f'✕ {_errs} 錯')
            tk.Label(cont_f, text='  ·  '.join(_parts), font=(FUI, 8),
                     fg=t['text_muted'], bg=t['surface2']
                     ).grid(row=1, column=1, sticky='w')

            tk.Label(cont_f,
                     text=('📅' if _daily else '') + DIFF_NAMES.get(_diff, ''),
                     font=(FUI, 9, 'bold'),
                     fg=DIFF_COLORS.get(_diff, t['primary']),
                     bg=t['surface2']
                     ).grid(row=0, column=2, rowspan=2, padx=(12, 0))

            for w in [cont_wrap, cont_f] + list(cont_f.winfo_children()):
                w.bind('<Button-1>', lambda e: self.app.continue_game())

        # ── Difficulty grid ───────────────────────────────
        tk.Label(card, text='開新遊戲', font=(FUI, 8, 'bold'),
                 fg=t['text_muted'], bg=t['surface']).pack(anchor='w', pady=(0, 6))

        dg = tk.Frame(card, bg=t['surface'])
        dg.pack(fill='x', pady=(0, 12))
        dg.columnconfigure(0, weight=1)
        dg.columnconfigure(1, weight=1)

        for i, d in enumerate(['easy', 'medium', 'hard', 'expert']):
            r_i, c_i = i // 2, i % 2
            # Outer wrapper = 1 px border via bg color
            outer = tk.Frame(dg, bg=t['border'])
            outer.grid(row=r_i, column=c_i, padx=4, pady=3, sticky='nsew')
            # Left accent stripe (4 px)
            tk.Frame(outer, bg=DIFF_COLORS[d], width=4).pack(
                side='left', fill='y')
            # Card body
            f = tk.Frame(outer, bg=t['surface2'], cursor='hand2',
                         padx=10, pady=8)
            f.pack(side='left', fill='both', expand=True, padx=1, pady=1)
            tk.Label(f, text=DIFF_NAMES[d], font=(FUI, 11, 'bold'),
                     fg=DIFF_COLORS[d], bg=t['surface2']).pack(anchor='w')
            tk.Label(f, text=DIFF_DESCS[d], font=(FUI, 8),
                     fg=t['text_muted'], bg=t['surface2']).pack(anchor='w')
            for w in [outer, f] + list(f.winfo_children()):
                w.bind('<Button-1>', lambda e, diff=d: self.app.show_game(diff))

        # ── Bottom buttons ────────────────────────────────
        sep = tk.Frame(card, bg=t['border'], height=1)
        sep.pack(fill='x', pady=(0, 8))
        lf = tk.Frame(card, bg=t['surface'])
        lf.pack(fill='x')
        lf.columnconfigure(0, weight=1)
        lf.columnconfigure(1, weight=1)
        for col, (txt, cmd) in enumerate([
            ('📋 遊玩紀錄', lambda: HistoryDialog(self, self.app)),
            ('🏆 生涯總覽', lambda: CareerDialog(self, self.app)),
        ]):
            tk.Button(lf, text=txt, font=(FUI, 9),
                      fg=t['text_muted'], bg=t['surface'], relief='flat', bd=0,
                      padx=8, pady=8, command=cmd, cursor='hand2',
                      activebackground=t['primary_light']
                      ).grid(row=0, column=col, padx=4, sticky='ew')


# ── Game screen ─────────────────────────────────────────────
class GameFrame(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self._timer_id = None
        self._loading  = None
        self._build_widgets()
        self._reset_state()

    # ── Widget construction (grid layout) ──────────────────
    def _build_widgets(self):
        t = self.app.theme()
        self.configure(bg=t['bg'])
        self.grid_columnconfigure(0, weight=1)

        # ── Row 0: Top bar ────────────────────────────────
        self._top = tk.Frame(self, bg=t['bg'], padx=14, pady=10)
        self._top.grid(row=0, column=0, sticky='ew')
        self._top.grid_columnconfigure(1, weight=1)

        self._back_btn = tk.Button(
            self._top, text='← 首頁', font=(FUI, 9, 'bold'),
            fg=t['primary'], bg=t['bg'], relief='flat', bd=0, padx=6, pady=4,
            activebackground=t['primary_light'],
            command=self.app.show_home, cursor='hand2')
        self._back_btn.grid(row=0, column=0, sticky='w')

        self._diff_lbl = tk.Label(self._top, text='', font=(FUI, 10, 'bold'),
                                  fg=t['text_muted'], bg=t['bg'])
        self._diff_lbl.grid(row=0, column=1)

        self._rbar = tk.Frame(self._top, bg=t['bg'])
        self._rbar.grid(row=0, column=2, sticky='e')

        self._timer_lbl = tk.Label(self._rbar, text='0:00', font=(FNUM, 12, 'bold'),
                                   fg=t['text'], bg=t['bg'], width=5, anchor='e')
        self._timer_lbl.pack(side='left')

        self._pause_btn = tk.Button(
            self._rbar, text='⏸', font=(FUI, 11),
            fg=t['text_muted'], bg=t['bg'], relief='flat', bd=0, padx=4,
            activebackground=t['primary_light'],
            command=self.toggle_pause, cursor='hand2')
        self._pause_btn.pack(side='left', padx=(2, 0))

        self._theme_btn = tk.Button(
            self._rbar, text='🎨', font=(FUI, 10),
            fg=t['text_muted'], bg=t['bg'], relief='flat', bd=0, padx=4,
            activebackground=t['primary_light'],
            command=lambda: ThemeDialog(self.app, self.app),
            cursor='hand2')
        self._theme_btn.pack(side='left', padx=(2, 0))

        # ── Row 1: Status bar ────────────────────────────
        self._status_bar = tk.Frame(self, bg=t['surface2'], padx=12, pady=5)
        self._status_bar.grid(row=1, column=0, sticky='ew')
        self._status_bar.grid_columnconfigure(1, weight=1)

        # Daily chip — visible only when playing daily challenge
        self._daily_lbl = tk.Label(
            self._status_bar, text='',
            font=(FUI, 8, 'bold'), fg='white', bg=t['primary'],
            padx=6, pady=1)
        self._daily_lbl.grid(row=0, column=0, sticky='w')

        self._err_lbl = tk.Label(self._status_bar, text='✕ 錯誤：0',
                                 font=(FUI, 9), fg=t['error'], bg=t['surface2'])
        self._err_lbl.grid(row=0, column=1)

        self._hint_lbl = tk.Label(self._status_bar, text='💡 提示：3',
                                  font=(FUI, 9), fg=t['text_muted'], bg=t['surface2'])
        self._hint_lbl.grid(row=0, column=2, sticky='e')

        # ── Row 2: Grid canvas ────────────────────────────
        self._grid_wrap = tk.Frame(self, bg=t['bg'])
        self._grid_wrap.grid(row=2, column=0, pady=(8, 4))

        self._grid_canvas = SudokuGrid(self._grid_wrap, self._on_cell_click, self.app.theme)
        self._grid_canvas.pack()
        self._grid_canvas._resume_cb = self.toggle_pause  # for overlay click

        # ── Row 3: Control buttons ────────────────────────
        self._ctrl = tk.Frame(self, bg=t['bg'], padx=14, pady=2)
        self._ctrl.grid(row=3, column=0, sticky='ew')
        self._ctrl.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self._ctrl_style = dict(
            font=(FUI, 9, 'bold'), relief='flat', bd=0,
            padx=4, pady=9, cursor='hand2')

        self._undo_btn  = self._ctrl_btn(self._ctrl, '↩\n撤回',   self.undo,          t)
        self._note_btn  = self._ctrl_btn(self._ctrl, '✏\n筆記',   self.toggle_note,   t)
        self._hint_btn2 = self._ctrl_btn(self._ctrl, '💡\n提示',   self.use_hint,      t)
        self._erase_btn = self._ctrl_btn(self._ctrl, '⌫\n清除',   self.erase_cell,    t)
        for i, b in enumerate([self._undo_btn, self._note_btn,
                                self._hint_btn2, self._erase_btn]):
            b.grid(row=0, column=i, padx=3, sticky='ew')

        # ── Row 4: Number pad ─────────────────────────────
        self._pad_f = tk.Frame(self, bg=t['bg'], padx=14)
        self._pad_f.grid(row=4, column=0, sticky='ew', pady=(4, 12))
        self._num_btns = []
        for i in range(9):
            btn = tk.Button(self._pad_f, text=str(i + 1),
                            font=(FNUM, 17, 'bold'),
                            fg='white', bg=t['primary'],
                            relief='flat', bd=0, cursor='hand2',
                            activebackground=t['primary_light'],
                            command=lambda n=i + 1: self.input_num(n))
            btn.pack(side='left', expand=True, fill='x', padx=2, ipady=8)
            self._num_btns.append(btn)

    def _ctrl_btn(self, parent, text, cmd, t):
        return tk.Button(parent, text=text, command=cmd,
                         fg=t['text'], bg=t['surface2'],
                         activebackground=t['primary_light'],
                         **self._ctrl_style)

    # ── State management ────────────────────────────────────
    def _reset_state(self):
        self.puzzle     = [[0]*9 for _ in range(9)]
        self.solution   = [[0]*9 for _ in range(9)]
        self.board      = [[0]*9 for _ in range(9)]
        self.notes      = [[set() for _ in range(9)] for _ in range(9)]
        self.is_hint    = [[False]*9 for _ in range(9)]
        self.errors     = 0
        self.time       = 0
        self.hints_left = 3
        self.note_mode  = False
        self.selected   = None
        self.history    = []
        self.paused     = False
        self.completed  = False
        self.difficulty = 'medium'
        self.is_daily   = False
        self._save_key  = 'current'

    def _save(self):
        if self.completed:
            storage.del_save('current')
            return
        data = {
            'puzzle':     self.puzzle,
            'solution':   self.solution,
            'board':      self.board,
            'notes':      [[list(s) for s in row] for row in self.notes],
            'is_hint':    self.is_hint,
            'errors':     self.errors,
            'time':       self.time,
            'hints_left': self.hints_left,
            'difficulty': self.difficulty,
            'is_daily':   self.is_daily,
            'saved_date': datetime.date.today().isoformat(),
            'history':    [
                {**h, 'prev_notes': list(h['prev_notes'])} for h in self.history
            ],
        }
        storage.set_save('current', data)

    def _restore(self, d):
        self.puzzle     = d['puzzle']
        self.solution   = d['solution']
        self.board      = d.get('board', d.get('grid', d['puzzle']))
        self.notes      = [[set(s) for s in row] for row in d['notes']]
        self.is_hint    = d['is_hint']
        self.errors     = d['errors']
        self.time       = d['time']
        self.hints_left = d['hints_left']
        self.difficulty = d['difficulty']
        self.is_daily   = d.get('is_daily', False)
        self.history    = [
            {**h, 'prev_notes': set(h['prev_notes'])} for h in d.get('history', [])
        ]
        self.note_mode  = False
        self.selected   = None
        self.paused     = False
        self.completed  = False

    # ── Game start ──────────────────────────────────────────
    def start_game(self, difficulty, mode='normal'):
        self._stop_timer()

        # ── Continue mode: restore from 'current' save ──
        if mode == 'continue':
            saved = storage.get_save('current')
            if not saved:
                return
            self._reset_state()
            self._restore(saved)
            self._save_key = 'current'
            self._refresh_ui()
            self._start_timer()
            return

        # ── Daily mode: resume today's daily if already saved ──
        if mode == 'daily':
            saved = storage.get_save('current')
            today = datetime.date.today().isoformat()
            if (saved and saved.get('is_daily')
                    and saved.get('saved_date') == today):
                self._reset_state()
                self._restore(saved)
                self._save_key = 'current'
                self._refresh_ui()
                self._start_timer()
                return

        # ── Normal / fresh daily: delete old save and generate ──
        storage.del_save('current')
        self._reset_state()
        self.difficulty = difficulty
        self.is_daily   = (mode == 'daily')
        self._save_key  = 'current'

        _is_daily = self.is_daily
        self._show_loading()
        def gen():
            if _is_daily:
                seed = int(datetime.date.today().strftime('%Y%m%d'))
                p, s = generate_puzzle('medium', seed=seed)
                diff = 'medium'
            else:
                p, s = generate_puzzle(difficulty)
                diff = difficulty
            self.after(0, lambda: self._on_generated(p, s, diff, _is_daily))

        threading.Thread(target=gen, daemon=True).start()

    def _on_generated(self, puzzle, solution, diff, is_daily=False):
        self._hide_loading()
        self._reset_state()
        self.puzzle     = puzzle
        self.solution   = solution
        self.difficulty = diff
        self.is_daily   = is_daily
        self._save_key  = 'current'
        self.board      = [row[:] for row in puzzle]
        self.notes      = [[set() for _ in range(9)] for _ in range(9)]
        self.is_hint    = [[False]*9 for _ in range(9)]
        self._refresh_ui()
        self._start_timer()
        self._save()

    def _show_loading(self):
        self._loading = tk.Toplevel(self.app)
        self._loading.title('')
        self._loading.resizable(False, False)
        self._loading.transient(self.app)
        self._loading.grab_set()
        t = self.app.theme()
        self._loading.configure(bg=t['surface'])
        tk.Label(self._loading, text='產生題目中…',
                 font=(FUI, 12), fg=t['text'], bg=t['surface'],
                 padx=30, pady=24).pack()
        self._loading.update_idletasks()
        x = self.app.winfo_x() + (self.app.winfo_width()  - 200) // 2
        y = self.app.winfo_y() + (self.app.winfo_height() -  70) // 2
        self._loading.geometry(f'200x70+{x}+{y}')

    def _hide_loading(self):
        if self._loading:
            try:
                self._loading.destroy()
            except Exception:
                pass
            self._loading = None

    # ── Timer ───────────────────────────────────────────────
    def _start_timer(self):
        self._stop_timer()
        self._tick()

    def _tick(self):
        if not self.paused and not self.completed:
            self.time += 1
            self._timer_lbl.configure(text=fmt(self.time))
            self._save()  # auto-save every second
        self._timer_id = self.after(1000, self._tick)

    def _stop_timer(self):
        if self._timer_id:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def deactivate(self):
        self._stop_timer()
        self._save()

    # ── UI refresh ──────────────────────────────────────────
    def _refresh_ui(self):
        t = self.app.theme()

        # Top centre label — show daily context when applicable
        if self.is_daily:
            self._diff_lbl.configure(
                text=f'📅 每日挑戰 · {DIFF_NAMES.get(self.difficulty, "")}')
        else:
            self._diff_lbl.configure(text=DIFF_NAMES.get(self.difficulty, ''))

        # Daily chip in status bar
        if self.is_daily:
            self._daily_lbl.configure(text='📅 每日', bg=t['primary'], fg='white')
        else:
            self._daily_lbl.configure(text='', bg=t['surface2'], fg=t['surface2'])

        self._err_lbl.configure(text=f'✕ 錯誤：{self.errors}')
        self._hint_lbl.configure(text=f'💡 提示：{self.hints_left}')
        self._pause_btn.configure(text='▶' if self.paused else '⏸')
        self._hint_btn2.configure(
            state='normal' if self.hints_left > 0 else 'disabled')

        # Note button highlight
        self._note_btn.configure(
            fg=t['primary'] if self.note_mode else t['text'],
            bg=t['primary_light'] if self.note_mode else t['surface2'])

        self._timer_lbl.configure(text=fmt(self.time))
        self._refresh_numpad()
        self._grid_canvas.draw_state(self)

    def _refresh_numpad(self):
        t = self.app.theme()
        for i, btn in enumerate(self._num_btns):
            n = i + 1
            done = sum(
                self.board[r][c] == n and self.solution[r][c] == n
                for r in range(9) for c in range(9)) >= 9
            btn.configure(state='disabled' if done else 'normal',
                          fg='#666' if done else 'white',
                          bg=t['primary'])

    # ── Cell selection ──────────────────────────────────────
    def _on_cell_click(self, r, c):
        if self.paused or self.completed:
            return
        self.selected = (r, c)
        self._grid_canvas.draw_state(self)

    # ── Input ───────────────────────────────────────────────
    def input_num(self, n):
        if not self.selected or self.paused or self.completed:
            return
        r, c = self.selected
        if self.puzzle[r][c] != 0:
            return

        snap = {'r': r, 'c': c,
                'prev_val': self.board[r][c],
                'prev_notes': set(self.notes[r][c]),
                'was_hint': self.is_hint[r][c]}
        self.history.append(snap)

        if self.note_mode:
            if self.board[r][c] == 0:
                ns = self.notes[r][c]
                if n in ns:
                    ns.discard(n)
                else:
                    ns.add(n)
        else:
            self.board[r][c]   = n
            self.notes[r][c]   = set()
            self.is_hint[r][c] = False
            if n != self.solution[r][c]:
                self.errors += 1
                self._err_lbl.configure(text=f'✕ 錯誤：{self.errors}')

        self._grid_canvas.draw_state(self)
        self._refresh_numpad()
        self._save()  # auto-save on every fill
        if not self.note_mode:
            self._check_completion()

    def erase_cell(self):
        if not self.selected or self.paused or self.completed:
            return
        r, c = self.selected
        if self.puzzle[r][c] != 0:
            return
        if self.board[r][c] == 0 and not self.notes[r][c]:
            return
        snap = {'r': r, 'c': c,
                'prev_val': self.board[r][c],
                'prev_notes': set(self.notes[r][c]),
                'was_hint': self.is_hint[r][c]}
        self.history.append(snap)
        self.board[r][c]   = 0
        self.notes[r][c]   = set()
        self.is_hint[r][c] = False
        self._grid_canvas.draw_state(self)
        self._refresh_numpad()
        self._save()

    # ── Note mode ───────────────────────────────────────────
    def toggle_note(self):
        self.note_mode = not self.note_mode
        t = self.app.theme()
        self._note_btn.configure(
            fg=t['primary'] if self.note_mode else t['text'],
            bg=t['primary_light'] if self.note_mode else t['surface2'])

    # ── Hint ────────────────────────────────────────────────
    def use_hint(self):
        if self.hints_left <= 0 or self.paused or self.completed:
            return
        import random
        empties = [(r, c) for r in range(9) for c in range(9)
                   if self.board[r][c] == 0]
        if not empties:
            return
        r, c = random.choice(empties)
        snap = {'r': r, 'c': c,
                'prev_val': 0, 'prev_notes': set(self.notes[r][c]),
                'was_hint': False}
        self.history.append(snap)
        self.board[r][c]    = self.solution[r][c]
        self.notes[r][c]    = set()
        self.is_hint[r][c]  = True
        self.hints_left    -= 1
        self.selected = (r, c)
        self._hint_lbl.configure(text=f'💡 提示：{self.hints_left}')
        self._hint_btn2.configure(
            state='normal' if self.hints_left > 0 else 'disabled')
        self._grid_canvas.draw_state(self)
        self._refresh_numpad()
        self._save()
        self._check_completion()

    # ── Undo ────────────────────────────────────────────────
    def undo(self):
        if not self.history or self.paused or self.completed:
            return
        snap = self.history.pop()
        r, c = snap['r'], snap['c']
        self.board[r][c]    = snap['prev_val']
        self.notes[r][c]    = snap['prev_notes']
        self.is_hint[r][c]  = snap['was_hint']
        self.selected = (r, c)
        self._grid_canvas.draw_state(self)
        self._refresh_numpad()
        self._save()

    # ── Pause ───────────────────────────────────────────────
    def toggle_pause(self):
        if self.completed:
            return
        self.paused = not self.paused
        self._pause_btn.configure(text='▶' if self.paused else '⏸')
        if self.paused:
            self._grid_canvas.show_pause()   # obscure the puzzle
        else:
            self._grid_canvas.hide_pause()

    # ── Completion ──────────────────────────────────────────
    def _check_completion(self):
        for r in range(9):
            for c in range(9):
                if self.board[r][c] != self.solution[r][c]:
                    return
        self.completed = True
        self._stop_timer()
        storage.add_record({
            'difficulty': self.difficulty,
            'time':       self.time,
            'errors':     self.errors,
            'is_daily':   self.is_daily,
            'date':       datetime.date.today().strftime('%Y/%m/%d'),
            'ts':         datetime.datetime.now().isoformat(),
        })
        if self.is_daily:
            storage.update_streak()
        storage.del_save(self._save_key)
        # Show clear victory popup
        VictoryDialog(self.app, self)

    # ── Keyboard ────────────────────────────────────────────
    def on_key(self, event):
        k = event.keysym
        if k == 'Escape':
            self.toggle_pause()
            return
        if self.paused or self.completed:
            return
        if (event.state & 0x4) and k.lower() == 'z':
            self.undo()
            return
        if k.lower() == 'n':
            self.toggle_note()
            return
        if k in ('Delete', 'BackSpace'):
            self.erase_cell()
            return
        if k in ('Up', 'Down', 'Left', 'Right'):
            if not self.selected:
                self.selected = (0, 0)
            r, c = self.selected
            d = {'Up':(-1,0),'Down':(1,0),'Left':(0,-1),'Right':(0,1)}
            dr, dc = d[k]
            self.selected = (max(0, min(8, r+dr)), max(0, min(8, c+dc)))
            self._grid_canvas.draw_state(self)
            return
        if k.isdigit() and '1' <= k <= '9':
            self.input_num(int(k))

    # ── Theme refresh ───────────────────────────────────────
    def apply_theme(self):
        t = self.app.theme()
        self.configure(bg=t['bg'])
        self._top.configure(bg=t['bg'])
        self._rbar.configure(bg=t['bg'])
        self._grid_wrap.configure(bg=t['bg'])
        self._ctrl.configure(bg=t['bg'])
        self._pad_f.configure(bg=t['bg'])
        self._back_btn.configure(fg=t['primary'], bg=t['bg'],
                                 activebackground=t['primary_light'])
        self._diff_lbl.configure(fg=t['text_muted'], bg=t['bg'])
        self._timer_lbl.configure(fg=t['text'], bg=t['bg'])
        self._pause_btn.configure(fg=t['text_muted'], bg=t['bg'])
        self._theme_btn.configure(fg=t['text_muted'], bg=t['bg'],
                                  activebackground=t['primary_light'])
        self._status_bar.configure(bg=t['surface2'])
        if self.is_daily:
            self._daily_lbl.configure(fg='white', bg=t['primary'])
        else:
            self._daily_lbl.configure(fg=t['surface2'], bg=t['surface2'])
        self._err_lbl.configure(fg=t['error'], bg=t['surface2'])
        self._hint_lbl.configure(fg=t['text_muted'], bg=t['surface2'])
        for btn in [self._undo_btn, self._erase_btn, self._hint_btn2]:
            btn.configure(fg=t['text'], bg=t['surface2'],
                          activebackground=t['primary_light'])
        self._note_btn.configure(
            fg=t['primary'] if self.note_mode else t['text'],
            bg=t['primary_light'] if self.note_mode else t['surface2'])
        for btn in self._num_btns:
            btn.configure(bg=t['primary'], activebackground=t['primary_light'])
        self._grid_canvas.apply_theme(t)
        self._grid_canvas.draw_state(self)


# ── Victory popup ────────────────────────────────────────────
class VictoryDialog(tk.Toplevel):
    def __init__(self, app, gf):
        super().__init__(app)
        self.title('完成！')
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        t = app.theme()
        self.configure(bg=t['surface'])

        # Body
        body = tk.Frame(self, bg=t['surface'], padx=36, pady=30)
        body.pack()

        tk.Label(body, text='🎉', font=(FUI, 40), bg=t['surface']).pack()
        tk.Label(body, text='恭喜完成！', font=(FUI, 18, 'bold'),
                 fg=t['text'], bg=t['surface']).pack(pady=(6, 2))

        diff_str = DIFF_NAMES.get(gf.difficulty, '')
        daily_str = '  ·  每日挑戰' if gf.is_daily else ''
        tk.Label(body, text=f'{diff_str}{daily_str}', font=(FUI, 10),
                 fg=t['text_muted'], bg=t['surface']).pack()

        # Stats card
        sc = tk.Frame(body, bg=t['surface2'], padx=24, pady=14)
        sc.pack(fill='x', pady=16)
        sc.columnconfigure(0, weight=1)
        sc.columnconfigure(1, weight=1)

        for col, (icon, val, lbl) in enumerate([
            ('⏱', fmt(gf.time), '完成時間'),
            ('✕', str(gf.errors), '錯誤次數'),
        ]):
            tk.Label(sc, text=icon, font=(FUI, 18), bg=t['surface2']).grid(
                row=0, column=col, pady=(0, 2))
            tk.Label(sc, text=val, font=(FNUM, 22, 'bold'),
                     fg=t['primary'], bg=t['surface2']).grid(row=1, column=col)
            tk.Label(sc, text=lbl, font=(FUI, 8),
                     fg=t['text_muted'], bg=t['surface2']).grid(row=2, column=col)

        # Buttons
        btn_f = tk.Frame(body, bg=t['surface'])
        btn_f.pack(fill='x')
        btn_f.columnconfigure(0, weight=1)
        btn_f.columnconfigure(1, weight=1)

        tk.Button(btn_f, text='再來一局',
                  font=(FUI, 10, 'bold'), fg=t['primary'],
                  bg=t['primary_light'], relief='flat', bd=0,
                  padx=12, pady=10, cursor='hand2',
                  activebackground=t['primary_light'],
                  command=lambda: (self.destroy(),
                                   app.show_game(gf.difficulty))
                  ).grid(row=0, column=0, padx=4, sticky='ew')

        tk.Button(btn_f, text='返回首頁',
                  font=(FUI, 10, 'bold'), fg='white',
                  bg=t['primary'], relief='flat', bd=0,
                  padx=12, pady=10, cursor='hand2',
                  activebackground=t['primary'],
                  command=lambda: (self.destroy(), app.show_home())
                  ).grid(row=0, column=1, padx=4, sticky='ew')

        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = app.winfo_x() + (app.winfo_width()  - w) // 2
        y = app.winfo_y() + (app.winfo_height() - h) // 2
        self.geometry(f'{w}x{h}+{x}+{y}')
        self.protocol('WM_DELETE_WINDOW', lambda: (self.destroy(), app.show_home()))


# ── Dialogs ──────────────────────────────────────────────────
class _BaseDialog(tk.Toplevel):
    def __init__(self, parent, app, title, w, h):
        super().__init__(parent)
        self.app = app
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        t = app.theme()
        self.configure(bg=t['bg'])
        self.update_idletasks()
        x = app.winfo_x() + (app.winfo_width()  - w) // 2
        y = app.winfo_y() + (app.winfo_height() - h) // 2
        self.geometry(f'{w}x{h}+{x}+{y}')

        hdr = tk.Frame(self, bg=t['surface'], padx=16, pady=10)
        hdr.pack(fill='x')
        tk.Label(hdr, text=title, font=(FUI, 12, 'bold'),
                 fg=t['text'], bg=t['surface']).pack(side='left')
        tk.Button(hdr, text='✕', font=(FUI, 11), fg=t['text_muted'],
                  bg=t['surface'], relief='flat', bd=0, cursor='hand2',
                  activebackground=t['surface2'],
                  command=self.destroy).pack(side='right')
        tk.Frame(self, bg=t['border'], height=1).pack(fill='x')


class ThemeDialog(_BaseDialog):
    def __init__(self, parent, app):
        super().__init__(parent, app, '🎨 選擇主題', 260, 224)
        t = app.theme()
        body = tk.Frame(self, bg=t['bg'], padx=16, pady=12)
        body.pack(fill='both', expand=True)

        DOTS = {'default':'#5c6bc0','dark':'#818cf8','ocean':'#0284c7','forest':'#16a34a'}
        for name, theme in THEMES.items():
            row = tk.Frame(body, bg=t['bg'], cursor='hand2', pady=3)
            row.pack(fill='x')
            cv = tk.Canvas(row, width=20, height=20, bg=t['bg'], highlightthickness=0)
            cv.pack(side='left', padx=(0, 10))
            cv.create_oval(2, 2, 18, 18, fill=DOTS[name], outline='')
            lbl = tk.Label(row, text=theme['name'], font=(FUI, 11),
                           fg=t['primary'] if name == app.theme_name() else t['text'],
                           bg=t['bg'])
            lbl.pack(side='left')
            for w in [row, cv, lbl]:
                w.bind('<Button-1>', lambda e, n=name: (app.set_theme(n), self.destroy()))


class HistoryDialog(_BaseDialog):
    def __init__(self, parent, app):
        super().__init__(parent, app, '📋 遊玩紀錄', 420, 500)
        t = app.theme()
        self._filter = 'all'

        chip_f = tk.Frame(self, bg=t['bg'], padx=12, pady=8)
        chip_f.pack(fill='x')
        self._chips = {}
        for lbl, key in [('全部','all'),('簡單','easy'),('中等','medium'),
                          ('困難','hard'),('專家','expert'),('每日','daily')]:
            b = tk.Button(chip_f, text=lbl, font=(FUI, 8),
                          relief='flat', bd=0, padx=8, pady=4, cursor='hand2',
                          command=lambda k=key: self._set_filter(k))
            b.pack(side='left', padx=2)
            self._chips[key] = b

        frm = tk.Frame(self, bg=t['bg'])
        frm.pack(fill='both', expand=True, padx=12, pady=(0, 12))
        self._cv = tk.Canvas(frm, bg=t['bg'], highlightthickness=0)
        sb = tk.Scrollbar(frm, orient='vertical', command=self._cv.yview)
        self._cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self._cv.pack(side='left', fill='both', expand=True)
        self._inner = tk.Frame(self._cv, bg=t['bg'])
        wid = self._cv.create_window((0, 0), window=self._inner, anchor='nw')
        self._inner.bind('<Configure>',
                         lambda e: self._cv.configure(scrollregion=self._cv.bbox('all')))
        self._cv.bind('<Configure>',
                      lambda e: self._cv.itemconfigure(wid, width=e.width))
        self._set_filter('all')

    def _set_filter(self, key):
        self._filter = key
        t = self.app.theme()
        for k, b in self._chips.items():
            b.configure(
                bg=t['primary_light'] if k == key else t['surface2'],
                fg=t['primary'] if k == key else t['text'])
        self._render()

    def _render(self):
        t = self.app.theme()
        for w in self._inner.winfo_children():
            w.destroy()
        records = storage.get_records()
        if self._filter == 'daily':
            filtered = [r for r in records if r.get('is_daily')]
        elif self._filter == 'all':
            filtered = records
        else:
            filtered = [r for r in records
                        if r.get('difficulty') == self._filter and not r.get('is_daily')]
        filtered = list(reversed(filtered))

        if not filtered:
            tk.Label(self._inner, text='尚無紀錄', font=(FUI, 11),
                     fg=t['text_muted'], bg=t['bg'], pady=24).pack()
            return

        for rec in filtered:
            row = tk.Frame(self._inner, bg=t['surface'], pady=8, padx=14)
            row.pack(fill='x', pady=2)
            row.grid_columnconfigure(2, weight=1)
            diff = rec.get('difficulty', 'medium')
            tk.Label(row, text=DIFF_NAMES.get(diff, diff),
                     font=(FUI, 9, 'bold'),
                     fg=DIFF_COLORS.get(diff, t['text']),
                     bg=t['surface']).grid(row=0, column=0, sticky='w')
            if rec.get('is_daily'):
                tk.Label(row, text=' 每日', font=(FUI, 8),
                         fg=t['primary'], bg=t['surface']).grid(row=0, column=1, sticky='w')
            tk.Label(row, text=rec.get('date', ''), font=(FUI, 8),
                     fg=t['text_muted'], bg=t['surface']).grid(
                row=1, column=0, columnspan=2, sticky='w')
            tk.Label(row, text=fmt(rec.get('time', 0)),
                     font=(FNUM, 14, 'bold'), fg=t['text'],
                     bg=t['surface']).grid(row=0, column=3, rowspan=2, sticky='e', padx=(12, 0))
            tk.Label(row, text=f"✕ {rec.get('errors', 0)}", font=(FUI, 8),
                     fg=t['text_muted'], bg=t['surface']).grid(
                row=1, column=3, sticky='e', padx=(12, 0))


class CareerDialog(_BaseDialog):
    def __init__(self, parent, app):
        super().__init__(parent, app, '🏆 生涯總覽', 420, 480)
        t = app.theme()
        body = tk.Frame(self, bg=t['bg'], padx=16, pady=12)
        body.pack(fill='both', expand=True)

        records = storage.get_records()
        gf = tk.Frame(body, bg=t['bg'])
        gf.pack(fill='x', pady=(0, 12))
        gf.columnconfigure(0, weight=1)
        gf.columnconfigure(1, weight=1)

        for i, diff in enumerate(['easy', 'medium', 'hard', 'expert']):
            dr   = [x for x in records if x.get('difficulty') == diff]
            best = min((x['time'] for x in dr), default=None)
            zero = sum(1 for x in dr if x.get('errors', 0) == 0)
            r_i, c_i = i // 2, i % 2
            card = tk.Frame(gf, bg=t['surface'], padx=14, pady=10)
            card.grid(row=r_i, column=c_i, padx=4, pady=4, sticky='nsew')
            tk.Label(card, text=DIFF_NAMES[diff], font=(FUI, 9, 'bold'),
                     fg=DIFF_COLORS[diff], bg=t['surface']).pack(anchor='w')
            tk.Label(card, text=fmt(best) if best is not None else '—',
                     font=(FNUM, 20, 'bold'), fg=t['primary'],
                     bg=t['surface']).pack(anchor='w')
            tk.Label(card, text='最佳時間', font=(FUI, 7),
                     fg=t['text_muted'], bg=t['surface']).pack(anchor='w')
            tk.Label(card, text=f'完成 {len(dr)} 局  ·  零錯 {zero}',
                     font=(FUI, 8), fg=t['text_muted'],
                     bg=t['surface']).pack(anchor='w', pady=(4, 0))

        tf = tk.Frame(body, bg=t['primary_light'], padx=12, pady=12)
        tf.pack(fill='x')
        tf.columnconfigure(0, weight=1)
        tf.columnconfigure(1, weight=1)
        tf.columnconfigure(2, weight=1)
        streak = storage.get_streak()
        for col, (val, lbl) in enumerate([
            (len(records),                             '總完成局數'),
            (sum(1 for r in records if r.get('errors',0) == 0), '零錯誤'),
            (streak.get('streak', 0),                 '每日連續天數'),
        ]):
            tk.Label(tf, text=str(val), font=(FNUM, 22, 'bold'),
                     fg=t['primary'], bg=t['primary_light']).grid(row=0, column=col)
            tk.Label(tf, text=lbl, font=(FUI, 8),
                     fg=t['text_muted'], bg=t['primary_light']).grid(row=1, column=col)


# ── Main application ─────────────────────────────────────────
class SudokuApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('數獨')
        self.resizable(False, False)

        self._theme_name = storage.get_settings().get('theme', 'default')
        t = self.theme()
        self.configure(bg=t['bg'])

        cont = tk.Frame(self, bg=t['bg'])
        cont.pack(fill='both', expand=True)
        cont.grid_rowconfigure(0, weight=1)
        cont.grid_columnconfigure(0, weight=1)
        self._cont = cont

        self.home_f = HomeFrame(cont, self)
        self.game_f = GameFrame(cont, self)
        for f in (self.home_f, self.game_f):
            f.grid(row=0, column=0, sticky='nsew')

        self._active = 'home'
        self.bind('<KeyPress>', self._key)
        self.show_home()

    def theme(self):
        return THEMES[self._theme_name]

    def theme_name(self):
        return self._theme_name

    def set_theme(self, name):
        self._theme_name = name
        storage.save_settings({'theme': name})
        t = self.theme()
        self.configure(bg=t['bg'])
        self._cont.configure(bg=t['bg'])
        if self._active == 'home':
            self.home_f.rebuild()
        else:
            self.game_f.apply_theme()

    def show_home(self):
        self._active = 'home'
        self.game_f.deactivate()
        self.home_f.rebuild()
        self.home_f.tkraise()
        self.geometry(f'{WIN_W}x620')

    def show_game(self, difficulty, mode='normal'):
        self._active = 'game'
        self.game_f.apply_theme()
        self.game_f.tkraise()
        self.geometry(f'{WIN_W}x720')
        self.game_f.start_game(difficulty, mode)

    def continue_game(self):
        self._active = 'game'
        self.game_f.apply_theme()
        self.game_f.tkraise()
        self.geometry(f'{WIN_W}x720')
        self.game_f.start_game('', mode='continue')

    def _key(self, event):
        if self._active == 'game':
            self.game_f.on_key(event)
