import unittest
from brain import build

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.a = {'id':'a','source':'example','claim':'test','tags':['x','x'],'skill':'reading'}
        self.b = {'id':'b','source':'example','claim':'counterpoint'}

    def test_unverified_by_default(self):
        result = build([self.a])
        self.assertEqual(result['notes'][0]['status'], 'unverified')
        self.assertEqual(result['notes'][0]['tags'], ['x'])
        self.assertEqual(result['learning_goals'][0]['mastery'], 'not_assessed')

    def test_link(self):
        self.a['related'] = ['b']
        self.assertEqual(build([self.a,self.b])['links'][0]['to'], 'b')

    def test_unknown_link(self):
        self.a['related'] = ['missing']
        with self.assertRaises(ValueError): build([self.a])

    def test_duplicate(self):
        with self.assertRaises(ValueError): build([self.a,self.a])

    def test_missing_source(self):
        del self.a['source']
        with self.assertRaises(ValueError): build([self.a])

    def test_invalid_tags(self):
        self.a['tags'] = 'x'
        with self.assertRaises(ValueError): build([self.a])
