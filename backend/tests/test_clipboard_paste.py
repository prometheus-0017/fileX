"""
Tests for clipboard-backed copy/paste.

分两层：
  1. ClipboardService —— 真实系统剪贴板（CF_HDROP / Preferred DropEffect）往返，
     这是与资源管理器互通的关键，只在 Windows 上跑。
  2. FileService.paste —— 粘贴语义（复制/剪切/自嵌套/缺失源/重名），
     三种引擎模式分别验证。
"""
import os
import sys
import pytest

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.clipboard_service import ClipboardService, IS_WINDOWS
from services.file_service import FileService

requires_windows = pytest.mark.skipif(not IS_WINDOWS, reason='system clipboard requires Windows')
requires_shell = pytest.mark.skipif(not IS_WINDOWS, reason='SHFileOperationW requires Windows')


@pytest.fixture
def svc():
    return FileService()


@pytest.fixture
def clip():
    """提供 ClipboardService，并尽量把用户的剪贴板还原回测试前的样子。"""
    service = ClipboardService()
    try:
        before = service.get_state()
    except Exception:
        before = None

    yield service

    try:
        if before and before['paths']:
            if before['operation'] == 'move':
                service.cut_files(before['paths'])
            else:
                service.copy_files(before['paths'])
        else:
            service.clear()
    except Exception:
        pass


@pytest.fixture
def tree(tmp_path):
    """src/ 里放一个文件和一个带子项的目录，dst/ 为粘贴目标。"""
    (tmp_path / 'src').mkdir()
    (tmp_path / 'dst').mkdir()
    (tmp_path / 'src' / 'note.txt').write_text('hello', encoding='utf-8')
    (tmp_path / 'src' / 'dir with space').mkdir()
    (tmp_path / 'src' / 'dir with space' / '中文 文件.txt').write_text('hi', encoding='utf-8')
    return tmp_path


# ---------------------------------------------------------------------- #
# System clipboard
# ---------------------------------------------------------------------- #
class TestSystemClipboard:
    @requires_windows
    def test_empty_clipboard_has_no_files(self, clip):
        clip.clear()
        state = clip.get_state()
        assert state['available'] is False
        assert state['paths'] == []
        assert state['operation'] == 'none'

    @requires_windows
    def test_copy_round_trip(self, clip, tree):
        source = str(tree / 'src' / 'note.txt')
        clip.copy_files([source])
        state = clip.get_state()

        assert state['available'] is True
        assert state['operation'] == 'copy'
        assert [os.path.normpath(p) for p in state['paths']] == [source]
        assert state['count'] == 1

    @requires_windows
    def test_cut_reports_move_effect(self, clip, tree):
        source = str(tree / 'src' / 'note.txt')
        clip.cut_files([source])
        assert clip.get_state()['operation'] == 'move'

    @requires_windows
    def test_unicode_and_space_paths_survive_round_trip(self, clip, tree):
        source = str(tree / 'src' / 'dir with space' / '中文 文件.txt')
        clip.copy_files([source])
        assert clip.get_state()['paths'] == [source]

    @requires_windows
    def test_duplicates_and_empty_entries_dropped(self, clip, tree):
        source = str(tree / 'src' / 'note.txt')
        state = clip.copy_files([source, source, '', ''])
        assert state['paths'] == [source]

    @requires_windows
    def test_empty_selection_rejected(self, clip):
        with pytest.raises(ValueError):
            clip.copy_files([])

    @requires_windows
    def test_cut_sources_that_vanish_are_not_pasteable(self, clip, tree):
        """剪切后源文件被移走，剪贴板不该再声称可粘贴——与资源管理器一致。"""
        source = tree / 'src' / 'note.txt'
        clip.cut_files([str(source)])
        assert clip.get_state()['available'] is True

        os.remove(source)
        state = clip.get_state()
        assert state['available'] is False
        assert state['operation'] == 'none'

    @requires_windows
    def test_sequence_number_changes_on_write(self, clip, tree):
        source = str(tree / 'src' / 'note.txt')
        first = clip.copy_files([source])['sequence']
        second = clip.get_state()['sequence']
        assert first == second  # 未被改动时版本号保持稳定，前端可据此跳过刷新

        clip.clear()
        clip.copy_files([source])
        assert clip.get_state()['sequence'] != first


# ---------------------------------------------------------------------- #
# Paste semantics
# ---------------------------------------------------------------------- #
class TestPastePythonEngine:
    def test_copy_keeps_source(self, svc, tree):
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='python')

        assert result['engine'] == 'python'
        assert result['pasted'] == [str(source)]
        assert source.exists()
        assert (tree / 'dst' / 'note.txt').read_text(encoding='utf-8') == 'hello'

    def test_move_removes_source(self, svc, tree):
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'move', str(tree / 'dst'), mode='python')

        assert result['pasted'] == [str(source)]
        assert not source.exists()
        assert (tree / 'dst' / 'note.txt').exists()

    def test_copy_folder_tree(self, svc, tree):
        source = tree / 'src' / 'dir with space'
        svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='python')

        copied = tree / 'dst' / 'dir with space' / '中文 文件.txt'
        assert copied.read_text(encoding='utf-8') == 'hi'
        assert (source / '中文 文件.txt').exists()

    def test_pasting_twice_renames_on_conflict(self, svc, tree):
        """重名不覆盖，按 'name (1).ext' 递增——和新建文件夹同一套规则。"""
        source = tree / 'src' / 'note.txt'
        svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='python')
        svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='python')

        assert (tree / 'dst' / 'note.txt').exists()
        assert (tree / 'dst' / 'note (1).txt').exists()
        assert not (tree / 'dst' / 'note (2).txt').exists()

    def test_move_onto_own_folder_is_skipped(self, svc, tree):
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'move', str(tree / 'src'), mode='python')

        assert result['pasted'] == []
        assert result['skipped'][0]['reason'] == 'already in this folder'
        assert source.exists()

    def test_folder_into_itself_is_skipped(self, svc, tree):
        source = tree / 'src'
        inner = tree / 'src' / 'dir with space'
        result = svc.paste([str(source)], 'copy', str(inner), mode='python')

        assert result['pasted'] == []
        assert 'into itself' in result['skipped'][0]['reason']

    def test_missing_source_is_reported(self, svc, tree):
        ghost = str(tree / 'src' / 'gone.txt')
        result = svc.paste([ghost], 'copy', str(tree / 'dst'), mode='python')

        assert result['pasted'] == []
        assert result['errors'][0]['error'] == 'Path not found'

    def test_bad_arguments(self, svc, tree):
        source = str(tree / 'src' / 'note.txt')
        with pytest.raises(ValueError):
            svc.paste([source], 'teleport', str(tree / 'dst'), mode='python')
        with pytest.raises(ValueError):
            svc.paste([source], 'copy', str(tree / 'dst'), mode='carrier')
        with pytest.raises(NotADirectoryError):
            svc.paste([source], 'copy', source, mode='python')
        with pytest.raises(FileNotFoundError):
            svc.paste([source], 'copy', str(tree / 'nope'), mode='python')

    def test_error_on_one_item_does_not_stop_the_rest(self, svc, tree, monkeypatch):
        sources = [str(tree / 'src' / 'note.txt'), str(tree / 'src' / 'dir with space')]
        original = FileService._copy_one

        def fail_folder(self, src, dst_dir):
            if os.path.isdir(src):
                raise PermissionError('Access is denied')
            return original(self, src, dst_dir)

        monkeypatch.setattr(FileService, '_copy_one', fail_folder)
        result = svc.paste(sources, 'copy', str(tree / 'dst'), mode='python')

        assert result['pasted'] == [sources[0]]
        assert result['errors'][0]['path'] == sources[1]


class TestPasteShellEngine:
    @requires_shell
    def test_silent_copy_uses_shell(self, svc, tree):
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='silent')

        assert result['engine'] == 'shell'
        assert source.exists()
        assert (tree / 'dst' / 'note.txt').exists()

    @requires_shell
    def test_silent_move_uses_shell(self, svc, tree):
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'move', str(tree / 'dst'), mode='silent')

        assert result['engine'] == 'shell'
        assert not source.exists()
        assert (tree / 'dst' / 'note.txt').exists()

    @requires_shell
    def test_pTo_is_treated_as_directory_for_multiple_items(self, svc, tree):
        """pTo 必须是“目标目录”：误用 FOF_MULTIDESTFILES 时 shell 会去复制
        dst 本身（实测变成 'dst - 副本'），这里锁住正确行为。"""
        sources = [str(tree / 'src' / 'note.txt'), str(tree / 'src' / 'dir with space')]
        result = svc.paste(sources, 'copy', str(tree / 'dst'), mode='silent')

        assert result['engine'] == 'shell'
        assert (tree / 'dst' / 'note.txt').exists()
        assert (tree / 'dst' / 'dir with space' / '中文 文件.txt').exists()
        # shell 没有把目标目录自己复制一份出去（与名称、语言无关）
        assert sorted(p.name for p in tree.iterdir()) == ['dst', 'src']

    @requires_shell
    def test_silent_copy_renames_instead_of_overwriting(self, svc, tree):
        """shell 引擎下同名不覆盖，由系统按本地化规则改名。"""
        source = tree / 'src' / 'note.txt'
        svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='silent')
        second = svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='silent')

        assert second['engine'] == 'shell'
        copied = sorted(p.name for p in (tree / 'dst').iterdir())
        assert 'note.txt' in copied
        assert len(copied) == 2  # 第二份被 shell 改名，没有覆盖第一份
        assert (tree / 'dst' / 'note.txt').read_text(encoding='utf-8') == 'hello'

    @requires_shell
    def test_native_mode_falls_back_when_shell_refused(self, svc, tree, monkeypatch):
        """shell 引擎不可用（权限、COM 异常等）时仍然完成粘贴。"""
        from services.shell_operation import ShellOperationError

        def refuse(*args, **kwargs):
            raise ShellOperationError('shell unavailable', code=5)

        monkeypatch.setattr(svc.shell_svc, 'copy_to', refuse)
        source = tree / 'src' / 'note.txt'
        result = svc.paste([str(source)], 'copy', str(tree / 'dst'), mode='native')

        assert result['engine'] == 'python'
        assert (tree / 'dst' / 'note.txt').exists()


# ---------------------------------------------------------------------- #
# End to end: 系统剪贴板 → 粘贴
# ---------------------------------------------------------------------- #
class TestClipboardToPaste:
    @requires_windows
    def test_cut_then_paste_moves_file(self, clip, svc, tree):
        source = tree / 'src' / 'note.txt'
        clip.cut_files([str(source)])

        state = clip.get_state()
        result = svc.paste(state['paths'], state['operation'], str(tree / 'dst'), mode='python')

        assert result['operation'] == 'move'
        assert not source.exists()
        assert (tree / 'dst' / 'note.txt').exists()
        # 粘贴后源已消失，剪贴板不再声称可粘贴
        assert clip.get_state()['available'] is False

    @requires_windows
    def test_copy_then_paste_twice_keeps_source(self, clip, svc, tree):
        source = tree / 'src' / 'note.txt'
        clip.copy_files([str(source)])

        for _ in range(2):
            state = clip.get_state()
            svc.paste(state['paths'], state['operation'], str(tree / 'dst'), mode='python')
            assert clip.get_state()['available'] is True  # 复制状态可重复粘贴

        assert source.exists()
        assert (tree / 'dst' / 'note.txt').exists()
        assert (tree / 'dst' / 'note (1).txt').exists()
