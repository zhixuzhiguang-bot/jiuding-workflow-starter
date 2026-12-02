"""Excel is the task data source. UI drafts are owned by the caller.

The initial workbook is authored separately with Artifact Tool. Runtime changes
use openpyxl to retain the workbook's sheets, cell formatting and validations.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import tempfile
import uuid

from openpyxl import load_workbook

HEADERS = ['ID', '名字', '状态', '分类', '当前任务', '开始时间', '结束时间', '注意事项']
STATUSES = ('进行', '搁置', '完成', '取消')
CATEGORIES = ('科研', '教学', '行政', '其他')
DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$')


class StoreError(Exception):
    """A workbook cannot currently be read or saved."""


class ConflictError(StoreError):
    """The source changed, is locked, or another save is in progress."""


class ValidationError(StoreError):
    """Workbook/task data violates the public task schema."""


def new_record(**fields):
    record = {key: '' for key in HEADERS}
    record.update({'ID': str(uuid.uuid4()), '状态': '进行', '分类': '其他'})
    record.update(fields)
    return record


def _text(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        if value.tzinfo:
            raise ValidationError('日期请使用本地时间，不附时区。')
        return value.isoformat(sep=' ', timespec='seconds')
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        raise ValidationError('任务字段请填写文字；ID 必须是文字。')
    return value


def _parse_date(value, field, row):
    if not value:
        return None
    if not DATE_PATTERN.fullmatch(value):
        raise ValidationError(f'第 {row} 条任务的{field}格式应为 YYYY-MM-DD，可加 HH:MM。')
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f'第 {row} 条任务的{field}不是有效日期。') from exc


def validate(records):
    """Return normalized copies; never modify the caller's pending edits."""
    normalized = []
    ids = set()
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            raise ValidationError(f'第 {index} 条任务应为字段字典。')
        unknown = set(record) - set(HEADERS)
        if unknown:
            raise ValidationError(f'第 {index} 条任务含未知字段：{", ".join(sorted(unknown))}')
        row = {key: _text(record.get(key)) for key in HEADERS}
        identity = row['ID']
        if not identity.strip() or identity != identity.strip():
            raise ValidationError(f'第 {index} 条任务缺少 ID，或 ID 两端有空格。')
        if identity in ids:
            raise ValidationError(f'ID 重复：{identity}。请为新增任务使用独立 ID。')
        ids.add(identity)
        if not row['名字'].strip():
            raise ValidationError(f'第 {index} 条任务缺少名字。')
        if row['状态'] not in STATUSES:
            raise ValidationError(f'第 {index} 条任务状态须为：{"、".join(STATUSES)}。')
        if row['分类'] not in CATEGORIES:
            raise ValidationError(f'第 {index} 条任务分类须为：{"、".join(CATEGORIES)}。')
        for key, value in row.items():
            if len(value) > 32767:
                raise ValidationError(f'第 {index} 条任务的{key}超过 Excel 单格 32767 字符。')
            if any(ord(c) < 32 and c not in '\t\n\r' for c in value):
                raise ValidationError(f'第 {index} 条任务的{key}含无效控制字符。')
        start = _parse_date(row['开始时间'], '开始时间', index)
        end = _parse_date(row['结束时间'], '结束时间', index)
        if start and end and end < start:
            raise ValidationError(f'第 {index} 条任务的结束时间早于开始时间。')
        normalized.append(row)
    return normalized


class Store:
    def __init__(self, path, sheet_name='任务'):
        self.path = Path(path).resolve()
        self.sheet_name = sheet_name
        self.lock_path = self.path.with_name(self.path.name + '.write.lock')

    @staticmethod
    def _revision(data):
        return hashlib.sha256(data).hexdigest()

    def _read_bytes(self):
        try:
            return self.path.read_bytes()
        except OSError as exc:
            raise StoreError(f'无法读取任务表：{exc}') from exc

    def _sheet(self, workbook):
        if self.sheet_name not in workbook.sheetnames:
            raise ValidationError(f'任务表缺少工作表“{self.sheet_name}”。')
        sheet = workbook[self.sheet_name]
        if [sheet.cell(1, col).value for col in range(1, 9)] != HEADERS:
            raise ValidationError('任务表第一行须按顺序保留：' + '、'.join(HEADERS))
        return sheet

    def load(self):
        data = self._read_bytes()
        workbook = None
        try:
            workbook = load_workbook(BytesIO(data), data_only=False)
            sheet = self._sheet(workbook)
            records = []
            assigned_ids = False
            for cells in sheet.iter_rows(min_row=2, max_col=8):
                if all(cell.value is None or cell.value == '' for cell in cells):
                    continue
                if any(cell.data_type == 'f' for cell in cells):
                    raise ValidationError(f'Excel 第 {cells[0].row} 行含公式；任务字段请填文字。')
                values = [cell.value for cell in cells]
                for pos in (5, 6):
                    if isinstance(values[pos], datetime) and cells[pos].number_format == 'yyyy-mm-dd':
                        values[pos] = values[pos].date().isoformat()
                record = dict(zip(HEADERS, values))
                # Excel users can append ordinary rows without manufacturing IDs.
                # Persist generated IDs before exposing them to the UI: refresh,
                # sorting and restart must see the same identity.
                if record['ID'] is None or (isinstance(record['ID'], str) and not record['ID'].strip()):
                    record['ID'] = str(uuid.uuid4())
                    assigned_ids = True
                records.append(record)
            records = validate(records)
            revision = self._revision(data)
            if assigned_ids:
                # save() holds the OS write lock and checks the source snapshot
                # before writing. A busy Excel or racing writer raises rather
                # than returning transient IDs or overwriting their edits.
                workbook.close()
                workbook = None
                revision = self.save(records, revision)
            return records, revision
        except StoreError:
            raise
        except Exception as exc:
            raise StoreError(f'无法解析任务表，请检查 Excel 文件是否完整：{exc}') from exc
        finally:
            if workbook is not None:
                workbook.close()

    def _check_excel_lock(self):
        if self.path.with_name('~$' + self.path.name).exists():
            raise ConflictError('Excel 正在编辑任务表。请关闭 Excel 后再保存；当前编辑内容已保留。')

    @contextmanager
    def _write_lock(self):
        """An OS lock is released even if a process exits unexpectedly."""
        try:
            handle = self.lock_path.open('a+b')
        except OSError as exc:
            raise ConflictError(f'无法取得任务表写入锁：{exc}') from exc
        locked = False
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError as exc:
                raise ConflictError('另一窗口正在保存任务表，请稍后重试；当前编辑内容已保留。') from exc
            yield
        finally:
            if locked:
                handle.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            handle.close()

    def _check_version(self, expected_revision):
        self._check_excel_lock()
        data = self._read_bytes()
        if self._revision(data) != expected_revision:
            raise ConflictError('任务表已被外部修改。请先重新载入并核对，再合并当前编辑内容；未覆盖原表。')
        return data

    def save(self, records, expected_revision):
        records = validate(records)
        if not expected_revision:
            raise ConflictError('缺少源版本，请先读取任务表后再保存。')
        temporary = None
        workbook = None
        with self._write_lock():
            original = self._check_version(expected_revision)
            try:
                workbook = load_workbook(BytesIO(original), data_only=False)
                sheet = self._sheet(workbook)
                old_count = sheet.max_row
                # Clear values only, retaining the original formatting and validation.
                for row in sheet.iter_rows(min_row=2, max_row=max(old_count, len(records) + 1), max_col=8):
                    for cell in row:
                        cell.value = None
                for index, record in enumerate(records, 2):
                    for col, key in enumerate(HEADERS, 1):
                        cell = sheet.cell(index, col)
                        cell.value = record[key] or None
                        if key in ('开始时间', '结束时间') and record[key]:
                            moment = datetime.fromisoformat(record[key])
                            if len(record[key]) == 10:
                                cell.value = moment.date()
                                cell.number_format = 'yyyy-mm-dd'
                            else:
                                cell.value = moment
                                cell.number_format = 'yyyy-mm-dd hh:mm:ss'
                        # A leading '=' remains text, never an executable formula.
                        elif record[key]:
                            cell.data_type = 's'
                sheet.auto_filter.ref = f'A1:H{max(1, len(records) + 1)}'
                for table in sheet.tables.values():
                    if table.ref.startswith('A1:H'):
                        table.ref = f'A1:H{max(2, len(records) + 1)}'
                        if table.autoFilter is not None:
                            table.autoFilter.ref = table.ref
                descriptor, temp_name = tempfile.mkstemp(prefix='.' + self.path.stem + '-', suffix='.xlsx', dir=self.path.parent)
                os.close(descriptor)
                temporary = Path(temp_name)
                workbook.save(temporary)
                workbook.close()
                workbook = None
                with temporary.open('r+b') as pending:
                    pending.flush()
                    os.fsync(pending.fileno())
                saved_data = temporary.read_bytes()
                self._check_version(expected_revision)
                backups = self.path.parent / 'backups'
                backups.mkdir(exist_ok=True)
                backup = backups / f'{self.path.stem}_{datetime.now():%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:8]}.xlsx'
                with backup.open('xb') as prior:
                    prior.write(original)
                    prior.flush()
                    os.fsync(prior.fileno())
                # Recheck after backup creation: external edits must remain authoritative.
                self._check_version(expected_revision)
                os.replace(temporary, self.path)
                temporary = None
                return self._revision(saved_data)
            except StoreError:
                raise
            except PermissionError as exc:
                raise ConflictError('任务表被 Excel 或其他程序占用，保存未完成；当前编辑内容已保留。') from exc
            except Exception as exc:
                raise StoreError(f'任务表保存未完成，当前编辑内容已保留：{exc}') from exc
            finally:
                if workbook is not None:
                    workbook.close()
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
