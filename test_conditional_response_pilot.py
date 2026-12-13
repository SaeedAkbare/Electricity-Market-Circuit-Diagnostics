import unittest
import pandas as pd
from conditional_response_pilot import activity_panel, regimes

class TimingTests(unittest.TestCase):
    def test_activity_excludes_origin_and_future(self):
        times=pd.date_range('2026-08-01 09:00',periods=31,freq='min')
        raw=pd.DataFrame({'execution_time':times,'duration_minutes':15,'buyer_zone':'10YES-REE------0',
            'seller_zone':'','delivery_start':pd.Timestamp('2026-08-01 12:00'),'contract':'one'})
        a=activity_panel(raw).set_index('origin')
        self.assertEqual(a.loc['2026-08-01 09:30','activity'],30)
        changed=pd.concat([raw,raw.iloc[[-1]]],ignore_index=True)
        b=activity_panel(changed).set_index('origin')
        self.assertEqual(b.loc['2026-08-01 09:30','activity'],30)

    def test_same_second_is_not_extra_activity(self):
        raw=pd.DataFrame({'execution_time':pd.date_range('2026-08-01 09:00',periods=30,freq='min'),
            'duration_minutes':15,'buyer_zone':'10YES-REE------0','seller_zone':'',
            'delivery_start':pd.Timestamp('2026-08-01 12:00'),'contract':'one'})
        a=activity_panel(pd.concat([raw,raw],ignore_index=True)).set_index('origin')
        self.assertEqual(a.loc['2026-08-01 09:30','activity'],30)

    def test_test_distribution_cannot_change_training_threshold(self):
        f=pd.DataFrame({'hours_to_delivery':[3,4], 'activity':[10,11]})
        expected=list(regimes(f,10))
        f.loc[2]=[100,10000]
        self.assertEqual(list(regimes(f,10))[:2],expected)
        self.assertEqual(expected,['near_low','far_high'])

if __name__=='__main__':unittest.main()
