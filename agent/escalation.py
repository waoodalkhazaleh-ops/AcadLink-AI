"""التحويل إلى رئيسة القسم: ينشئ الطلب، ويربط المكرر بالطلب المفتوح."""
from __future__ import annotations

from agent.similarity import best_match
from database.store import Store

WHY = {
    "personal": "لأنه يحتاج قراراً منها",
    "insufficient": "لأنه من عمل القسم، وجوابه ليس في الوثائق المنشورة",
    "unverified": "لأنني لم أستطع التأكد من الجواب من المصدر",
    "student": "بناءً على طلبك",
}


class Escalation:
    def __init__(self, store: Store):
        self.store = store

    def existing(self, user_id: int, question: str, reason: str) -> tuple[int, str] | None:
        """طلب مفتوح للطالب بنفس السؤال: (رقمه، الرسالة)، أو None."""
        mine = [r for r in self.store.student_requests(user_id) if r["status"] == "new"]
        repeated = next((r for r in mine if r["question"].strip() == question.strip()), None) or (
            None if reason == "personal" else best_match(question, mine))
        if repeated:
            return repeated["id"], (f"سؤالك هذا موجود عند رئيسة القسم من قبل، برقم {repeated['id']}. "
                                    "سيظهر ردها في صفحة طلباتي.")
        return None

    def run(self, user_id: int, question: str, reason: str) -> tuple[int, str]:
        """يرجع (رقم الطلب، الرسالة للطالب)."""
        known = self.existing(user_id, question, reason)
        if known:
            return known
        # الحالات الشخصية لا تُربط ببعضها: قرار طالب لا يخص غيره
        twin = None if reason == "personal" else best_match(
            question, [r for r in self.store.open_requests() if r["reason"] != "personal"])
        request_id = self.store.add_request(user_id, question, reason, twin["id"] if twin else None)
        return request_id, (f"حوّلت سؤالك إلى رئيسة القسم {WHY[reason]}. رقم الطلب {request_id}، "
                            "وسيظهر ردها في صفحة طلباتي.")
