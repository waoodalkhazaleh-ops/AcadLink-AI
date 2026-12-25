# مصادر أُخذت يدوياً (قاعدة الإنقاذ في مرجع الفريق)

| الملف | الصفحة الرسمية | تاريخ الأخذ | لماذا يدوياً |
|---|---|---|---|
| `calendar_2026_bachelor.tsv` | https://aabu.edu.jo/ar/pages/academiccalendar.aspx (السنة 2026، بكالوريوس) | 2026-12-25 | قائمة السنوات كانت فاضية وقت الجمع الآلي في 19/12 |
| `plan_908_2022.txt` | https://web2.aabu.edu.jo/plan/plan_mat.jsp?a=9&b=908&c=2022&f=0&g=0 | 2026-12-25 | الجمع الآلي كان يأخذ خطة 2026 فقط |
| `schedule_changes_2026-12-25.txt` | https://web2.aabu.edu.jo/nara/reg/MatProgram/mat_program_main.jsp | 2026-12-25 | الفرق عن جمع 19/12: 22 شعبة جديدة أو معدّلة، و8 حُذفت |

صيغة ملف الشعب: السطر العادي شعبة جديدة أو معدّلة، `-` شعبة حُذفت، `!` قائمة الشعب المغلقة وقت الأخذ.

الإدخال: `python scraper/import_manual.py` ثم `python scraper/run_scraper.py --kb-only`.
