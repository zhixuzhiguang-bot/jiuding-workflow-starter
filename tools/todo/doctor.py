"""Offline dependency and disposable workbook round-trip check."""
import json, tempfile
from pathlib import Path
def main():
    import tkinter
    import openpyxl
    from init_workbook import initialize
    from store import Store,new_record
    with tempfile.TemporaryDirectory() as temporary:
        path=initialize(Path(temporary)/'tasks.xlsx');store=Store(path)
        rows,revision=store.load(); assert rows==[]
        store.save([new_record(名字='Synthetic smoke')],revision)
        assert Store(path).load()[0][0]['名字']=='Synthetic smoke'
    print(json.dumps({'status':'PASS','openpyxl':openpyxl.__version__,'tkinter_import':True,'workbook_roundtrip':True}))
if __name__=='__main__':main()
