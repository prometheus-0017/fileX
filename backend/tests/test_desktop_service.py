"""
Tests for desktop_service.py - Desktop layout persistence.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.desktop_service import DesktopService


@pytest.fixture
def svc(tmp_path):
    return DesktopService(data_dir=str(tmp_path))


class TestDesktopLayout:
    def test_load_empty(self, svc):
        layout = svc.load_layout('test')
        assert layout['id'] == 'test'
        assert layout['items'] == []
    
    def test_save_and_load(self, svc):
        data = {
            'name': 'My Desktop',
            'items': [
                {'id': '1', 'path': 'C:\\', 'x': 10, 'y': 20, 'icon': '📁'},
                {'id': '2', 'path': 'D:\\', 'x': 30, 'y': 40, 'icon': '💾'},
            ]
        }
        svc.save_layout('test', data)
        
        loaded = svc.load_layout('test')
        assert loaded['id'] == 'test'
        assert loaded['name'] == 'My Desktop'
        assert len(loaded['items']) == 2
        assert loaded['items'][0]['path'] == 'C:\\'
    
    def test_list_layouts(self, svc):
        svc.save_layout('desktop1', {'name': 'Layout 1', 'items': []})
        svc.save_layout('desktop2', {'name': 'Layout 2', 'items': [{'id': '1'}]})
        
        layouts = svc.list_layouts()
        assert len(layouts) == 2
        names = {l['name'] for l in layouts}
        assert 'Layout 1' in names
        assert 'Layout 2' in names
    
    def test_delete_layout(self, svc):
        svc.save_layout('test', {'name': 'Test', 'items': []})
        result = svc.delete_layout('test')
        assert result['status'] == 'ok'
        
        # Should now return empty default
        layout = svc.load_layout('test')
        assert layout['items'] == []
    
    def test_delete_nonexistent(self, svc):
        with pytest.raises(FileNotFoundError):
            svc.delete_layout('nonexistent')
