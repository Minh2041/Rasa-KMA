import re
import unicodedata


def quick_reply(text):
    value = unicodedata.normalize(
        "NFD",
        str(text or "").casefold().replace("đ", "d")
    )

    value = "".join(
        c for c in value
        if not unicodedata.combining(c)
    )

    value = re.sub(r"[^a-z0-9]+", " ", value).strip()

    if value in {
        "chao",
        "xin chao",
        "chao ban",
        "xin chao ban",
        "hello",
        "hi",
        "hey"
    }:
        return (
            "Xin chào! Mình là Ruby-bot, trợ lý sinh viên KMA. "
            "Bạn muốn hỏi về học tập, học bổng hay quy định "
            "của Học viện?"
        )

    if value in {
        "cam on",
        "cam on ban",
        "thanks",
        "thank you"
    }:
        return (
            "Rất vui được hỗ trợ bạn! "
            "Bạn còn muốn tìm hiểu điều gì không?"
        )

    if value in {
        "tam biet",
        "bye",
        "goodbye",
        "hen gap lai"
    }:
        return (
            "Tạm biệt bạn! Khi cần hỗ trợ, "
            "bạn cứ nhắn Ruby-bot nhé."
        )

    if value in {
        "ban la ai",
        "ruby bot la ai",
        "chatbot la ai"
    }:
        return (
            "Mình là Ruby-bot, chatbot hỗ trợ tra cứu "
            "thông tin học tập và quy định của "
            "Học viện Kỹ thuật mật mã."
        )

    return None