import unittest
from app.models.entities import ZaloGroup, ShoppingPreference
from app.services.offline_filter_service import OfflineFilterService

class KeywordTests(unittest.TestCase):
    def test_plain_keyword(self):
        g=ZaloGroup(id='g',zalo_name='G',display_name='G',priority_keywords=['Dầu gội'])
        r,ai=OfflineFilterService().analyze('Có dau goi rồi nhé',g,[])
        self.assertTrue(r.is_relevant)
        self.assertFalse(ai)
    def test_exclusion(self):
        g=ZaloGroup(id='g',zalo_name='G',display_name='G',priority_keywords=['Clear'],exclude_keywords=['hàng giả'])
        self.assertFalse(OfflineFilterService().analyze('Clear hàng giả',g,[])[0].is_relevant)
    def test_private_group(self):
        g=ZaloGroup(id='g',zalo_name='G',display_name='G',use_global_preferences=False,custom_needs='Dầu gội')
        p=ShoppingPreference(id='p',name='Giày',required_keywords=['giày'])
        self.assertFalse(OfflineFilterService().analyze('giày sale',g,[p])[0].is_relevant)
        self.assertTrue(OfflineFilterService().analyze('dau goi',g,[p])[0].is_relevant)
    def test_price(self):
        g=ZaloGroup(id='g',zalo_name='G',display_name='G',use_global_preferences=False,custom_needs='Dầu gội',max_price=100000)
        self.assertFalse(OfflineFilterService().analyze('dầu gội 200k',g,[])[0].is_relevant)
