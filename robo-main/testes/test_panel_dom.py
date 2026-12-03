"""Elementos obrigatorios usados pelos controladores do painel."""
import re
import unittest
from pathlib import Path

class PanelDOM(unittest.TestCase):
    def test_controller_ids_exist_in_html(self):
        web=Path(__file__).resolve().parents[1]/'painel_robertao/web'
        ids=set(re.findall(r'id="([^"]+)"',(web/'index.html').read_text(encoding='utf-8')))
        for script in web.glob('*.js'):
            references=set(re.findall(r'''\b(?:getElementById|uel|ve|te)\(["']([^"']+)["']\)''',script.read_text(encoding='utf-8')))
            self.assertFalse(references-ids,f'{script.name}: {references-ids}')
