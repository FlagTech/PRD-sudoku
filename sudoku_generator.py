"""
Sudoku puzzle generator with:
  - MRV heuristic + backtracking (fast generation)
  - Constraint-propagation (naked + hidden singles) for difficulty grading
"""
import random
from copy import deepcopy


# ── Internal helpers ────────────────────────────────────────

def _fill_box(grid, row, col, rng):
    nums = list(range(1, 10))
    rng.shuffle(nums)
    for i, r in enumerate(range(row, row + 3)):
        for j, c in enumerate(range(col, col + 3)):
            grid[r][c] = nums[i * 3 + j]


def _candidates(grid, r, c):
    used = set(grid[r])
    used |= {grid[i][c] for i in range(9)}
    br, bc = (r // 3) * 3, (c // 3) * 3
    for dr in range(3):
        for dc in range(3):
            used.add(grid[br + dr][bc + dc])
    return set(range(1, 10)) - used


def _mrv_cell(grid):
    """Return the empty cell with fewest candidates (MRV heuristic)."""
    best, best_n = None, 10
    for r in range(9):
        for c in range(9):
            if grid[r][c] == 0:
                cands = _candidates(grid, r, c)
                if len(cands) < best_n:
                    best_n = len(cands)
                    best = (r, c, cands)
                    if best_n == 1:
                        return best
    return best


def _fill_solve(grid, rng):
    """Fill grid with a random valid solution using MRV + backtracking."""
    cell = _mrv_cell(grid)
    if cell is None:
        return True
    r, c, cands = cell
    if not cands:
        return False
    nums = list(cands)
    rng.shuffle(nums)
    for n in nums:
        grid[r][c] = n
        if _fill_solve(grid, rng):
            return True
        grid[r][c] = 0
    return False


def _count_solutions(grid, limit=2):
    """Count solutions up to `limit` (uses MRV for speed)."""
    cell = _mrv_cell(grid)
    if cell is None:
        return 1
    r, c, cands = cell
    if not cands:
        return 0
    count = 0
    for n in cands:
        grid[r][c] = n
        count += _count_solutions(grid, limit)
        grid[r][c] = 0
        if count >= limit:
            break
    return count


def _gen_solution(rng):
    grid = [[0] * 9 for _ in range(9)]
    for box in range(3):
        _fill_box(grid, box * 3, box * 3, rng)
    _fill_solve(grid, rng)
    return grid


# ── Constraint-propagation difficulty grader ────────────────

def _cp_solve_count(puzzle):
    """
    Apply naked singles + hidden singles repeatedly.
    Returns the number of cells still empty afterward (0 = fully solved).
    """
    grid = [row[:] for row in puzzle]

    def _cands(r, c):
        used = set(grid[r])
        used.update(grid[i][c] for i in range(9))
        br, bc = (r // 3) * 3, (c // 3) * 3
        for dr in range(3):
            for dc in range(3):
                used.add(grid[br + dr][bc + dc])
        return set(range(1, 10)) - used

    changed = True
    while changed:
        changed = False
        cands = {(r, c): _cands(r, c)
                 for r in range(9) for c in range(9) if grid[r][c] == 0}

        # Naked singles
        for (r, c), cs in list(cands.items()):
            if len(cs) == 1:
                grid[r][c] = next(iter(cs))
                cands.pop((r, c), None)
                changed = True
        if changed:
            continue

        # Hidden singles: rows, columns, boxes
        for n in range(1, 10):
            for i in range(9):
                for unit in (
                    [(i, c) for c in range(9)],
                    [(r, i) for r in range(9)],
                ):
                    pos = [(r, c) for r, c in unit
                           if (r, c) in cands and n in cands[(r, c)]]
                    if len(pos) == 1:
                        r, c = pos[0]
                        grid[r][c] = n
                        cands.pop((r, c), None)
                        changed = True

            for br in range(0, 9, 3):
                for bc in range(0, 9, 3):
                    pos = [(br + dr, bc + dc)
                           for dr in range(3) for dc in range(3)
                           if (br + dr, bc + dc) in cands
                           and n in cands[(br + dr, bc + dc)]]
                    if len(pos) == 1:
                        r, c = pos[0]
                        grid[r][c] = n
                        cands.pop((r, c), None)
                        changed = True

    return sum(1 for r in range(9) for c in range(9) if grid[r][c] == 0)


def grade_difficulty(puzzle):
    """
    Grade by blank count (primary) + CP ratio (secondary for expert detection).
    Blank counts map to: easy ≤36, medium ≤47, hard ≤55, expert >55.
    If CP solver gets truly stuck (>50% of blanks remain), force expert.
    """
    total = sum(1 for r in range(9) for c in range(9) if puzzle[r][c] == 0)
    if total == 0:
        return 'easy'
    remaining = _cp_solve_count(puzzle)
    if remaining / total > 0.50:
        return 'expert'
    if total <= 36:
        return 'easy'
    elif total <= 47:
        return 'medium'
    elif total <= 55:
        return 'hard'
    else:
        return 'expert'


# ── Raw puzzle generator (blank-count target) ────────────────

def _gen_raw(rng, difficulty):
    """Generate a puzzle removing cells to reach the target given-cell count."""
    ranges = {
        'easy':   (45, 51),   # 30–36 blanks
        'medium': (34, 44),   # 37–47 blanks
        'hard':   (26, 33),   # 48–55 blanks
        'expert': (18, 25),   # 56–63 blanks
    }
    lo, hi = ranges.get(difficulty, (36, 45))
    target = rng.randint(lo, hi)

    solution = _gen_solution(rng)
    puzzle = deepcopy(solution)

    cells = list(range(81))
    rng.shuffle(cells)

    givens = 81
    for idx in cells:
        if givens <= target:
            break
        r, c = idx // 9, idx % 9
        val = puzzle[r][c]
        puzzle[r][c] = 0
        test = deepcopy(puzzle)
        if _count_solutions(test, limit=2) == 1:
            givens -= 1
        else:
            puzzle[r][c] = val

    return puzzle, solution


# ── Public API ───────────────────────────────────────────────

def generate_puzzle(difficulty='medium', seed=None):
    """
    Generate a Sudoku puzzle.

    Uses MRV heuristic + backtracking to ensure a unique solution.
    Grades each attempt with a constraint-propagation solver and retries
    until the grade matches the requested difficulty (up to 6 attempts).
    Seeded calls (daily challenge) skip grading for reproducibility.
    """
    rng = random.Random(seed)

    if seed is not None:
        # Daily challenge: reproducible, skip grade retry
        return _gen_raw(rng, difficulty)

    # Try up to 6 times to get the correct difficulty grade
    last_puzzle, last_solution = None, None
    for _ in range(6):
        puzzle, solution = _gen_raw(rng, difficulty)
        last_puzzle, last_solution = puzzle, solution
        if grade_difficulty(puzzle) == difficulty:
            return puzzle, solution
        rng = random.Random(rng.random())   # vary seed for next attempt

    return last_puzzle, last_solution       # best effort
