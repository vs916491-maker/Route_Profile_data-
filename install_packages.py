"""One-time install of the Python packages for Route Importer (replaces install.bat).

Double-click this file, or open it in IDLE / VS Code and Run (F5).
- Installs for your Windows user only (--user): no admin rights needed.
- If a 'wheels' folder is next to this file (made by make_offline_bundle.py on a
  PC with internet), it installs from there with no internet at all.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REQ = os.path.join(HERE, "requirements.txt")
WHEELS = os.path.join(HERE, "wheels")


PACKAGES = [("numpy", "numpy"), ("openpyxl", "openpyxl"), ("pypdfium2", "pypdfium2"), ("ezdxf", "ezdxf"),
            ("rapidocr_onnxruntime", "rapidocr_onnxruntime"), ("xlrd", "xlrd")]
# the tool works without these; only one feature needs them
OPTIONAL = {"xlrd": "needed only for an ITINER template saved as .xls - put xlrd-*.whl in 'wheels', "
                    "or save the template as .xlsx in Excel"}


def _importable(mod):
    import importlib
    importlib.invalidate_caches()
    try:
        importlib.import_module(mod)
        return True
    except Exception:
        return False


def run(args):
    print(">", " ".join(args))
    return subprocess.call(args)


def main():
    print(f"Python {sys.version.split()[0]} at {sys.executable}\n")
    if sys.version_info < (3, 9):
        print("Python 3.9 or newer is needed.")
        return
    cmd = [sys.executable, "-m", "pip", "install", "--user", "-r", REQ]
    if os.path.isdir(WHEELS):
        print("Installing from the local 'wheels' folder (offline)...\n")
        cmd += ["--no-index", "--find-links", WHEELS]
    else:
        print("Installing from the internet (one time only)...\n")
    code = run(cmd)
    if code and os.path.isdir(WHEELS):
        # the wheels folder may be older than requirements.txt (e.g. made before xlrd was added):
        # install whatever is still missing, one by one - first from the folder, then from the internet
        print("\nSome packages are not in the 'wheels' folder - trying them one by one ...\n")
        for mod, pkg in PACKAGES:
            if not _importable(mod):
                if run([sys.executable, "-m", "pip", "install", "--user", "--no-index", "--find-links", WHEELS, pkg]):
                    run([sys.executable, "-m", "pip", "install", "--user", pkg])
    print()
    ok = True
    for mod, _ in PACKAGES + [("tkinter", "")]:
        try:
            __import__(mod)
            print(f"  OK       {mod}")
        except Exception as e:
            if mod in OPTIONAL:
                print(f"  MISSING  {mod}  (optional: {OPTIONAL[mod]})")
                continue
            ok = False
            print(f"  MISSING  {mod}  ({e.__class__.__name__}: {e})")
    print()
    if ok:
        print("All set. Start the tool by double-clicking Route_Importer.pyw")
    else:
        print("Some packages did not install (pip exit code %s)." % code)
        print("If the office network blocks pip: run make_offline_bundle.py on a PC with internet,")
        print("copy the 'wheels' folder here, and run this file again.")
        print("If a package installs but will not import, IT Application Control may be blocking it.")


if __name__ == "__main__":
    try:
        main()
    finally:
        input("\nPress Enter to close")
