"""Offline installation checks; does not start collectors or access accounts."""
import importlib.util,json,shutil,sys
from pathlib import Path
root=Path(__file__).resolve().parent
dependencies={n:importlib.util.find_spec(n) is not None for n in ['openpyxl','pandas','jinja2','msal','msal_extensions','tzdata','tkinter','psutil']}
tools=['todo','sisuan','csv-to-latex','eta-estimator','shared-task-pool','hpc-result-archive','mail-monitor','scholar-monitor','copy-review','advanced-health']
result={'python':sys.version.split()[0],'python_supported':sys.version_info>=(3,11),'dependencies':dependencies,'tools':{n:(root/n).is_dir() for n in tools},'optional':{n:shutil.which(n) is not None for n in ['pwsh','powershell','ssh','pdflatex','codex']},'external_configuration':{'mail-monitor':'Configure an account and authorized Graph authentication; run its doctor.','scholar-monitor':'Configure your Scholar profile and existing baseline; run its doctor.','sisuan':'Windows .NET Framework C# compiler and WinForms required.','advanced-health':'Configure an OpenSSH host alias and site Slurm environment.'}}
print(json.dumps(result,ensure_ascii=False,indent=2))
sys.exit(0 if result['python_supported'] and all(dependencies.values()) and all(result['tools'].values()) else 1)
