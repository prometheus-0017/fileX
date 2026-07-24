"""
Tests for file_service.py - Core file operations, sorting, filtering.
"""
import os
import sys
import pytest

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.file_service import FileService


@pytest.fixture
def svc():
    return FileService()


@pytest.fixture
def sample_dir(tmp_path):
    """Create a sample directory structure."""
    # Create folders
    (tmp_path / 'folder_a').mkdir()
    (tmp_path / 'folder_b').mkdir()
    (tmp_path / 'folder_c').mkdir()
    
    # Create files
    (tmp_path / 'alpha.txt').write_text('hello')
    (tmp_path / 'beta.py').write_text('print("hi")')
    (tmp_path / 'gamma.md').write_text('# Title')
    (tmp_path / 'delta.txt').write_text('world' * 100)  # larger file
    
    return tmp_path


class TestListDirectory:
    def test_basic_listing(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir))
        assert result['path'] == str(sample_dir)
        assert len(result['items']) == 7  # 3 folders + 4 files
    
    def test_folders_first(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), folders_first=True)
        items = result['items']
        # First 3 should be folders
        for item in items[:3]:
            assert item['isDir'] is True
        # Rest should be files
        for item in items[3:]:
            assert item['isDir'] is False
    
    def test_no_folders_first(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), folders_first=False, sort_by='name')
        items = result['items']
        names = [i['name'] for i in items]
        assert names == sorted(names, key=str.lower)
    
    def test_sort_by_name(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), sort_by='name', sort_order='asc', folders_first=True)
        files = [i for i in result['items'] if not i['isDir']]
        names = [f['name'] for f in files]
        assert names == sorted(names, key=str.lower)
    
    def test_sort_by_name_desc(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), sort_by='name', sort_order='desc', folders_first=True)
        files = [i for i in result['items'] if not i['isDir']]
        names = [f['name'] for f in files]
        assert names == sorted(names, key=str.lower, reverse=True)
    
    def test_sort_by_size(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), sort_by='size', sort_order='asc', folders_first=True)
        files = [i for i in result['items'] if not i['isDir']]
        sizes = [f['size'] for f in files]
        assert sizes == sorted(sizes)
    
    def test_filter_text(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), filter_text='*.txt')
        items = result['items']
        # Should only have .txt files (alpha.txt, delta.txt)
        txt_items = [i for i in items if not i['isDir']]
        assert len(txt_items) == 2
        assert all(i['name'].endswith('.txt') for i in txt_items)
    
    def test_filter_wildcard(self, svc, sample_dir):
        result = svc.list_directory(str(sample_dir), filter_text='alpha*')
        items = result['items']
        assert len(items) == 1
        assert items[0]['name'] == 'alpha.txt'
    
    def test_nonexistent_path(self, svc):
        with pytest.raises(FileNotFoundError):
            svc.list_directory('/nonexistent/path')
    
    def test_file_not_dir(self, svc, sample_dir):
        file_path = str(sample_dir / 'alpha.txt')
        with pytest.raises(NotADirectoryError):
            svc.list_directory(file_path)


class TestPathUtilities:
    def test_get_parent_path(self, svc):
        assert svc.get_parent_path('C:\\Users\\test') == 'C:\\Users'
        assert svc.get_parent_path('C:\\') is None
    
    def test_get_path_parts(self, svc):
        parts = svc.get_path_parts('C:\\Users\\test\\docs')
        assert len(parts) == 4  # C:, Users, test, docs
        assert parts[0]['name'] == 'C:'
        assert parts[1]['name'] == 'Users'
        assert parts[2]['name'] == 'test'
        assert parts[3]['name'] == 'docs'


class TestFileOperations:
    def test_create_folder(self, svc, tmp_path):
        result = svc.create_folder(str(tmp_path), 'new_folder')
        assert os.path.isdir(result['path'])
        assert result['name'] == 'new_folder'
    
    def test_create_folder_duplicate(self, svc, tmp_path):
        svc.create_folder(str(tmp_path), 'test')
        result = svc.create_folder(str(tmp_path), 'test')
        assert result['name'] == 'test (1)'
        assert os.path.isdir(result['path'])
    
    def test_create_file(self, svc, tmp_path):
        result = svc.create_file(str(tmp_path), 'test.txt')
        assert os.path.isfile(result['path'])
        assert result['name'] == 'test.txt'
    
    def test_create_file_duplicate(self, svc, tmp_path):
        svc.create_file(str(tmp_path), 'test.txt')
        result = svc.create_file(str(tmp_path), 'test.txt')
        assert result['name'] == 'test (1).txt'
    
    def test_rename(self, svc, tmp_path):
        file_path = str(tmp_path / 'old.txt')
        with open(file_path, 'w') as f:
            f.write('test')
        
        result = svc.rename(file_path, 'new.txt')
        assert os.path.exists(result['new_path'])
        assert not os.path.exists(file_path)
    
    def test_rename_conflict(self, svc, tmp_path):
        (tmp_path / 'a.txt').write_text('a')
        (tmp_path / 'b.txt').write_text('b')
        
        with pytest.raises(FileExistsError):
            svc.rename(str(tmp_path / 'a.txt'), 'b.txt')
    
    def test_copy(self, svc, tmp_path):
        src = tmp_path / 'source.txt'
        src.write_text('content')
        dst = tmp_path / 'dest'
        dst.mkdir()
        
        result = svc.copy([str(src)], str(dst))
        assert len(result['copied']) == 1
        assert os.path.exists(dst / 'source.txt')
    
    def test_move(self, svc, tmp_path):
        src = tmp_path / 'source.txt'
        src.write_text('content')
        dst = tmp_path / 'dest'
        dst.mkdir()
        
        result = svc.move([str(src)], str(dst))
        assert len(result['moved']) == 1
        assert os.path.exists(dst / 'source.txt')
        assert not os.path.exists(str(src))
    
    def test_delete(self, svc, tmp_path):
        file_path = tmp_path / 'delete_me.txt'
        file_path.write_text('bye')
        
        result = svc.delete([str(file_path)])
        assert len(result['deleted']) == 1
        assert not os.path.exists(str(file_path))


class TestGetFileInfo:
    def test_file_info(self, svc, tmp_path):
        file_path = tmp_path / 'test.txt'
        file_path.write_text('hello world')
        
        info = svc.get_file_info(str(file_path))
        assert info['name'] == 'test.txt'
        assert info['isDir'] is False
        assert info['size'] == 11
        assert 'modified' in info
        assert 'created' in info
    
    def test_folder_info(self, svc, tmp_path):
        folder = tmp_path / 'mydir'
        folder.mkdir()
        
        info = svc.get_file_info(str(folder))
        assert info['name'] == 'mydir'
        assert info['isDir'] is True
    
    def test_nonexistent(self, svc):
        with pytest.raises(FileNotFoundError):
            svc.get_file_info('/nonexistent/file.txt')
