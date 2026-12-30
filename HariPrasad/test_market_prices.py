import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from live_config import now_ist
from live_data import normalize_daily, save_json, quote
from market_prices import series_from, estimate, MODEL_DIR, train


class DistrictPriceTests(unittest.TestCase):
    def row(self, days=8, district='Udupi', price=2600, commodity='Paddy(Common)'):
        return normalize_daily({'records':[dict(state='Karnataka',district=district,market='Fixture',
            date=(now_ist().date()-timedelta(days=days)).isoformat(),commodity=commodity,variety='Paddy',
            grade='Local',unit='INR/quintal',min_price=price,modal_price=price,max_price=price)]})[0][0]

    def test_paddy_common_local_history_precedes_statewide_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            save_json(Path(tmp)/'price_history.json',{'records':[self.row()]})
            save_json(Path(tmp)/'daily_prices.json',{'records':[self.row(0,'Mandya',3400)]})
            result=quote('Rice','Udupi',root=tmp,farm_gate=True)
            self.assertEqual(result['price'],2600)
            self.assertEqual(result['reference_age_days'],8)
            self.assertEqual(result['price_kind'],'District market estimate')
            self.assertEqual(result['price_scope'],'Udupi')

    def test_expired_future_and_milled_prices_cannot_price_paddy(self):
        with tempfile.TemporaryDirectory() as tmp:
            save_json(Path(tmp)/'price_history.json',{'records':[self.row(31),{**self.row(0),'date':(now_ist().date()+timedelta(days=1)).isoformat()},self.row(0,commodity='Rice')]})
            self.assertIsNone(quote('Rice','Udupi',root=tmp,farm_gate=True))

    def test_forecast_excludes_target_date_and_later_prices(self):
        rows=[self.row(3,price=2500),self.row(2,price=2600),self.row(1,price=6000),self.row(0,price=8000)]
        series=next(iter(series_from(rows).values()))
        with tempfile.TemporaryDirectory() as tmp:
            result=estimate(series,rows[2]['date'],model_dir=tmp)
        self.assertEqual(result,(2600,'last_report'))

    def test_test_predictions_are_later_and_supplemental_quotes_excluded(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            records=[self.row(day,district,2600+day) for district in ['Udupi','Mandya','Mysuru','Hassan'] for day in range(30)]
            save_json(root/'price_history.json',{'records':records})
            save_json(root/'reviewed_prices.json',{'records':[self.row(1,'Kodagu',9000)]})
            report=train(root,root/'model')
            rows=json.loads((root/'model'/'test_predictions.json').read_text())
            self.assertEqual(len(rows),report['test_samples'])
            self.assertEqual(report['training_samples']+report['validation_samples']+report['test_samples'],116)
            self.assertTrue(all(r['reference_date']<r['date'] and r['date']>=report['test_start'] for r in rows))
            self.assertFalse(any(r['district']=='Kodagu' for r in rows))



if __name__=='__main__': unittest.main()
