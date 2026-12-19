"""Locate and run the external command-line tools (Poppler, Tesseract, LibreOffice).

Works on Linux, macOS and Windows. A tool is found, in order, from:
  1. an environment variable (e.g. SOFFICE=C:\\Program Files\\LibreOffice\\program\\soffice.exe)
  2. the PATH
  3. common Windows install folders
All text output is decoded as UTF-8 (Windows would otherwise use cp1252 and break Arabic).
"""
import glob
import os
import shutil
import subprocess

ENV = {"pdfinfo": "PDFINFO", "pdftotext": "PDFTOTEXT", "pdftoppm": "PDFTOPPM",
       "tesseract": "TESSERACT", "soffice": "SOFFICE"}
WINDOWS_GLOBS = {
    "soffice": [r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"],
    "tesseract": [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                  r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"],
    "pdfinfo": [r"C:\Program Files\poppler*\Library\bin\pdfinfo.exe", r"C:\poppler*\Library\bin\pdfinfo.exe",
                r"C:\Program Files\poppler*\bin\pdfinfo.exe", r"C:\poppler*\bin\pdfinfo.exe"],
}
WINDOWS_GLOBS["pdftotext"] = [p.replace("pdfinfo", "pdftotext") for p in WINDOWS_GLOBS["pdfinfo"]]
WINDOWS_GLOBS["pdftoppm"] = [p.replace("pdfinfo", "pdftoppm") for p in WINDOWS_GLOBS["pdfinfo"]]

INSTALL_HELP = {
    "pdfinfo": "Poppler", "pdftotext": "Poppler", "pdftoppm": "Poppler",
    "tesseract": "Tesseract OCR (with Arabic 'ara' and English 'eng' language data)",
    "soffice": "LibreOffice",
}

_cache: dict[str, str | None] = {}


def find(name: str) -> str | None:
    if name in _cache:
        return _cache[name]
    path = os.environ.get(ENV.get(name, ""), "") or shutil.which(name)
    if not path and os.name == "nt":
        for pattern in WINDOWS_GLOBS.get(name, []):
            hits = sorted(glob.glob(pattern))
            if hits:
                path = hits[-1]
                break
    _cache[name] = path or None
    return _cache[name]


class MissingTool(RuntimeError):
    pass


def run(name: str, args: list[str], **kw) -> subprocess.CompletedProcess:
    exe = find(name)
    if not exe:
        raise MissingTool(f"'{name}' not found. Install {INSTALL_HELP.get(name, name)} "
                           f"or set the environment variable {ENV.get(name)} to its full path.")
    return subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace", **kw)


def check(need_ocr: bool) -> list[str]:
    """Return a list of human-readable problems (empty = all tools available)."""
    needed = ["pdfinfo", "pdftotext", "soffice"] + (["pdftoppm", "tesseract"] if need_ocr else [])
    problems = [f"- {n}: {INSTALL_HELP[n]} (أو عرّفي المتغير {ENV[n]} بالمسار الكامل)" for n in needed if not find(n)]
    if need_ocr and find("tesseract"):
        langs = run("tesseract", ["--list-langs"]).stdout.split()
        for lang in ("ara", "eng"):
            if lang not in langs:
                problems.append(f"- Tesseract language data '{lang}' is missing")
    return problems
