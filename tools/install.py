"""Install Python dependencies in an isolated environment."""
import argparse, pathlib, subprocess, sys, venv
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--venv',default='.venv');a=p.parse_args()
root=pathlib.Path(__file__).resolve().parent
target=pathlib.Path(a.venv).resolve()
if not (target/'pyvenv.cfg').is_file():
 if target.exists() and any(target.iterdir()):raise SystemExit('Target exists and is not a virtual environment')
 venv.EnvBuilder(with_pip=True).create(target)
python=target/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
subprocess.run([str(python),'-m','pip','install','-r',str(root/'requirements.txt')],check=True)
print('Installed. Run:',python,root/'doctor.py')
