import json
import datetime
from pathlib import Path

_DIR = Path.home() / '.sudoku_desktop'
_DIR.mkdir(exist_ok=True)


def _load(name, default):
    try:
        return json.loads((_DIR / name).read_text(encoding='utf-8'))
    except Exception:
        return default


def _dump(name, data):
    (_DIR / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def get_records():
    return _load('records.json', [])


def add_record(rec):
    records = get_records()
    records.append(rec)
    _dump('records.json', records)


def get_save(key):
    return _load(f'save_{key}.json', None)


def set_save(key, data):
    _dump(f'save_{key}.json', data)


def del_save(key):
    p = _DIR / f'save_{key}.json'
    if p.exists():
        p.unlink()


def get_streak():
    return _load('streak.json', {'streak': 0, 'last': ''})


def update_streak():
    today = datetime.date.today().isoformat()
    data = get_streak()
    if data.get('last') == today:
        return data['streak']
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    data['streak'] = data['streak'] + 1 if data.get('last') == yesterday else 1
    data['last'] = today
    _dump('streak.json', data)
    return data['streak']


def get_settings():
    return _load('settings.json', {'theme': 'default'})


def save_settings(data):
    _dump('settings.json', data)
