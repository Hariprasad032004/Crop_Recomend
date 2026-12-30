"""Reproducible local audit of every district/season/duration recommendation."""
import csv
from collections import Counter
from pathlib import Path
import pandas as pd
from live_config import now_ist
from live_data import save_json
from market_prices import MODEL_DIR


def run(destination=MODEL_DIR):
    import app as advisor
    output, scenarios = [], 0
    for district in advisor.DISTRICTS:
        profile=advisor.DISTRICT_PROFILES[district]
        for season in advisor.SEASONS:
            for duration in ('Annual','Perennial','All'):
                result=advisor.recommend_and_rank(district,season,profile['soil_type'],profile['water_source'],profile['agro_zone'],
                    *[profile[k] for k in ('soil_ph','nitrogen','phosphorus','potassium','organic_carbon','avg_temp','rainfall','humidity','irrigation_avail','elevation')],crop_type=duration)
                scenarios+=1
                for group in advisor.result_groups(result.to_dict('records')):
                    profits=[r['net_profit'] for r in group['results']]
                    if profits != sorted(profits,reverse=True):
                        raise AssertionError(f'Incorrect order: {district}/{season}/{duration}')
                for row in result.to_dict('records'):
                    ref=advisor.crop_reference[advisor.crop_reference.crop==row['crop']].iloc[0]
                    inputs=pd.DataFrame([[ref.crop_encoded,advisor.encoders['district'].transform([district])[0],
                        advisor.encoders['agro_climatic_zone'].transform([profile['agro_zone']])[0],
                        advisor.encoders['season'].transform([season])[0],now_ist().year,ref.msp_per_quintal,
                        ref.market_demand_index,ref.storage_life_days,ref.transport_cost_per_quintal,
                        ref.expected_yield_quintal_per_ha]],columns=advisor.stage2_features)
                    old=float(advisor.stage2_model.predict(inputs)[0])
                    reference=row.get('reference_price')
                    local=bool(reference and row['price_scope']==district)
                    output.append(dict(district=district,season=season,duration=duration,crop=row['crop'],crop_type=row['crop_type'],
                        old_model=round(old,2),estimate=row['predicted_price'],reference=reference,
                        reference_date=row.get('reference_date'),scope=row['price_scope'],method=row.get('price_method') or row['price_kind'],
                        coverage='District reference' if local else ('Statewide fallback' if reference else 'No comparable market quote'),
                        old_gap_pct=round(abs(old-reference)/reference*100,2) if local else None,
                        source=row['price_source'],source_url=row.get('price_source_url'),net_profit=row['net_profit']))
        print(district, 'checked',flush=True)
    # A district/crop can occur in several seasons and modes; coverage counts it once.
    pairs={(r['district'],r['crop']):r for r in output}
    summary=dict(generated_at=now_ist().isoformat(),scenarios=scenarios,districts=len(advisor.DISTRICTS),
        rows=len(output),distinct_recommended_pairs=len(pairs),coverage=dict(Counter(r['coverage'] for r in pairs.values())),
        order='Estimated net profit descending within duration',records=output,
        note='Comparison to a dated reference is not forecast accuracy. Reference-based estimates may equal their input quote. Original-model differences are descriptive; its original training provenance is not independently verified. Missing district quotes are not counted as verified.')
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    save_json(destination/'district_audit.json',summary)
    with (destination/'district_audit.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(output[0]));writer.writeheader();writer.writerows(output)
    return {k:v for k,v in summary.items() if k!='records'}


if __name__=='__main__':
    print(run())
