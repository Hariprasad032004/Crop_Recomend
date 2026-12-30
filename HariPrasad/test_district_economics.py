import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import app as advisor
from district_economics import (EVIDENCE, COMPONENTS, resolve_budget, return_text,
                                budget_records, district_sort_key)
from test_correctness import recommend, FixtureClassifier, distribution
from live_data import normalize_daily, quote, save_json
from live_config import now_ist
import test_app as helpers


class DistrictEconomicsTests(unittest.TestCase):
    def test_all_31_districts_have_traceable_crop_evidence(self):
        self.assertEqual(set(EVIDENCE['districts']), set(advisor.DISTRICTS))
        for district, evidence in EVIDENCE['districts'].items():
            self.assertTrue(evidence['major_crops'], district)
            self.assertTrue(set(evidence['major_crops']) <= set(advisor.encoders['crop'].classes_))
            self.assertTrue(all(s['url'].startswith('https://') for s in evidence['sources']))

    def test_udupi_rice_is_first_but_no_earnings_are_invented(self):
        with patch('app.quote',return_value=None),patch('app.predict_month',return_value=None):
            result = recommend('Udupi','Annual')
        rice = result[result.crop=='Rice'].iloc[0]
        self.assertEqual(rice.crop,'Rice')
        self.assertTrue(rice.district_major)
        self.assertIn('Udupi',rice.cost_scope)
        self.assertGreaterEqual(rice.cost_sample_count,5)
        self.assertEqual(rice.net_profit,round(rice.gross_revenue-rice.total_cost,2))
        self.assertAlmostEqual(sum(p['amount'] for p in rice.cost_components),rice.cultivation_cost,places=2)
        self.assertEqual(result.attrs['field_fit'][0]['crop'],'Rice')

    def test_local_evidence_does_not_bypass_field_cutoff(self):
        fake=FixtureClassifier(distribution(Rice=.01,Moong=.99))
        with patch('app.stage1_model',fake),patch('app.quote',return_value=None),patch('app.predict_month',return_value=None):
            result=recommend('Udupi','Annual')
        self.assertNotIn('Rice',list(result.crop))

    def test_district_and_season_budget_backoff_and_invalid_rows(self):
        reference=dict(expected_yield_quintal_per_ha=10,cost_of_cultivation_per_ha=10000,transport_cost_per_quintal=50)
        rows=[]
        for i in range(6):
            rows.append(dict(district='Udupi',crop='Rice',season='Kharif' if i<3 else 'Rabi',year=2025,
                expected_yield_quintal_per_ha=20+i,cost_of_cultivation_per_ha=6000,
                transport_cost_per_quintal=40,**{key:1000 for key in COMPONENTS}))
        rows += [{**rows[0],'year':2099},{**rows[0],'cost_of_cultivation_per_ha':1},
                 {**rows[0],'expected_yield_quintal_per_ha':float('nan')}]
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'crop.csv';pd.DataFrame(rows).to_csv(source,index=False)
            ref,meta=resolve_budget('Udupi','Kharif','Rice',reference,2026,source)
            self.assertEqual(meta['cost_sample_count'],6)
            self.assertIn('seasons pooled',meta['cost_scope'])
            self.assertEqual(ref['expected_yield_quintal_per_ha'],22.5)
            self.assertEqual(ref['cost_of_cultivation_per_ha'],6000)
            fallback,meta=resolve_budget('Kodagu','Kharif','Rice',reference,2026,source)
            self.assertEqual(fallback,reference)
            self.assertIn('Statewide',meta['cost_scope'])
        budget_records.cache_clear()

    def test_district_budget_does_not_rewrite_original_price_model_inputs(self):
        frames=[]
        def predict(frame):
            frames.append(frame.copy());return [2000]
        with patch('app.quote',return_value=None),patch('app.predict_month',return_value=None),patch.object(advisor.stage2_model,'predict',side_effect=predict):
            recommend('Udupi','Annual')
        rice_code=int(advisor.encoders['crop'].transform(['Rice'])[0])
        frame=next(f for f in frames if int(f.iloc[0].crop_encoded)==rice_code)
        original=advisor.crop_reference[advisor.crop_reference.crop=='Rice'].iloc[0]
        self.assertEqual(frame.iloc[0].expected_yield_quintal_per_ha, original.expected_yield_quintal_per_ha)

    def test_signed_finance_is_preserved_in_display_and_snapshot_sort(self):
        self.assertEqual(return_text(-844.01),'Cost recovery gap ₹844.01')
        self.assertIn('Break-even',return_text(0))
        self.assertIn('Estimated profit',return_text(314))
        records=[dict(crop='Maize',crop_type='Annual',price_basis='Model',net_profit=200,
                    total_cost=100,expected_yield=1,district_priority=1,raw_fit_score=90),
                 dict(crop='Rice',crop_type='Annual',price_basis='Model',net_profit=-100,
                    total_cost=200,expected_yield=1,district_priority=0,raw_fit_score=10)]
        before=json.dumps(records)
        result=advisor.result_groups(records)[0]['results']
        self.assertEqual(result[0]['crop'],'Maize')
        self.assertEqual(result[1]['net_profit'],-100)
        self.assertEqual(before,json.dumps(records))

    def test_paddy_quote_never_uses_milled_rice_even_if_local(self):
        base=dict(date=now_ist().date().isoformat(),state='Karnataka',district='Udupi',market='Fixture',
                  commodity='Rice',variety='Common',grade='FAQ',unit='INR/quintal',min_price=5000,modal_price=6000,max_price=7000)
        rice=normalize_daily({'records':[base]})[0]
        paddy=normalize_daily({'records':[{**base,'commodity':'Paddy(Dhan)(Common)',
            'district':'Dakshina Kannada','min_price':2000,'modal_price':2500,'max_price':3000}]})[0]
        self.assertEqual(paddy[0]['crop'],'Rice')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'daily_prices.json'
            envelope=dict(source='Fixture',source_url='https://example.test',fetched_at=now_ist().isoformat())
            save_json(path,{**envelope,'records':rice})
            self.assertIsNone(quote('Rice','Udupi',root=tmp,farm_gate=True))
            self.assertEqual(quote('Rice','Udupi',root=tmp)['price'],6000)
            save_json(path,{**envelope,'records':rice+paddy})
            observed=quote('Rice','Udupi',root=tmp,farm_gate=True)
            self.assertEqual(observed['price'],2500)
            self.assertIn('fallback',observed['price_scope'])


class DistrictExpensePageTests(unittest.TestCase):
    setUp=helpers.CropAdvisorTests.setUp
    tearDown=helpers.CropAdvisorTests.tearDown
    token=helpers.CropAdvisorTests.token
    post=helpers.CropAdvisorTests.post
    register=helpers.CropAdvisorTests.register
    field=helpers.CropAdvisorTests.field

    def test_local_cost_provenance_and_gap_display(self):
        self.register()
        with patch('app.refresh_daily'),patch('app.quote',return_value=None),patch('app.predict_month',return_value=None):
            response=self.post('/predict',self.field())
        self.assertEqual(response.status_code,200)
        text=response.get_data(as_text=True)
        self.assertIn('District expense breakdown and source',text)
        self.assertIn('Cost recovery gap',text)
        self.assertNotIn('₹-',text)
        self.assertIn('data-budget="cost"',text)
        self.assertEqual(self.client.get('/districts').status_code,200)
