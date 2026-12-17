"""Resolve only known short turns. Never copy raw user history into a query."""
import re

from actions.question_guard import normalize

MAJORS = {"attt": "An toàn thông tin", "cntt": "Công nghệ thông tin",
          "dtvt": "Điện tử viễn thông"}
ASPECTS = {"gioi_thieu": "học những gì", "chuyen_nganh": "có chuyên ngành nào",
           "viec_lam": "ra trường làm gì"}

# Each row defines an existing response, its search label and short follow-ups.
ROWS = {
    "tuyen_sinh": [
        ("tong_quan", "tuyển sinh", ""),
        ("phuong_thuc", "phương thức xét tuyển", "co nhung phuong thuc nao"),
        ("to_hop", "tổ hợp xét tuyển", "xet nhung khoi nao"),
        ("chi_tieu", "chỉ tiêu tuyển sinh", "chi tieu bao nhieu"),
        ("diem_chuan", "điểm chuẩn", "diem chuan thi sao"),
        ("uu_tien_ngoai_ngu", "ưu tiên ngoại ngữ", "co uu tien chung chi ngoai ngu khong"),
        ("dieu_kien_suc_khoe", "điều kiện sức khỏe", "con dieu kien suc khoe")],
    "hoc_phi": [
        ("tong_quan", "học phí", ""),
        ("tinh_so_tien", "cách tính học phí", "tinh theo tin chi a"),
        ("nop_hoc_phi", "đóng học phí", "dong bang cach nao|dong o dau"),
        ("han_nop_cham_nop", "hạn nộp học phí", "han cuoi khi nao|neu dong muon thi sao"),
        ("loi_giao_dich", "lỗi giao dịch học phí", "chuyen roi ma chua duoc cap nhat thi sao")],
    "hoc_bong": [
        ("tong_quan", "học bổng", ""),
        ("kkht_dieu_kien", "điều kiện học bổng khuyến khích học tập", "dieu kien la gi|khuyen khich hoc tap"),
        ("kkht_phan_loai", "phân loại học bổng", "co nhung muc nao"),
        ("kkht_xep_thu_tu", "thứ tự xét học bổng", "xet theo thu tu nhu the nao"),
        ("kkht_hoc_lai", "học lại khi xét học bổng", "hoc lai co anh huong khong"),
        ("kkht_hoc_song_nganh", "học bổng song ngành", "hoc song nganh thi sao")],
    "tieng_anh": [
        ("tong_quan", "tiếng Anh", ""),
        ("chuan_tot_nghiep_theo_khoa", "chuẩn đầu ra tiếng Anh", ""),
        ("chung_chi_duoc_cong_nhan", "chứng chỉ được công nhận", "chap nhan nhung chung chi nao"),
        ("bang_quy_doi", "bảng quy đổi", "co bang quy doi khong"),
        ("thu_tuc_doi_diem", "thủ tục đổi điểm", "muon doi diem thi lam the nao"),
        ("han_nop", "hạn nộp chứng chỉ", "han nop khi nao"),
        ("chung_chi_het_han", "chứng chỉ hết hạn", "neu chung chi het han thi sao"),
        ("thi_noi_bo", "thi nội bộ", "co to chuc thi noi bo khong")],
    "hoc_vu": [
        ("dang_ky_hoc_phan", "đăng ký học phần", ""),
        ("tin_chi_gioi_han", "giới hạn tín chỉ", "mot ky duoc dang ky bao nhieu tin chi"),
        ("huy_rut_hoc_phan", "hủy học phần", "dang ky roi co huy duoc khong"),
        ("hoc_lai_cai_thien", "học cải thiện", "neu muon hoc cai thien thi sao"),
        ("bao_luu_tam_nghi", "bảo lưu", "bao luu thi can lam gi"),
        ("tiep_tuc_hoc", "tiếp tục học sau bảo lưu", "sau do muon quay lai hoc thi sao|muon hoc lai thi sao")],
    "khao_thi": [
        ("dieu_kien_du_thi", "điều kiện dự thi", ""),
        ("giay_to_phong_thi", "giấy tờ phòng thi", "khi di thi can mang gi"),
        ("vang_thi_hoan_thi", "hoãn thi", "neu hom do minh bi om thi sao"),
        ("thi_lai", "thi lại", "con thi lai thi sao"),
        ("phuc_khao", "phúc khảo", "neu khong dong y voi diem thi thi sao")],
    "mien_giam": [
        ("tong_quan", "miễn giảm học phí", ""),
        ("mien_100", "miễn học phí", "nhung ai duoc mien hoan toan"),
        ("giam_70", "giảm 70%", "con giam 70|70"),
        ("giam_50", "giảm 50%", "the 50 thi sao|con 50|50"),
        ("ho_so", "hồ sơ miễn giảm", "ho so can nhung gi"),
        ("han_nop_noi_nop", "hạn nộp hồ sơ miễn giảm", "nop khi nao va o dau"),
        ("hoan_hoc_phi", "hoàn học phí", "neu da dong hoc phi roi thi sao")],
    "clb": [
        ("danh_sach", "câu lạc bộ", ""),
        ("kcsc", "KCSC", "co clb ve an ninh mang khong|clb nay hoat dong nhu the nao"),
        ("dang_ky_tham_gia", "đăng ký câu lạc bộ", "lam sao de tham gia"),
        ("van_nghe_the_thao", "văn nghệ thể thao", "con clb van nghe the thao thi sao"),
        ("xung_kich", "tình nguyện", "truong co hoat dong tinh nguyen khong")],
    "giay_to": [("phuc_khao", "phúc khảo", ""), ("hoan_thi", "hoãn thi", "")],
}

LABELS = {f"faq_{group}/{key}": label for group, rows in ROWS.items()
          for key, label, _ in rows}
FOLLOW = {(f"faq_{group}", alias): f"faq_{group}/{key}"
          for group, rows in ROWS.items() for key, _, aliases in rows
          for alias in aliases.split("|") if alias}
FOLLOW["faq_clb", "tham gia co duoc cong diem ren luyen khong"] = "faq_doan/diem_ren_luyen"
LABELS["faq_doan/diem_ren_luyen"] = "điểm rèn luyện hoạt động Đoàn"
FORMS = {"can mau don nao", "can don gi", "dung mau nao", "tai o dau",
         "nop o dau", "nop cho ai", "can don gi nua khong", "muon xin hoan thi can don gi"}
FIELDS = {"ra truong lam gi": "viec_lam", "viec lam thi sao": "viec_lam",
          "co nhung chuyen nganh nao": "chuyen_nganh", "chuyen nganh thi sao": "chuyen_nganh",
          "nganh nay co nhung chuyen nganh nao": "chuyen_nganh",
          "nganh nay hoc nhung gi": "gioi_thieu", "hoc gi": "gioi_thieu"}


FIELDS.update({
    **dict.fromkeys(("ra truong thi lam gi", "hoc xong lam gi", "co hoi viec lam",
                     "nganh nay ra truong lam gi", "sau khi tot nghiep lam gi",
                     "tot nghiep lam gi"), "viec_lam"),
    **dict.fromkeys(("co chuyen nganh nao", "gom nhung chuyen nganh nao"), "chuyen_nganh"),
    **dict.fromkeys(("hoc nhung gi", "nganh nay hoc gi", "gioi thieu nganh nay"), "gioi_thieu")
})
FORMS.update({"can giay to gi", "thu tuc nhu the nao", "han nop khi nao"})
LABELS.update({"faq_giay_to/xac_nhan_sinh_vien": "xin giấy xác nhận sinh viên",
               "faq_giay_to/vay_von": "xin giấy xác nhận vay vốn"})
MORE = {
    "tuyen_sinh": {"co uu tien ngoai ngu khong": "uu_tien_ngoai_ngu",
                   "dieu kien suc khoe": "dieu_kien_suc_khoe"},
    "hoc_phi": {"dong nhu the nao": "nop_hoc_phi", "dong muon thi sao": "han_nop_cham_nop",
                "chuyen roi ma chua cap nhat": "loi_giao_dich"},
    "hoc_bong": {"hoc lai thi sao": "kkht_hoc_lai", "xet theo thu tu nao": "kkht_xep_thu_tu",
                 "hoc bong khuyen khich hoc tap thi sao": "kkht_dieu_kien"},
    "tieng_anh": {"het han thi sao": "chung_chi_het_han", "co thi noi bo khong": "thi_noi_bo",
                  "doi diem nhu the nao": "thu_tuc_doi_diem",
                  "chap nhan chung chi nao": "chung_chi_duoc_cong_nhan"},
    "hoc_vu": {"muon huy thi sao": "huy_rut_hoc_phan", "hoc cai thien thi sao": "hoc_lai_cai_thien",
               "bao luu thi sao": "bao_luu_tam_nghi", "het bao luu thi sao": "tiep_tuc_hoc",
               "quay lai hoc the nao": "tiep_tuc_hoc"},
    "khao_thi": {"vang thi thi sao": "vang_thi_hoan_thi", "thi lai thi sao": "thi_lai",
                 "khong dong y voi diem thi thi sao": "phuc_khao"},
    "mien_giam": {"con 70": "giam_70", "da dong roi thi sao": "hoan_hoc_phi"},
    "clb": {"dang ky nhu the nao": "dang_ky_tham_gia", "con van nghe the thao thi sao": "van_nghe_the_thao"}
}
for group, aliases in MORE.items():
    for alias, suffix in aliases.items():
        FOLLOW["faq_" + group, alias] = f"faq_{group}/{suffix}"
FOLLOW["faq_clb", "co duoc cong diem ren luyen khong"] = "faq_doan/diem_ren_luyen"


def resolve(text, last):
    """Return lookup query, expected FAQ key, optional clarification."""
    q = normalize(text)
    group, _, item = (last or "").partition("/")
    old, _, aspect = item.partition("_")
    major = next((code for code, label in MAJORS.items()
                  if re.search(r"\b(?:" + code + "|" + normalize(label) + r")\b", q)), None)
    if q in FIELDS or (major and re.fullmatch(
            r"(?:(?:(?:the|vay) )?con )?(?:nganh )?(?:%s|%s)(?: thi sao)?" %
            (major, normalize(MAJORS[major])), q)):
        if group != "faq_dao_tao" or old not in MAJORS:
            old, aspect = None, None
        code = major or old
        if not code:
            return text, None, "Bạn muốn hỏi về ngành nào tại KMA?"
        field = FIELDS.get(q, aspect if aspect in ASPECTS else "gioi_thieu")
        return f"Ngành {MAJORS[code]} {ASPECTS[field]}?", f"faq_dao_tao/{code}_{field}", None

    target = FOLLOW.get((group, q))
    if item == "kcsc" and q in {"clb nay lam gi", "hoat dong nhu the nao"}:
        target = last
    if group == "faq_mien_giam" and q in {"nop o dau", "han nop khi nao"}:
        target = "faq_mien_giam/han_nop_noi_nop"
    if group == "faq_hoc_phi" and q in {"nop o dau", "han nop khi nao"}:
        target = "faq_hoc_phi/" + ("nop_hoc_phi" if q == "nop o dau" else "han_nop_cham_nop")
    if not target and q in FORMS and last in LABELS and item in {
        "phuc_khao", "vang_thi_hoan_thi", "hoan_thi", "bao_luu_tam_nghi",
        "tiep_tuc_hoc", "huy_rut_hoc_phan", "xac_nhan_sinh_vien", "vay_von", "ho_so", "thu_tuc_doi_diem"
    }:
        target = {"phuc_khao": "faq_giay_to/phuc_khao",
                  "vang_thi_hoan_thi": "faq_giay_to/hoan_thi"}.get(item, last)
        return f"{LABELS[last]} tại KMA. {text}", target, None
    if target:
        topic = LABELS.get(group + "/tong_quan", "")
        return f"{topic} tại KMA. {LABELS[target]}. {text}", target, None
    if q in FORMS or q in {"han cuoi khi nao", "dieu kien la gi", "han nop khi nao"}:
        return text, None, "Bạn đang hỏi về thủ tục hoặc chủ đề nào tại KMA?"
    # Anchor explicit topics even if the initial answer comes from RAG.
    if major and re.fullmatch(r"(?:cho (?:minh|em|toi) tim hieu )?(?:nganh )?(?:%s|%s)(?: hoc gi| hoc nhung gi| ra truong lam gi| co nhung chuyen nganh nao)?" % (major, normalize(MAJORS[major])), q):
        field = ("viec_lam" if "ra truong lam gi" in q else
                 "chuyen_nganh" if "chuyen nganh" in q else "gioi_thieu")
        return text, f"faq_dao_tao/{major}_{field}", None
    return text, None, None


def anchor(text):
    q = normalize(text)
    candidates = [(len(label), key) for key, label in LABELS.items()
                  if re.search(r"\b" + normalize(label) + r"\b", q)]
    return max(candidates, default=(0, None))[1]
