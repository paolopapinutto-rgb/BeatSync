"""Riga nascosta per le note della release (la legge update.check_light):

    python scripts/riga_release.py BeatSync_App.zip
    → <!-- beatsync-app versione=0.9.6 build=123 base=1 -->
"""
import re
import sys
import zipfile


def riga(zip_path):
    t = zipfile.ZipFile(zip_path).read("app/beatsync/__init__.py").decode("utf-8")

    def v(nome):
        return re.search(r"^%s\s*=\s*\"?([^\"\n#]+?)\"?\s*(#.*)?$" % nome, t, re.M).group(1)
    return "<!-- beatsync-app versione=%s build=%s base=%s -->" % (
        v("__version__"), v("__build__"), v("BASE_MINIMA"))


if __name__ == "__main__":
    print(riga(sys.argv[1]))
