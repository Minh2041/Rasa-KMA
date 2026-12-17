# Rasa-KMA

Chatbot tiếng Việt hỗ trợ tra cứu thông tin của Học viện Kỹ thuật mật mã (KMA). Rasa nhận diện ý định và chọn câu trả lời FAQ. Khi cần tra cứu tài liệu, máy chủ action gọi RAG để tìm nội dung liên quan và tạo câu trả lời qua Ollama.

## Cấu trúc dự án

| Thư mục | Nội dung |
| --- | --- |
| `data/` | Các tệp `faq_*.yml` chứa câu hỏi theo chủ đề, `nlu_giao_tiep.yml` chứa câu giao tiếp, `rules.yml` quy định action cần chạy và `stories.yml` dành cho kịch bản hội thoại. |
| `actions/` | Mã kiểm tra câu trả lời FAQ, gọi Ollama và chuyển câu hỏi sang RAG khi cần. |
| `knowledge/` | Tài liệu nguồn. Các thư mục `Lãnh đạo/`, `Môn học/` và `Quy định/` là các nhóm tra cứu. Tệp nằm trực tiếp trong `knowledge/` thuộc nhóm chung. |
| `tests/` | Story test mẫu đi kèm Rasa. |
| `.venv/`, `.venv-rag/` | Hai môi trường Python được tạo khi cài Rasa và RAG. |
| `models/`, `rag_db/` | Nơi lưu model sau khi huấn luyện Rasa và chỉ mục Qdrant sau khi xử lý tài liệu. |

Ở thư mục gốc, `config.yml` cấu hình pipeline huấn luyện, `domain.yml` khai báo intent, action và câu trả lời, còn `endpoints.yml` trỏ đến máy chủ action. `rag_kma.py` lập chỉ mục và truy xuất tài liệu, `rag_api.py` cung cấp API, và `start_kma.py` khởi động chatbot cùng các dịch vụ cần thiết.

## 1. Cài môi trường Rasa và RAG

Dùng **PowerShell trên Windows 10 hoặc 11 x64**. Nếu máy chưa có Git, uv hoặc thư viện Visual C++ dùng cho TensorFlow, cài chúng bằng các lệnh sau.

```powershell
winget install --id Git.Git --exact
winget install --id astral-sh.uv --exact
winget install --id Microsoft.VCRedist.2015+.x64 --exact
```

Nếu thiếu `winget`, cài hoặc cập nhật **App Installer** từ Microsoft Store. Mở lại PowerShell sau khi cài rồi tải dự án và tạo hai môi trường.

```powershell
git clone https://github.com/Minh2041/Rasa-KMA.git
cd Rasa-KMA

uv python install 3.10 3.12

uv venv --python 3.10 .venv
uv pip install --python .\.venv\Scripts\python.exe "rasa==3.6.21" "websockets==10.4" "huggingface-hub<1"

uv venv --python 3.12 .venv-rag
uv pip install --python .\.venv-rag\Scripts\python.exe "raglight[ollama,qdrant,documents] @ git+https://github.com/Bessouat40/RAGLight.git@ca4be6090295147c76778c5219e2815debb6207e" "fastapi==0.128.0" "uvicorn==0.35.0"
```

Rasa dùng Python 3.10, còn RAG dùng Python 3.12. Các lệnh bên dưới gọi Python trực tiếp từ từng môi trường. Qdrant chạy nhúng trong ứng dụng.

## 2. Cài Ollama nếu chưa có

```powershell
winget install --id Ollama.Ollama --exact
```

Mở **Ollama** từ menu Start và để ứng dụng chạy. Mở lại PowerShell nếu lệnh `ollama` chưa được nhận diện. Tải hai model và kiểm tra danh sách.

```powershell
ollama pull bge-m3
ollama pull qwen2.5:3b
ollama list
```

`bge-m3` tạo vector cho câu hỏi và đoạn tài liệu. `qwen2.5:3b` kiểm tra câu trả lời FAQ và sinh câu trả lời từ các đoạn RAG tìm được.

## 3. Huấn luyện Rasa

Chạy trong thư mục `Rasa-KMA`.

```powershell
.\.venv\Scripts\python.exe -m rasa data validate
.\.venv\Scripts\python.exe -m rasa train --fixed-model-name kma
```

Khi hoàn tất, model nằm ở `models/kma.tar.gz`. Huấn luyện có thể mất hơn một giờ trên CPU. Chạy lại sau khi thay đổi dữ liệu FAQ, luật hội thoại hoặc cấu hình Rasa.

**Rasa học từ dữ liệu thế nào?**

- Dữ liệu hiện tại có **5.000 dòng câu mẫu gắn với 161 nhãn**, gồm cả nhãn FAQ dạng `nhóm/chủ_đề`. Ví dụ, các cách nói «Xin chào» được gắn với chủ đề chào hỏi.
- `WhitespaceTokenizer` tách từ. Hai `CountVectorsFeaturizer` đếm cụm **1–2 từ** và cụm **2–5 ký tự trong từ**. Mỗi mục trong từ vựng học được tương ứng với một chiều. Log lần huấn luyện hiện tại ghi nhận **9.556 chiều theo từ** và **11.174 chiều theo ký tự** cho câu nhập, tổng cộng **20.730 chiều đặc trưng đếm**. Số chiều này thay đổi theo dữ liệu.
- `DIETClassifier` học dự đoán nhóm ý định. Các `ResponseSelector` học xếp hạng câu trả lời FAQ trong nhóm tương ứng. Cả hai được cấu hình **100 epoch** và dùng embedding nội bộ **20 chiều** theo mặc định của Rasa 3.6.21.
- Luật trong `data/rules.yml` quyết định action sau khi nhận diện ý định. Máy chủ action kiểm tra câu trả lời FAQ và gọi RAG nếu cần tra cứu thêm.

## 4. Chạy riêng RAG

Giữ Ollama chạy. Trong thư mục `Rasa-KMA`, lập chỉ mục lần đầu.

```powershell
.\.venv-rag\Scripts\python.exe rag_kma.py index
```

Khi đã có chỉ mục, chạy lệnh sau để chat trực tiếp với RAG trong PowerShell.

```powershell
.\.venv-rag\Scripts\python.exe rag_kma.py chat
```

Gõ câu hỏi, chẳng hạn `Quy định học bổng của Học viện như thế nào?`, rồi nhấn Enter. RAG hiển thị câu trả lời và nguồn tra cứu. Gõ `exit` để thoát.

**RAG đọc và tìm tài liệu thế nào?**

- **Khi lập chỉ mục**, RAG xử lý **từng tệp một** theo thư mục. Kho hiện có **14 PDF và 2 TXT** thuộc các định dạng được xử lý. Tài liệu Word cần chuyển sang PDF hoặc TXT. Nội dung được chia theo cấu hình **1.500 ký tự mỗi đoạn**, với **200 ký tự chồng lấn**. Mỗi đoạn được chuyển thành vector **1.024 chiều** bằng `bge-m3` và lưu trong Qdrant. [Thông số BGE-M3](https://github.com/FlagOpen/FlagEmbedding/tree/master/research/BGE_M3)
- **Khi trả lời**, RAG chuyển câu hỏi thành vector cùng số chiều và tìm theo độ tương đồng cosine. Lượt truy xuất để trả lời lấy tối đa **6 đoạn** trong nhóm nếu có kết quả, hoặc tìm trong toàn bộ kho nếu chưa xác định được nhóm hay nhóm đó không có kết quả. Nhiều đoạn có thể đến từ cùng một tệp. Ollama chọn một trích đoạn. API và action chỉ chấp nhận nội dung xuất hiện liên tục trong một nguồn, có chuẩn hóa khoảng trắng.

Thoát phiên chat RAG hoặc dừng chatbot Rasa trước khi lập lại chỉ mục để giải phóng `rag_db/`.

## 5. Chạy Rasa

Sau khi đã huấn luyện Rasa và lập chỉ mục RAG, giữ Ollama chạy. Nếu đang chat riêng với RAG ở bước 4, gõ `exit` để giải phóng `rag_db/`. Chạy lệnh sau trong thư mục dự án.

```powershell
.\.venv\Scripts\python.exe start_kma.py
```

Script mở API RAG ở cổng `8001`, máy chủ action ở cổng `5055` và Rasa Shell để chat. Thử gõ `Xin chào` hoặc `Học viện có những ngành đào tạo nào?`. Gõ `/stop` để thoát. Lần sau chỉ cần mở Ollama rồi chạy lại lệnh này.

Nếu khởi động lỗi, kiểm tra `ollama list`, `rag_api.log` và `rasa_actions.log`.

## Hội thoại tra cứu nhiều lượt

Sau khi cập nhật, chạy lại bước kiểm tra dữ liệu và huấn luyện Rasa, rồi khởi động lại cả ba dịch vụ. Không cần lập lại chỉ mục nếu kho tài liệu và mô hình embedding giữ nguyên. Khi gọi REST, dùng cùng một sender cho các lượt của một người và tách sender giữa các người dùng.

- data/stories.yml mô tả 10 luồng cấp intent, cùng action với rules. actions/context_manager.py xử lý câu rút gọn theo khóa FAQ gần nhất. Các slot current_topic, current_subject, last_faq_key, last_question_type và pending_question hết hiệu lực khi sang phiên mới.
- Thử hỏi “Ngành ATTT học gì?” → “Ra trường làm gì?” → “Thế còn CNTT?”. Khi chưa có ngành, “Ra trường làm gì?” sẽ yêu cầu bổ sung ngành.
- Rasa chấm câu gốc. Với câu nối tiếp, action gọi lại POST /model/parse trên cổng 5005 để chấm câu đầy đủ kể cả sau nlu_fallback. Nếu API này lỗi, câu đầy đủ chuyển sang RAG. FAQ cần intent ≥ 0,82, selector ≥ 0,65, chênh lệch ≥ 0,08, đúng khóa theo ngữ cảnh và qua kiểm tra khớp nội dung. Nếu thiếu điều kiện, RAG nhận câu hỏi đã bổ sung ngữ cảnh. Không tăng điểm tin cậy cho câu ngắn.
- actions/question_guard.py chặn các mẫu tính toán và xét cá nhân trước tra cứu. Các mẫu này và câu nối tiếp có phạm vi hữu hạn. Thêm cách diễn đạt mới cùng ca kiểm thử khi cần.
- Ollama chỉ chọn chỉ số trong tối đa 12 trích đoạn. Chỉ số sai hoặc -1 sẽ dẫn đến thông báo thiếu thông tin. Đối chiếu chuỗi không xác nhận tài liệu còn hiệu lực hoặc phù hợp hoàn toàn với câu hỏi.

Chạy kiểm thử ngoại tuyến từ thư mục gốc với Python có PyYAML.

```sh
python -m unittest discover -s tests -p "test_kma_lookup.py" -v
```

### Chạy v2 trên Windows

Giữ Ollama hoạt động. Dùng cùng sender khi kiểm tra nhiều lượt trên REST. API Rasa chỉ lắng nghe trên máy cục bộ. Nếu đổi cổng, cập nhật KMA_RASA_PARSE_URL cho action server.

```powershell
.\.venv\Scripts\python.exe -m rasa data validate
.\.venv\Scripts\python.exe -m rasa train --fixed-model-name kma
.\.venv\Scripts\python.exe start_kma.py --web
```
