import unittest
from appearance import ACCENTS, DEFAULT_ACCENT, accent_theme, contrast, valid_color

class AppearanceTests(unittest.TestCase):
    def test_validation(self):
        for c in ACCENTS.values():self.assertTrue(valid_color(c))
        for c in ('red','#123','#12345678',None,'#xyzxyz'):self.assertFalse(valid_color(c))
    def test_contrast(self):
        for window,base in (('#18232c','#101820'),('#f2f5f7','#ffffff')):
            theme=dict(window=window,base=base,button=window)
            for color in [*ACCENTS.values(),'#000000','#ffffff','#888888']:
                c=accent_theme(theme,color)
                self.assertEqual(c['selection'],color)
                self.assertGreaterEqual(contrast(c['selected_text'],color),4.5)
                self.assertGreaterEqual(contrast(c['accent'],window),4.5)
                self.assertGreaterEqual(contrast(c['chart'],base),4.5)
                self.assertGreaterEqual(contrast(c['focus'],base),3)
                self.assertNotIn('selection',theme)
    def test_invalid_fallback(self):
        c=accent_theme(dict(window='#ffffff',base='#ffffff',button='#dddddd'),'invalid')
        self.assertEqual(c['selection'],DEFAULT_ACCENT)
