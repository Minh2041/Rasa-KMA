"""Route personal questions back to the authenticated application before FAQ/RAG."""
import re
import unicodedata


def academic_query(text):
    value = unicodedata.normalize("NFD", (text or "").casefold().replace("đ", "d"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = " ".join(value.strip(" ?!.").split())
    if value in ("gpa la gi", "ke hoach gpa la gi") or re.search(r"\b(quy dinh|hoc bong|cach tinh|dieu kien|quy che)\b", value):
        return None

    if value in {"quen mon vua hoi", "xoa ngu canh", "bat dau lai gia lap"}:
        return {"topic": "forget"}
    value = re.sub(r"^(?:con |vay )(?=neu |mon |duoc |dat |[abcdf]\+?\b)", "", value)
    target = re.search(r"\bgpa\s*(?:muc tieu |la )?(\d+(?:[.,]\d+)?)", value)
    target = target[1].replace(",", ".") if target else None
    grade = r"(a\+?|[bcd]\+?|f)"
    suffix = r"(?:[, ]+(?:thi |gpa |em |minh |toi |co |con |se |bao |the |ke |sao\b).*)?"
    follow_up = re.fullmatch(
        r"(?:neu )?(?:(?:mon (?:do|nay|ay)|hoc phan do|em|minh|toi) )?"
        r"(?:chi )?(?:(?:duoc|dat|la|xuong|len) )?" + grade + suffix, value)
    if follow_up and len(value) > 2:
        return {"topic": "follow_up", "grade": follow_up[1].upper(), "target": target}
    if re.fullmatch(r"mon (?:do|nay|ay) (?:can dat|muc tieu|may tin chi|bao nhieu tin chi|co bao nhieu tin chi|co bi khoa|duoc xep).{0,80}", value):
        return {"topic": "course_info"}
    change = re.fullmatch(
        r"(?:neu )?(?:mon )?(.{1,150}?) (?:chi )?(?:duoc|dat|la|xuong|len) " + grade + suffix, value)
    if change and ("gpa" in value or value.startswith(("neu ", "mon "))):
        return {"topic": "what_if", "course": change[1], "grade": change[2].upper(), "target": target}

    personal = re.search(r"\b(em|minh|toi|cua ban than|hien tai|dang thuc hien)\b", value)
    if re.search(r"\b(the manh|diem manh|diem yeu|nang luc|ky nang)\b", value) and personal:
        return {"topic": "skills"}
    if "tu chon" in value and personal:
        return {"topic": "elective"}
    if re.search(r"\b(ganh diem|phong thu|diem can dat|ke hoach gpa|gpa muc tieu|gpa du kien)\b", value):
        return {"topic": "plan"}
    if personal and re.search(r"\b(gpa|diem trung binh tich luy)\b", value):
        if value.startswith("neu "):
            return {"topic": "clarify"}
        return {"topic": "gpa"}
    return None
