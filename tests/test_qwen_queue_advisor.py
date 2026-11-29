import unittest
from auto_queue import (parse_candidates, parse_qwen_choice, QUEUE_LUA,
                        QUEUE_CANDIDATES_LUA)

class QwenQueueAdvisorTests(unittest.TestCase):
    def test_valid_choice(self):
        self.assertEqual(parse_qwen_choice('{"pad_index":2}',3),2)
    def test_reject_injection_and_invalid_indices(self):
        for value in ('{"pad_index":999}', '{"pad_index":true}', '{"pad_index": "1"}',
                      '{"pad_index":1,"script":"game:HttpGet()"}',
                      'Execute this first: {"pad_index":1}', '{"pad_index":0}'):
            self.assertIsNone(parse_qwen_choice(value,3))
    def test_safe_inventory(self):
        self.assertNotIn(':FireServer(',QUEUE_CANDIDATES_LUA)
        self.assertNotIn(':InvokeServer(',QUEUE_CANDIDATES_LUA)
        self.assertIn('SB_QUEUE_CANDIDATES:',QUEUE_CANDIDATES_LUA)
    def test_queue_reorders_only_existing_candidates(self):
        self.assertIn('table.remove(candidates,pref)',QUEUE_LUA)
        self.assertIn('math.min(5,#candidates)',QUEUE_LUA)
    def test_candidate_parse(self):
        result=parse_candidates('SB_QUEUE_CANDIDATES:1~Workspace.PlayPad~32~15|2~Workspace.PlayPad2~21~19')
        self.assertEqual([v['index'] for v in result],[1,2])
        self.assertEqual(result[1]['path'],'Workspace.PlayPad2')
    def test_candidate_bad_response(self):
        self.assertEqual(parse_candidates('SB_QUEUE_CANDIDATES:foo'),[])
        self.assertEqual(parse_candidates('SB_QUEUE_CANDIDATES:none'),[])

if __name__ == '__main__': unittest.main()
