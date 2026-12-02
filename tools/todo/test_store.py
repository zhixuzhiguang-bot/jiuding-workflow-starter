"""Focused runtime persistence tests. Only disposable workbooks are written."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime

from openpyxl import Workbook, load_workbook
from store import Store, ConflictError, ValidationError, HEADERS, new_record


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'tasks.xlsx'
        workbook = Workbook()
        workbook.active.title = '任务'
        workbook.active.append(HEADERS)
        workbook.create_sheet('说明')['A1'] = '保留原说明'
        workbook.save(self.path)
        workbook.close()
        self.store = Store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_create_update_delete_and_restart(self):
        rows, revision = self.store.load()
        self.assertEqual(rows, [])
        entry = new_record(名字='研究任务', 当前任务='长中文\n' * 2000)
        revised = self.store.save([entry], revision)
        rows, reread = Store(self.path).load()
        self.assertEqual(revised, reread)
        self.assertEqual(rows, [entry])
        rows[0]['状态'] = '完成'
        self.store.save(rows, reread)
        rows, reread = self.store.load()
        self.assertEqual(rows[0]['ID'], entry['ID'])
        self.store.save([], reread)
        self.assertEqual(self.store.load()[0], [])
        workbook = load_workbook(self.path)
        self.assertEqual(workbook['说明']['A1'].value, '保留原说明')
        workbook.close()
        self.assertEqual(len(list((self.path.parent / 'backups').glob('*.xlsx'))), 3)

    def test_external_change_rejects_stale_save_and_keeps_draft(self):
        _, revision = self.store.load()
        draft = new_record(名字='界面草稿')
        workbook = load_workbook(self.path)
        workbook['任务'].append([new_record()['ID'], '外部任务', '搁置', '教学', '', '', '', ''])
        workbook.save(self.path)
        workbook.close()
        before = self.path.read_bytes()
        with self.assertRaises(ConflictError):
            self.store.save([draft], revision)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(draft['名字'], '界面草稿')
        self.assertEqual(self.store.load()[0][0]['名字'], '外部任务')

    def test_excel_lock_and_process_lock(self):
        _, revision = self.store.load()
        excel_lock = self.path.with_name('~$' + self.path.name)
        excel_lock.write_text('busy')
        with self.assertRaises(ConflictError):
            self.store.save([], revision)
        excel_lock.unlink()
        with self.store._write_lock():
            with self.assertRaises(ConflictError):
                Store(self.path).save([], revision)

    def test_validation_and_blank_dates(self):
        _, revision = self.store.load()
        entry = new_record(名字='空日期')
        self.store.save([entry], revision)
        for changes in ({'状态': '非法'}, {'分类': '新类'}, {'开始时间': '2026-02-30'}, {'开始时间': '2026/12/02'}, {'开始时间': '2026-12-03', '结束时间': '2026-12-02'}, {'ID': ''}):
            rows, current = self.store.load()
            rows[0].update(changes)
            before = self.path.read_bytes()
            with self.assertRaises(ValidationError):
                self.store.save(rows, current)
            self.assertEqual(self.path.read_bytes(), before)
        rows, current = self.store.load()
        with self.assertRaises(ValidationError):
            self.store.save(rows + rows, current)

    def test_native_dates_and_literal_formula_text(self):
        workbook = load_workbook(self.path)
        entry = new_record(名字='日期')
        workbook['任务'].append([entry[key] or None for key in HEADERS])
        workbook['任务']['F2'] = datetime(2026, 12, 2, 13, 30)
        workbook.save(self.path)
        workbook.close()
        rows, revision = self.store.load()
        self.assertEqual(rows[0]['开始时间'], '2026-12-02 13:30:00')
        rows[0]['注意事项'] = '=HYPERLINK("https://example.com")'
        self.store.save(rows, revision)
        self.assertEqual(self.store.load()[0][0]['注意事项'], rows[0]['注意事项'])
        workbook = load_workbook(self.path)
        self.assertEqual(workbook['任务']['H2'].data_type, 's')
        workbook.close()

    def test_runtime_save_uses_native_excel_dates(self):
        _, revision = self.store.load()
        entry = new_record(名字='原生日期', 开始时间='2026-12-02', 结束时间='2026-12-03 14:25')
        self.store.save([entry], revision)
        workbook = load_workbook(self.path)
        self.assertIsInstance(workbook['任务']['F2'].value, datetime)
        self.assertEqual(workbook['任务']['F2'].number_format, 'yyyy-mm-dd')
        self.assertEqual(workbook['任务']['G2'].number_format, 'yyyy-mm-dd hh:mm:ss')
        self.assertEqual(workbook['任务']['G2'].value, datetime(2026, 12, 3, 14, 25))
        workbook.close()
        rows, _ = self.store.load()
        self.assertEqual(rows[0]['开始时间'], '2026-12-02')
        self.assertEqual(rows[0]['结束时间'], '2026-12-03 14:25:00')

    def test_failed_replace_and_late_conflict_preserve_original(self):
        _, revision = self.store.load()
        before = self.path.read_bytes()
        with patch('store.os.replace', side_effect=PermissionError('busy')):
            with self.assertRaises(ConflictError):
                self.store.save([new_record(名字='未保存')], revision)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob('.tasks-*.xlsx')), [])
        original_check = self.store._check_version
        checks = [0]
        def late_change(expected):
            checks[0] += 1
            if checks[0] == 2:
                workbook = load_workbook(self.path)
                workbook['说明']['A1'] = '外部新内容'
                workbook.save(self.path)
                workbook.close()
            return original_check(expected)
        with patch.object(self.store, '_check_version', side_effect=late_change):
            with self.assertRaises(ConflictError):
                self.store.save([new_record(名字='草稿保留')], revision)
        workbook = load_workbook(self.path)
        self.assertEqual(workbook['说明']['A1'].value, '外部新内容')
        self.assertIsNone(workbook['任务']['A2'].value)
        workbook.close()

    def test_excel_new_rows_receive_persistent_ids_and_survive_sort_delete(self):
        workbook = load_workbook(self.path)
        workbook['任务'].append([None, 'Excel 新增甲', '进行', '科研', '当前任务甲', None, None, ''])
        workbook['任务'].append([' ', 'Excel 新增乙', '搁置', '教学', '当前任务乙', None, None, ''])
        workbook.save(self.path)
        workbook.close()
        original = self.path.read_bytes()
        rows, revision = self.store.load()
        self.assertNotEqual(self.path.read_bytes(), original)
        self.assertEqual(len({row['ID'] for row in rows}), 2)
        self.assertTrue(all(row['ID'].strip() for row in rows))
        self.assertEqual(self.store.load(), (rows, revision))
        identities = {row['名字']: row['ID'] for row in rows}
        workbook = load_workbook(self.path)
        sheet = workbook['任务']
        for index, record in enumerate(reversed(rows), 2):
            for col, header in enumerate(HEADERS, 1):
                sheet.cell(index, col).value = record[header] or None
        sheet.delete_rows(3)
        workbook.save(self.path)
        workbook.close()
        after, _ = self.store.load()
        self.assertEqual(len(after), 1)
        self.assertEqual(after[0]['名字'], 'Excel 新增乙')
        self.assertEqual(after[0]['ID'], identities['Excel 新增乙'])

    def test_missing_id_excel_lock_preserves_source_and_stale_draft(self):
        _, draft_version = self.store.load()
        draft = new_record(名字='既有 UI 草稿')
        workbook = load_workbook(self.path)
        workbook['任务'].append([None, '外部新增', '进行', '其他', '', None, None, ''])
        workbook.save(self.path)
        workbook.close()
        external = self.path.read_bytes()
        excel_lock = self.path.with_name('~$' + self.path.name)
        excel_lock.write_text('editing')
        with self.assertRaises(ConflictError):
            self.store.load()
        self.assertEqual(self.path.read_bytes(), external)
        excel_lock.unlink()
        rows, _ = self.store.load()
        self.assertTrue(rows[0]['ID'])
        current = self.path.read_bytes()
        with self.assertRaises(ConflictError):
            self.store.save([draft], draft_version)
        self.assertEqual(self.path.read_bytes(), current)
        self.assertEqual(draft['名字'], '既有 UI 草稿')


if __name__ == '__main__':
    unittest.main(verbosity=2)
