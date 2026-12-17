import unittest
from academic_questions import academic_query


class Questions(unittest.TestCase):
    def test_personal(self):
        for question, topic in [
            ("GPA hiện tại của em là bao nhiêu?", "gpa"),
            ("Thế mạnh của tôi là gì vậy?", "skills"),
            ("Môn nào gánh điểm?", "plan"),
            ("Mình nên chọn môn tự chọn nào?", "elective"),
            ("Ke hoach GPA cua toi", "plan"),
        ]:
            self.assertEqual(academic_query(question)["topic"], topic)

    def test_grades(self):
        self.assertEqual(academic_query("Nếu môn Mạng máy tính chỉ được C+ thì em còn đạt GPA 3,4 không?"),
                         dict(topic="what_if", course="mang may tinh", grade="C+", target="3.4"))

    def test_general(self):
        for text in ("Xin chào", "Cách tính GPA của em?", "GPA học bổng là bao nhiêu?", "GPA là gì?"):
            self.assertIsNone(academic_query(text))

    def test_follow_up(self):
        for question in ("Còn nếu môn đó được B+ thì sao?", "Nếu được B+ thì sao?", "Còn B+ thì sao?", "mon nay dat b+"):
            self.assertEqual(academic_query(question), dict(topic="follow_up", grade="B+", target=None))
        self.assertEqual(academic_query("Nếu môn đó được C thì còn đạt GPA 3,4 không?")["target"], "3.4")
        self.assertEqual(academic_query("Môn đó cần đạt điểm gì?")["topic"], "course_info")
        self.assertEqual(academic_query("Quên môn vừa hỏi")["topic"], "forget")
        self.assertEqual(academic_query("Còn nếu môn CS101 được C thì sao?")["course"], "cs101")
        self.assertIsNone(academic_query("Còn nếu được B thì đủ điều kiện học bổng không?"))
        self.assertIsNone(academic_query("A"))
