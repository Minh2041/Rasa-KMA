"""Shared lookup limits for Rasa, RAG API and command line."""
import re
import unicodedata

MISSING = "Tôi chưa tìm thấy thông tin chính xác trong tài liệu hiện có."
LIMIT = ("Mình chỉ tra cứu thông tin có sẵn của KMA. Mình có thể cung cấp "
         "quy định hoặc đơn giá, nhưng không tính toán hay xét điều kiện cá nhân.")


def normalize(text):
    text = unicodedata.normalize("NFD", str(text).casefold().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(
        c for c in text if not unicodedata.combining(c))).strip()


def restricted(text):
    q = normalize(text)
    if re.search(r"\d\s*[+*/×÷=]\s*\d", text):
        return True
    patterns = (
        r"(?:\d+ tin(?: chi)? ).*(?:\d+ tin|\d+k|\d+ dong).*(?:bao nhieu|bn|thi sao)",
        r"(?:\d{2,}|[2-9]) tin(?: chi)? (?:het )?(?:bao nhieu|bn|bao tien|may tien|thi sao)",
        r"(?:minh|em|toi) .*(?:co kha nang|co the nhan|du de|co dat|duoc hoc bong)",
        r"(?:tinh hoc phi|tinh gpa|tinh diem) (?:cho|cua|giup|ho|voi|neu|\d+)",
        r"(?:tinh|con lai|tong cong).*(?:\d+ tin|\d+ diem|bao nhieu tien)",
        r"(?:[2-9]|\d{2,}) tin(?: chi)? .*?(?:bao nhieu tien|het bao nhieu|bn tien)",
        r"(?:toi|minh|em|tui).*(?:co duoc|duoc xet|duoc thi|qua mon|dat khong|du dieu kien|do khong|du tieu chuan)",
        r"(?:du dieu kien|du tieu chuan|dat chuan|du diem).*(?:khong|chua|ko|k)(?: a)?$",
        r"(?:neu|gia su).*(?:thi|vay).*(?:bao nhieu tien|bao tien|bao nhieu dong)",
        r"(?:tinh (?:ho|giup|cho|tong|thu|ra)|quy doi giup|du doan|uoc tinh)",
        r"(?:toi|minh|em|tui|con|ban nay|truong hop nay|nhu vay|nhu the|nhu nay|vay).*(?:du dieu kien|dat chuan|du chuan|duoc (?:nhan|mien|giam|xet|hoc bong)|co the (?:do|dau|trung tuyen))",
        r"(?:du dieu kien|du chuan|dat chuan|du diem|du khong|du chua|co dat|co do|co dau|co du)\b.*(?:khong|chua|ko|k)$",
        r"(?:du khong|du chua|co duoc khong|du dieu kien khong|du dieu kien chua)",
        r"\d+.*(?:duoc khong|duoc ko|duoc k|du dieu kien|dat khong|do khong|trung tuyen|co du|hoc bong khong)",
        r"(?:[2-9]|\d{2,}|muoi|hai|ba|bon|nam|sau|bay|tam|chin) tin(?: chi)?(?: |$).*(?:bao nhieu|may tien|het|dong|hoc phi|tien|bn|thi sao)",
        r"(?:bao nhieu tien|hoc phi|tinh tien|phai dong|het bao nhieu|bn tien).*(?:[2-9]|\d{2,}) tin",
        r"(?:neu|gia su|\d+).*(?:tien|dong|vnd|nghin|trieu|\d+k|gia).*(?:bao nhieu|bn|may tien)",
        r"(?:gpa|diem trung binh).*\d+.*(?:bao nhieu|bang may)",
        r"\d+.*(?:tinh gpa|gpa bao nhieu|diem trung binh bao nhieu)",
    )
    return any(re.search(r"\b" + pattern + r"\b", q) for pattern in patterns)


def supported(answer, passages):
    """Only return a contiguous extract, allowing whitespace differences."""
    if not isinstance(answer, str):
        return False
    quote = " ".join(answer.split())
    return bool(quote and quote != MISSING and any(
        isinstance(p, str) and quote in " ".join(p.split()) for p in passages))
