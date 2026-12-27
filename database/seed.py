"""حسابات العرض: طالبين تجريبيين وحساب رئيسة القسم وحساب الأدمن.

    python -m database.seed                                   # ينشئ الحسابات، أو يرجّع كلمات مرورها لقيم .env
    python -m database.seed --add 2100908001 "اسم الطالبة"     # حساب إضافي (يسأل عن كلمة المرور)

الإعدادات (من .env أو من Environment على Render، وما بتنكتب بالكود):
    DEMO_PASSWORD    كلمة مرور student1 و student2
    CHAIR_USERNAME   اسم مستخدم رئيسة القسم (الافتراضي suhaila)
    CHAIR_PASSWORD   كلمة مرور رئيسة القسم (إذا فاضية بتاخد DEMO_PASSWORD)
    ADMIN_PASSWORD   كلمة مرور admin أول مرة بس (إذا فاضية بتاخد DEMO_PASSWORD)

كل ما ينشغل (Render بيشغّله مع كل نشر) بيرجّع كلمات المرور والأدوار لهالقيم، فتغيير كلمة المرور
بيصير من الإعدادات بس، حتى لو قاعدة البيانات أونلاين ومحفوظ فيها الحساب من قبل. إلا admin: بينعمل مرة وحدة، وبعدها بيغيّر
كلمة مروره من صفحة الإعدادات بالموقع.
"""
from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sys

from database.store import Store

STUDENTS = [("student1", "طالبة تجريبية"), ("student2", "طالب تجريبي")]
CHAIR_NAME = "رئيسة القسم"
OLD_CHAIR = "chair"
ADMIN = ("admin", "مسؤول النظام")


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

    demo = os.environ.get("DEMO_PASSWORD", "").strip()
    chair_user = os.environ.get("CHAIR_USERNAME", "").strip() or "suhaila"
    chair_pass = os.environ.get("CHAIR_PASSWORD", "").strip() or demo
    generated = None
    if not demo:
        generated = demo = secrets.token_urlsafe(8)
    if not chair_pass:
        chair_pass = demo

    if chair_user.lower() != OLD_CHAIR and store.rename_user(OLD_CHAIR, chair_user):
        print(f"حساب رئيسة القسم صار اسمه {chair_user} بدل {OLD_CHAIR}.")

    accounts = [(u, n, demo, "student") for u, n in STUDENTS] + [(chair_user, CHAIR_NAME, chair_pass, "chair")]
    for username, name, password, role in accounts:
        if generated and store.login(username, "") is None and _exists(store, username):
            continue          # بدون كلمة مرور بالإعدادات ما بنغيّر حساب موجود
        if store.reset_user(username, name, password, role):
            print(f"{username}: كلمة المرور من الإعدادات.")
        else:
            store.add_user(username, name, password, role)
            print(f"{username}: انعمل.")
    if not _exists(store, ADMIN[0]):
        store.add_user(*ADMIN, os.environ.get("ADMIN_PASSWORD", "").strip() or demo, "admin")
        print(f"{ADMIN[0]}: انعمل.")
    if generated:
        print(f"كلمة المرور للحسابات الجديدة: {generated}   (احفظيها، أو حطي DEMO_PASSWORD بالإعدادات)")


def _exists(store: Store, username: str) -> bool:
    with store._db() as db:
        return db.execute("SELECT 1 FROM users WHERE lower(username) = lower(?)", (username,)).fetchone() is not None


if __name__ == "__main__":
    main()
