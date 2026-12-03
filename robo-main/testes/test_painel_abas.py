import unittest
from pathlib import Path
from html.parser import HTMLParser

class Tree(HTMLParser):
    def __init__(self,source):
        super().__init__();self.stack=[];self.sections={};self.ids=[];self.feed(source)
    def handle_starttag(self,tag,attrs):
        values=dict(attrs);id=values.get('id')
        if id:self.ids.append(id);self.sections[id]=tuple(self.stack)
        if tag=='section':self.stack.append(id)
    def handle_endtag(self,tag):
        if tag=='section':self.stack.pop()

class PanelTabs(unittest.TestCase):
    def setUp(self):self.tree=Tree((Path(__file__).resolve().parents[1]/'painel_robertao/web/index.html').read_text(encoding='utf-8'))
    def test_controls_stay_in_the_correct_tabs(self):
        for id in ['unified-connect','unified-enable','unified-duration','unified-release','trunk-connect','trunk-enable','trunk-disable']:
            self.assertIn('tab-connection',self.tree.sections[id])
        for id in ['unified-speed','unified-live','unified-stop','joints','preset-buttons','save','trunk-speed','trunk-pause']:
            self.assertIn('tab-editor',self.tree.sections[id])
        for id in ['add-frame','frames','play','sequence-save']:
            self.assertIn('tab-sequences',self.tree.sections[id])
    def test_unique_ids_and_illustrated_joint_coverage(self):
        self.assertEqual(len(self.tree.ids),len(set(self.tree.ids)))
        for id in ['viz-jaw','viz-head','viz-trunk','viz-testa-d','viz-brow-e','viz-upper-e','viz-lower-d','viz-arm-e','viz-elbow-d','viz-wrist-e','viz-d-polegar']:
            self.assertIn(id,self.tree.ids)
