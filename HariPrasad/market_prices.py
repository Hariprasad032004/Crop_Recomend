"""District/product price history and chronologically tested short-term models.

No manually supplied target prices, MSP floors or forced percentage corrections.
Same-day quotes are observations; forecasts use only earlier reporting days.
"""
import gzip
import pickle
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from statistics import median

import numpy as np
from live_config import DATA, DISTRICT_NAMES, key, now_ist
from live_data import read_json, save_json, normalize_daily
from price_policy import review_record, price_problem

IDENTITY = ('crop', 'district', 'commodity', 'variety', 'grade')
PADDY = {'paddy', 'paddycommon', 'paddydhancommon', 'paddydhanbasmati'}
MODEL_DIR = Path(__file__).resolve().parent / 'models' / 'district_prices'


@lru_cache(maxsize=4)
def _history_index(root, history_mtime, reviewed_mtime):
    grouped = defaultdict(list)
    for name in ('price_history.json', 'reviewed_prices.json'):
        for row in read_json(Path(root)/name, {}).get('records', []):
            grouped[row.get('crop')].append(row)
    return grouped


def history_for_crop(root, crop):
    paths = [Path(root)/name for name in ('price_history.json','reviewed_prices.json')]
    stamps = [p.stat().st_mtime_ns if p.exists() else 0 for p in paths]
    return _history_index(str(Path(root).resolve()), *stamps).get(crop, [])


def product_key(row):
    return tuple(key(row.get(k, '')) for k in IDENTITY)


def usable(row):
    try:
        return (row['district'] in DISTRICT_NAMES.values()
                and review_record(row)['eligible']
                and 0 < float(row['min_price']) <= float(row['modal_price']) <= float(row['max_price'])
                and date.fromisoformat(row['date']) <= now_ist().date()
                and (row['crop'] != 'Rice' or key(row['commodity']) in PADDY))
    except (ValueError, KeyError, TypeError):
        return False


def merge_history(records, root=DATA):
    path = Path(root) / 'price_history.json'
    old = read_json(path, {}).get('records', [])
    unique = {tuple(r.get(k, '') for k in (*IDENTITY, 'date', 'market')): r for r in old + records}
    result = {'updated_at': now_ist().isoformat(), 'records': list(unique.values())}
    save_json(path, result)
    return result


def rebuild_history(root=DATA):
    """Re-screen original archived payloads so corrected crop aliases take effect."""
    records = []
    raw_dir = Path(root) / 'raw'
    files = sorted(raw_dir.glob('daily_*.json')) + sorted((raw_dir / 'daily_history').glob('*.json'))
    truncated = []
    for path in files:
        raw = read_json(path, {})
        rows, _ = normalize_daily(raw, provider_unit='INR/quintal')
        if int(raw.get('meta', {}).get('total', 0)) > len(raw.get('data', raw.get('records', []))):
            truncated.append(path.name)
        for row in rows:
            row.update(source='Agmarknet via India API', source_url=raw.get('_source_url', 'https://api.dharun.dev/docs/mandi'),
                       fetched_at=raw.get('_retrieved_at', raw.get('meta', {}).get('source', {}).get('retrieved', '')))
        records.extend(rows)
    result = merge_history(records, root)
    result['truncated_payloads'] = truncated
    save_json(Path(root) / 'price_history.json', result)
    return result


def series_from(records):
    grouped = defaultdict(lambda: defaultdict(list))
    for row in records:
        if usable(row):
            grouped[product_key(row)][row['date']].append(row)
    result = {}
    for identity, days in grouped.items():
        result[identity] = [dict(day=day, price=median(r['modal_price'] for r in rows), row=rows[0], count=len(rows))
                            for day, rows in sorted(days.items())]
    return result


def features(history, target_day):
    last = history[-1]['price']
    values = [r['price'] for r in history[-3:]]
    return [last, median(values) / last, values[0] / last,
            (date.fromisoformat(target_day) - date.fromisoformat(history[-1]['day'])).days,
            len(values)]


def errors(actual, predicted):
    a, p = np.array(actual), np.array(predicted)
    return {'samples': len(a), 'mae': round(float(np.mean(abs(a-p))), 2),
            'mape': round(float(np.mean(abs(a-p)/a)*100), 2),
            'within_10_pct': round(float(np.mean(abs(a-p)/a <= .1)*100), 2)}


def train(root=DATA, destination=MODEL_DIR):
    from sklearn.ensemble import RandomForestRegressor
    data = read_json(Path(root) / 'price_history.json', {})
    samples = []
    for identity, series in series_from(data.get('records', [])).items():
        for i in range(1, len(series)):
            past, target = series[max(0, i-3):i], series[i]
            if (date.fromisoformat(target['day']) - date.fromisoformat(past[-1]['day'])).days > 30:
                continue
            samples.append(dict(identity=identity, crop=target['row']['crop'], district=target['row']['district'],
                date=target['day'], reference_date=past[-1]['day'], actual=target['price'],
                last=past[-1]['price'], median=median(r['price'] for r in past), x=features(past, target['day'])))
    days = sorted({r['date'] for r in samples})
    if len(days) < 10 or len(samples) < 100:
        raise ValueError('At least 10 reporting dates and 100 earlier/later pairs are needed for evaluation.')
    nval = max(2, len(days)//5)
    validation_start, test_start = days[-2*nval], days[-nval]
    partitions = [[r for r in samples if r['date'] < validation_start],
                  [r for r in samples if validation_start <= r['date'] < test_start],
                  [r for r in samples if r['date'] >= test_start]]
    training, validation, test = partitions
    # Predict a price ratio: unlike the original static RF, a current lag price
    # is an explicit input and output scale. No crop's arbitrary target is forced.
    model = RandomForestRegressor(n_estimators=120, max_depth=8, min_samples_leaf=12, random_state=42, n_jobs=2)
    def fit(rows):
        model.fit([r['x'] for r in rows], [r['actual']/r['last'] for r in rows])
    def predictions(rows, method):
        if method == 'random_forest_ratio':
            return model.predict([r['x'] for r in rows]) * np.array([r['last'] for r in rows])
        return np.array([r['last' if method == 'last_report' else 'median'] for r in rows])
    fit(training)
    methods = ['last_report', 'median_3_reports', 'random_forest_ratio']
    validation_metrics = {m: errors([r['actual'] for r in validation], predictions(validation, m)) for m in methods}
    selected = min(methods, key=lambda m: validation_metrics[m]['mape'])
    fit(training + validation)
    predicted = predictions(test, selected)
    test_metrics = {m: errors([r['actual'] for r in test], predictions(test, m)) for m in methods}
    by_crop = {}
    for crop in sorted({r['crop'] for r in test}):
        indices = [i for i,r in enumerate(test) if r['crop'] == crop]
        by_crop[crop] = errors([test[i]['actual'] for i in indices], [predicted[i] for i in indices])
    report = dict(trained_at=now_ist().isoformat(), selected=selected,
        validation_start=validation_start, test_start=test_start,
        training_samples=len(training), validation_samples=len(validation), test_samples=len(test),
        validation=validation_metrics, test=test_metrics, by_crop=by_crop,
        district_count=len({r['district'] for r in test}), crop_count=len(by_crop),
        history_records=len(data.get('records', [])),
        limitations='Rolling next-report evaluation: each prediction uses earlier report dates only. Hyperparameters and method are selected before the final test period. Historical revisions/publication delays are not reconstructed. This short window does not establish harvest-season accuracy. Product/variety/grade are kept separate; reporting markets can change. Prices for missing products/districts are not verified.')
    destination = Path(destination); destination.mkdir(parents=True, exist_ok=True)
    save_json(destination/'evaluation.json', report)
    save_json(destination/'test_predictions.json', [{k:v for k,v in r.items() if k not in ('x','identity')} | {'prediction': round(float(p), 2)} for r,p in zip(test, predicted)])
    # Refit after recording untouched test results, for subsequent inference.
    fit(samples)
    with gzip.open(destination/'model.pkl.gz', 'wb') as stream:
        pickle.dump(dict(selected=selected, model=model, trained_at=report['trained_at']), stream)
    load_bundle.cache_clear()
    return report


@lru_cache(maxsize=2)
def load_bundle(path, modified):
    with gzip.open(path, 'rb') as stream:
        return pickle.load(stream)


def estimate(history, target_day, model_dir=MODEL_DIR):
    """No target-day observations may enter a forecast."""
    past = [r for r in history if r['day'] < target_day]
    if not past:
        return None
    method, price = 'last_report', past[-1]['price']
    path = Path(model_dir)/'model.pkl.gz'
    if path.exists():
        bundle = load_bundle(str(path), path.stat().st_mtime_ns)
        method = bundle['selected']
        if method == 'median_3_reports':
            price = median(r['price'] for r in past[-3:])
        elif method == 'random_forest_ratio':
            price *= float(bundle['model'].predict([features(past, target_day)])[0])
    if price_problem(past[-1]['row']['crop'], price):
        return None
    return round(price, 2), method


if __name__ == '__main__':
    rebuild_history()
    print(train())
