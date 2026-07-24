"""
Tests for shell_service.py - Command execution.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.shell_service import ShellService


@pytest.fixture
def svc():
    return ShellService()


class TestExecuteCommand:
    def test_basic_command(self, svc, tmp_path):
        result = svc.execute_command('echo hello', str(tmp_path))
        assert 'pid' in result
        assert result['pid'] > 0
        assert result['cwd'] == str(tmp_path)
    
    def test_invalid_cwd(self, svc):
        with pytest.raises(NotADirectoryError):
            svc.execute_command('echo hello', '/nonexistent/path')


class TestOpenFile:
    def test_nonexistent(self, svc):
        with pytest.raises(FileNotFoundError):
            svc.open_file('/nonexistent/file.txt')
