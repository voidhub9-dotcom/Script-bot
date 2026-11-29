import asyncio
import unittest
from unittest.mock import AsyncMock, patch
from public_code_ideas import inspect_visible_luau
from game_web_research import search_public_sources, research_goals

class VisibleCodeTests(unittest.TestCase):
    def test_readable_functions_create_ideas(self):
        result=inspect_visible_luau('local function collect()\n  nearby:Activate()\nend\nlocal function equip() end')
        self.assertEqual(result['status'],'readable')
        self.assertIn('Auto Collect',result['ideas'])
        self.assertIn('Auto Equip',result['ideas'])
        self.assertNotIn('script',result)
        self.assertFalse(result['behaviorVerified'])

    def test_comments_do_not_create_ideas(self):
        result=inspect_visible_luau('-- auto collect\nlocal function display() print("Auto Sell") end')
        self.assertEqual(result['ideas'],[])

    def test_loader_rejected(self):
        for code in ['loadstring(game:HttpGet(url))()', 'local x=string.char(65,66)', 'local t=base64.decode(x)']:
            self.assertEqual(inspect_visible_luau(code)['status'],'opaque_or_loader')

    def test_oversized_rejected(self):
        self.assertEqual(inspect_visible_luau('x'*29000)['status'],'too_large')

    def test_scriptblox_search_with_inline_code(self):
        async def fake_json(_session,url,**_kw):
            if 'scriptblox.com' in url:
                return {'result': {'scripts': [{
                    'title':'Mog to Steal an Egg', 'slug':'mog-to-steal-an-egg-auto-collect',
                    'game':{'name':'Mog to Steal an Egg','_id':'77922212238973'},
                    'script':'local function collect() end',
                }]}}
            return {}
        with patch('game_web_research._json_get',side_effect=fake_json):
            items=asyncio.run(search_public_sources('Mog to Steal an Egg',77922212238973,session=object()))
        self.assertEqual(items[0]['sourceIdeas'],['Auto Collect'])
        self.assertNotIn('script',items[0])
        goals=research_goals(items)
        self.assertEqual(goals[0]['title'],'Auto Collect')

    def test_opaque_scripts_not_reviewed(self):
        async def fake_json(_session,url,**_kw):
            if 'scriptblox.com' in url:
                return {'result':{'scripts':[{'title':'Mog to Steal an Egg', 'slug':'mog-to-steal-an-egg-script',
                    'game':{'_id':'77922212238973'},'script':'loadstring(game:HttpGet(x))()'}]}}
            return {}
        with patch('game_web_research._json_get',side_effect=fake_json):
            items=asyncio.run(search_public_sources('Mog to Steal an Egg',77922212238973,session=object()))
        self.assertEqual(len(items),1)
        self.assertNotIn('sourceIdeas',items[0])

if __name__=='__main__': unittest.main()
