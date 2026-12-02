"""Create a new empty task workbook, preserving any existing file."""
import argparse
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation
from store import HEADERS, STATUSES, CATEGORIES

def initialize(path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    book=Workbook(); sheet=book.active; sheet.title='任务'; sheet.append(HEADERS)
    sheet.freeze_panes='A2'; sheet.auto_filter.ref='A1:H1'
    for cell in sheet[1]: cell.font=Font(bold=True)
    for key,width in zip('ABCDEFGH',[38,28,12,12,50,22,22,50]): sheet.column_dimensions[key].width=width
    for column,values in [('C',STATUSES),('D',CATEGORIES)]:
        validation=DataValidation(type='list',formula1='"'+','.join(values)+'"',allow_blank=False)
        sheet.add_data_validation(validation); validation.add(column+'2:'+column+'1048576')
    try:
        with path.open('xb') as target: book.save(target)
    finally: book.close()
    return path

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('path',nargs='?',default=str(Path(__file__).with_name('tasks.xlsx')))
    print(initialize(parser.parse_args().path))
