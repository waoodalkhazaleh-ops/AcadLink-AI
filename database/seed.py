"""حسابات تجريبية للعرض.

    python -m database.seed                                   # ينشئ الحسابات الأربعة
    python -m database.seed --add 2100908001 "اسم الطالبة"     # حساب إضافي (يسأل عن كلمة المرور)
"""
from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sqlite3
import sys

from database.store import Store

DEMO = [("student1", "طالبة تجريبية", "student"), ("student2", "طالب تجريبي", "student"),
        ("chair", "رئيسة القسم", "chair"), ("admin", "مسؤول النظام", "admin")]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--add", nargs=2, metavar=("USERNAME", "NAME"))
    ap.add_argument("--role", choices=("student", "chair", "admin"), default="student")
    args = ap.parse_args()
    store = Store()
    if args.add:
        store.add_user(*args.add, getpass.getpass("كلمة المرور: "), args.role)
        print("أُضيف الحساب.")
        return
    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(8)
    created = []
    for username, name, role in DEMO:
        try:
            store.add_user(username, name, password, role)
            created.append(username)
        except sqlite3.IntegrityError:
            pass
    if created:
        print("الحسابات:", "، ".join(created))
        print("كلمة المرور:", "من ملف .env" if os.environ.get("DEMO_PASSWORD") else f"{password}   (احفظيها، لن تظهر مرة ثانية)")
    else:
        print("الحسابات التجريبية موجودة من قبل.")


if __name__ == "__main__":
    main()
