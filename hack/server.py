# server.py - thin launcher that forwards to app.py
import os, sys, runpy
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
if __name__ == "__main__":
    runpy.run_path(os.path.join(_HERE, "app.py"), run_name="__main__")
