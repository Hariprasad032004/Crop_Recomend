"""District evidence and traceable planning budgets; never manufacture a profit.

The supplied CSV has not been independently verified as a farm-cost survey.
Its medians are explicitly estimates, never official district costs. No online
text is executed, and inference does not fetch or rewrite training data.
"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
EVIDENCE = json.loads((BASE / 'district_crop_evidence.json').read_text(encoding='utf-8'))
MIN_SAMPLES = 5
COMPONENTS = {
    'seed_cost_per_ha': 'Seed / planting material',
    'fertilizer_cost_per_ha': 'Fertilizer',
    'labour_cost_per_ha': 'Labour',
    'irrigation_cost_per_ha': 'Irrigation',
    'pesticide_cost_per_ha': 'Crop protection',
    'machinery_other_cost_per_ha': 'Machinery / other',
}
YIELD = 'expected_yield_quintal_per_ha'
COST = 'cost_of_cultivation_per_ha'
TRANSPORT = 'transport_cost_per_quintal'


def district_evidence(district):
    return EVIDENCE['districts'].get(district, {'major_crops': [], 'sources': [], 'scope': 'No reviewed district reference.'})


def is_major(district, crop):
    return crop in district_evidence(district)['major_crops']


def district_sort_key(row):
    # Legacy saved reports keep their old profit ordering. New snapshots carry
    # their evidence tier so later evidence edits cannot rewrite saved rankings.
    if 'district_priority' not in row:
        return (row['net_profit'], row['crop'])
    return (row['district_priority'], -row['raw_fit_score'], row['crop'])


@lru_cache(maxsize=2)
def budget_records(source_path):
    path = Path(source_path)
    frame = pd.read_csv(path)
    columns = [YIELD, COST, TRANSPORT, 'year', *COMPONENTS]
    for column in columns:
        frame[column] = pd.to_numeric(frame[column], errors='coerce')
    valid = frame[columns].notna().all(axis=1)
    valid &= frame[columns].map(lambda v: math.isfinite(v) and v >= 0).all(axis=1)
    valid &= (frame[YIELD] > 0) & (frame[COST] > 0)
    # Do not create a precise-looking breakdown from inconsistent records.
    valid &= (frame[list(COMPONENTS)].sum(axis=1) - frame[COST]).abs() <= 0.10
    return frame.loc[valid].copy(), hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_budget(district, season, crop, reference, year, source_path=None):
    source_path = source_path or BASE / 'crop.csv'
    ref = dict(reference)
    frame, digest = budget_records(str(source_path))
    crop_rows = frame[(frame['crop'] == crop) & (frame['year'] <= year)]
    district_rows = crop_rows[crop_rows['district'] == district]
    season_rows = district_rows[district_rows['season'] == season]
    if len(season_rows) >= MIN_SAMPLES:
        sample, scope = season_rows, f'{district} / {season} / {crop}'
    elif len(district_rows) >= MIN_SAMPLES:
        sample, scope = district_rows, f'{district} / {crop}, seasons pooled'
    else:
        return ref, {
            'cost_scope': 'Statewide supplied crop reference', 'cost_sample_count': len(district_rows),
            'cost_years': '', 'cost_source': 'crop_reference.csv', 'cost_source_hash': digest,
            'cost_confidence': 'Low confidence: district sample insufficient', 'cost_components': [],
            'cost_warning': f'Fewer than {MIN_SAMPLES} valid local records. This is a statewide fallback, not an exact district expense.',
            'cultivation_low': None, 'cultivation_high': None,
        }
    for key in (YIELD, COST, TRANSPORT):
        ref[key] = float(sample[key].median())
    ref[COST] = round(ref[COST], 2)
    components = [{'label': label, 'amount': round(float(sample[key].median()), 2)}
                  for key, label in COMPONENTS.items()]
    residual = round(ref[COST] - sum(item['amount'] for item in components), 2)
    if abs(residual) > 0.001:
        components.append({'label': 'Median reconciliation', 'amount': residual})
    return ref, {
        'cost_scope': scope, 'cost_sample_count': len(sample),
        'cost_years': f"{int(sample.year.min())}-{int(sample.year.max())}",
        'cost_source': 'Supplied crop.csv: district medians', 'cost_source_hash': digest,
        'cost_confidence': 'Planning estimate: not a verified farm-cost survey',
        'cost_components': components,
        'cost_warning': 'Historical sample medians; not current quotes or exact farm expenses. Yield and transport use the same local sample. Replace these assumptions with your farm records.',
        'cultivation_low': round(float(sample[COST].quantile(.25)), 2),
        'cultivation_high': round(float(sample[COST].quantile(.75)), 2),
    }


def return_text(value):
    """Loss remains a loss, expressed without a negative profit numeral."""
    value = float(value)
    if value < 0:
        return f'Cost recovery gap ₹{abs(value):,.2f}'
    if value == 0:
        return 'Break-even ₹0.00'
    return f'Estimated profit ₹{value:,.2f}'
