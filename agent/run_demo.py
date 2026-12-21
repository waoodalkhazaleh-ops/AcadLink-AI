"""Try the agent from the terminal.

    python run_demo.py                 # scripted demo (student + chair)
    python run_demo.py --chat          # chat with the agent yourself
    python run_demo.py --chat --trace  # also print every decision step

Uses preprocessing/output/chunks.jsonl when it exists, otherwise the
small examples/sample_chunks.jsonl.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agentic import AcademicAgent, ChairService, InquiryStore
from agentic.baselines import ExtractiveGenerator, KeywordAnalyzer, KeywordRetriever

HERE = Path(__file__).resolve().parent
DEFAULT_CHUNKS = HERE.parent / "preprocessing" / "output" / "chunks.jsonl"
SAMPLE_CHUNKS = HERE / "examples" / "sample_chunks.jsonl"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def build(chunks_path: Path, db: str):
    store = InquiryStore(db)
    agent = AcademicAgent(KeywordAnalyzer(), KeywordRetriever.from_jsonl(chunks_path),
                          ExtractiveGenerator(), store)
    return agent, ChairService(store)


def show(resp, trace: bool) -> None:
    print(f"  [{resp.action.value}] status={resp.status.value if resp.status else '-'}"
          f" inquiry={resp.inquiry_id} flags={resp.flags}")
    for line in resp.message.splitlines():
        print("  │ " + line)
    for c in resp.citations:
        print(f"  ↳ {c.document_title} ({c.verification_status}) [{c.chunk_id}]")
    if trace:
        for step in resp.trace:
            print(f"    · {step.step}: {step.detail} {json.dumps(step.data, ensure_ascii=False)}")
    print()


def scripted(agent: AcademicAgent, chair: ChairService, trace: bool) -> None:
    student = "student_2021001"
    print("=" * 70 + "\nالطالب\n" + "=" * 70)
    for q in ["مرحبا",
              "شو شروط جهة التدريب الميداني؟",
              "كم ساعة معتمدة لمشروع تخرج 1 وشو متطلبه السابق؟",
              "تدريب",                       # unclear -> clarification
              "التدريب الميداني، كم تقرير لازم أسلم؟",  # reply to the clarification
              "بدي استثناء من شرط ال90 ساعة عشان ظرف خاص",
              "متى بتنزل علامات مشروع التخرج على البوابة؟",  # knowledge gap
              "شو سعر الدولار اليوم",
              "شو صار بطلبي؟"]:
        print(f"> {q}")
        show(agent.handle(student, q), trace)

    print("=" * 70 + "\nرئيسة القسم\n" + "=" * 70)
    queue = chair.review_queue()
    print(f"طلبات قيد المراجعة: {len(queue)}")
    for i in queue:
        print(f"  #{i.id} [{i.student_id}] {i.question}\n      السبب: {i.escalation_reason}")
    if queue:
        first = queue[0]
        chair.reply(first.id, "راجعي مكتب القسم يوم الأحد مع ورقة تثبت الظرف، ومنقرر حسب الحالة.")
        print(f"\nردّت رئيسة القسم على الطلب #{first.id}.\n")

    print("> شو صار بطلبي؟")
    show(agent.handle(student, "شو صار بطلبي؟"), trace)

    print("إحصائيات لوحة التحكم:")
    print(json.dumps(chair.stats(), ensure_ascii=False, indent=2))
    print("\nفجوات المعرفة:", [i.question for i in chair.knowledge_gaps()])
    print("إجابات تحتاج تأكيد رئيسة القسم:", [i.id for i in chair.answers_to_check()])


def chat(agent: AcademicAgent, trace: bool) -> None:
    student = "demo_student"
    print("اكتب سؤالك (exit للخروج، bad <رقم> إذا الإجابة ما فادتك)\n")
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text == "exit":
            break
        if text.startswith("bad "):
            show(agent.not_helpful(student, int(text.split()[1])), trace)
            continue
        show(agent.handle(student, text), trace)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chunks", type=Path, default=None)
    parser.add_argument("--db", default=":memory:", help="SQLite file (default: in memory)")
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()

    chunks = args.chunks or (DEFAULT_CHUNKS if DEFAULT_CHUNKS.exists() else SAMPLE_CHUNKS)
    print(f"knowledge base: {chunks}\n")
    agent, chair = build(chunks, args.db)
    if args.chat:
        chat(agent, args.trace)
    else:
        scripted(agent, chair, args.trace)


if __name__ == "__main__":
    main()
