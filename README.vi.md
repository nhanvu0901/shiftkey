# ShiftCheck

FastAPI trong `be/` xử lý thông báo và lịch. Streamlit trong `fe/` gọi backend để hiển thị kết quả. Dữ liệu mẫu và cấu hình môi trường dùng chung nằm ở gốc dự án.

## Chạy bằng Docker Compose

Yêu cầu Docker Desktop hoặc Docker Engine có Compose. Nếu chưa có `.env`, sao chép file mẫu:

```bash
cp .env.example .env
```

Điền `OPENROUTER_API_KEY` khi muốn gọi AI mới, rồi chạy từ thư mục gốc:

```bash
docker compose up --build
```

- Streamlit: **http://localhost:8501**
- FastAPI và Swagger: **http://localhost:8000/docs**
- Healthcheck backend: **http://localhost:8000/health**

Dừng bằng Ctrl+C, rồi dùng `docker compose down` để xóa các container. Docker volume `ai_cache` được giữ lại để dùng cache lần sau. Cache Docker độc lập với thư mục `var/cache/` khi chạy Python trực tiếp.

Compose build từng image từ thư mục riêng: `be/Dockerfile` và `fe/Dockerfile`. Cả hai đọc `data/` qua mount chỉ đọc. Chỉ backend nhận `.env`; frontend dùng `SHIFTCHECK_API_URL=http://be:8000` trong mạng Docker. Frontend đợi backend vượt healthcheck trước khi khởi động.

Có thể đổi cổng host bằng `BE_PORT` và `FE_PORT` trong `.env`; cổng nội bộ giữa hai service vẫn là 8000 và 8501.

## Cấu trúc

```text
be/
├── app/
│   ├── main.py
│   ├── dependencies.py
│   ├── controllers/
│   ├── models/
│   ├── services/
│   ├── clients/
│   ├── core/
│   └── prompts/
├── tests/
├── requirements.txt
├── requirements-dev.txt
├── .dockerignore
└── Dockerfile
fe/
├── streamlit_app.py
├── ui/
│   ├── analysis.py
│   ├── api.py
│   ├── formatting.py
│   └── styles.css
├── .streamlit/config.toml
├── tests/
├── requirements.txt
├── requirements-dev.txt
├── .dockerignore
└── Dockerfile
data/
├── notifications.json
└── calendar.ics
docs/
.env.example
docker-compose.yml
pytest.ini
requirements-dev.txt
```

## Chạy Python trực tiếp

Yêu cầu Python 3.11+. Cài môi trường phát triển chung từ thư mục gốc:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

File `requirements-dev.txt` ở gốc cài dependencies phát triển của cả `be` và `fe`. Mỗi phần cũng có requirements riêng để cài độc lập.

Backend, ở terminal thứ nhất từ thư mục gốc:

```bash
source .venv/bin/activate
cd be
python -m uvicorn app.main:app --reload
```

Frontend, ở terminal thứ hai từ thư mục gốc:

```bash
source .venv/bin/activate
cd fe
python -m streamlit run streamlit_app.py
```

Backend đọc `.env`, `data/` và `var/cache/` tại gốc dự án, không phụ thuộc thư mục chạy. Frontend đọc mẫu `data/notifications.json` tại gốc; mặc định gọi API ở `http://127.0.0.1:8000`. Có thể đổi Backend URL trong sidebar hoặc dùng biến môi trường `SHIFTCHECK_API_URL`.

Hai cấu hình PyCharm đã được cập nhật working directory: **ShiftCheck Debug** dùng `be/`, **ShiftCheck UI** dùng `fe/`. Cả hai sử dụng interpreter .venv của dự án.

## Giao diện Streamlit

Giao diện dùng dark theme với nút chính màu teal.

Prompt ghép lịch dùng mốc demo cố định **23/10/2026 lúc 09:00, America/Halifax**, khai báo bằng `DEMO_NOW` trong `be/app/core/config.py`. Mốc này nằm sau cả 12 thông báo mẫu và trước chuyến xe, ca làm chiều 23/10. Model dùng mốc demo để nói về quá khứ hoặc sắp tới; các từ như “tomorrow” vẫn được hiểu theo `received_at` của từng thông báo. Đây là ngữ cảnh thời gian cho model, không phải bộ lọc loại sự kiện cũ.

- **Notifications:** xem trực tiếp thông báo mẫu hoặc file đã tải lên dưới dạng từng thẻ, gồm nguồn, người gửi, thời gian và nội dung. Không cần chạy AI.
- **Calendar:** xem sự kiện theo nhóm Work, Swimming hoặc School. Trước Analyze là lịch mẫu; sau Analyze là lịch trong bộ nhớ của lần phân tích mới nhất. File tải lên chỉ chứa thông báo.

Sidebar giữ **Your data** để chọn dữ liệu mẫu hoặc tải file thông báo JSON lên. Trên trang chính, thanh chuyển **Notifications / Calendar / Results** đổi giữa các màn hình, còn nút **Analyze notifications** nằm cạnh tiêu đề. Nút này mở màn hình **Results** và gọi `POST /api/review?cache_mode=off`. Khi đã có kết quả, app hỏi xác nhận trước khi chạy lại vì kết quả và bản nháp đã sửa sẽ bị thay thế. Mỗi lần chạy đọc lại thông báo hiện tại; backend đọc lịch hiện tại và gọi AI mới, không đọc hoặc ghi cache AI. Mọi ngày giờ hiển thị cùng một kiểu, theo giờ America/Halifax, ví dụ `Fri 23 Oct · 4:00–10:00 PM` (định dạng nằm trong `ui/formatting.py`).

Màn hình **Results** mở đầu bằng ba số liệu: số ca cần điều chỉnh, số cập nhật đã áp dụng và trạng thái tin nhắn (**Ready**, **Check needed**, **Not needed** hoặc **Unavailable**), kèm giờ phân tích và mốc demo. Tiếp theo là **Shifts to adjust** (các ca trùng lịch sau khi cập nhật, mỗi dòng có nhãn **Overlaps** hoặc **Not enough travel time**), **Message to Dana**, **Updates from notifications** (ca đã cập nhật với giờ cũ gạch ngang và giờ mới, cùng thông báo nguồn) và **Notification details** (kết quả xử lý của từng thông báo). **Message to Dana** có bản nháp tự động ở dạng văn bản thuần (backend bỏ ký hiệu Markdown), nút **Copy message** để chép vào clipboard và nút **Check edited message** để kiểm tra bản sửa; nút này tắt khi bản hiện tại đã được kiểm tra và đạt.

Chọn **Sample data** để xem cùng một file `data/notifications.json` gồm 12 tin, có cả yêu cầu bị từ chối, đổi ca đã xác nhận và ca mới: Morgan nhận thay ca 24/10; ca 14/11 đổi từ 10:00–16:00 sang 18:00–22:00; n12 xác nhận ca mới ngày 25/10, 10:00–16:00 chưa có trong calendar. Sau Analyze, Calendar hiển thị lịch tạm đã đối chiếu thông báo và thêm ca mới. Ba ca high còn cần nhắn Dana là 23/10, 25/10 và 28/11.

Mỗi lần chạy **Analyze notifications** đọc lại dữ liệu mẫu gốc rồi tạo lịch phân tích mới trong bộ nhớ; khi chạy xong, kết quả và bản nháp mới thay cho bản cũ, còn nếu lần chạy lỗi thì kết quả trước đó được giữ nguyên. Trong lúc chạy, các nút điều khiển bị khóa và màn hình chỉ hiện tiến trình. Không cộng dồn thay đổi từ lần trước và không sửa file mẫu. Calendar hiển thị `effective_calendar` của lần vừa chạy, kể cả khi danh sách rỗng, và đổi bộ lọc không tải lại lịch gốc đè lên nó. Màn hình kết quả giữ kết quả của lần vừa chạy khi Streamlit render lại hoặc khi chuyển qua lại giữa các màn hình; **Check edited message** chỉ kiểm tra bản sửa. Đổi dữ liệu hoặc Backend URL không xóa kết quả cũ mà hiện cảnh báo rằng kết quả đến từ dữ liệu hoặc cài đặt khác; chạy lại để cập nhật.

Controller nhận request và trả response; service xử lý nghiệp vụ; client gọi nhà cung cấp AI. Thông báo được nhận từ JSON của người gọi; lịch đọc từ `data/calendar.ics`. Backend không tự đọc thông báo mẫu hay đáp án đánh giá.

## API

`POST /api/review` nhận JSON `{"notifications": [...]}`. Model chat đọc từng thông báo theo thứ tự nhận, trả `confirmed_change` và `change_type` cùng ngày giờ được ghi trong tin. Khi cờ là false, các trường thời gian là null. Python dùng ngày và giờ cũ để tìm đúng một ca WORK cho `reschedule` (đổi giờ hoặc ngày) và `covered` (đã có người nhận thay toàn bộ ca). Với `add` (ca mới được phân công), Python cần đủ giờ bắt đầu và kết thúc và kiểm tra ca trùng trước khi thêm. Xung đột và bản nháp được tính sau khi áp dụng các thay đổi vào lịch trong bộ nhớ.

Kết quả gồm `matches`, `demo_now`, `buffer_minutes`, `conflicts`, `shift_contexts`, `effective_calendar`, `draft` và `draft_error`. Mỗi context có thông báo nguồn, JSON `extraction`, ca gốc hoặc ca cập nhật khi có, cùng `applied` và `needs_review`. Sau khi áp dụng ba thay đổi trong dữ liệu mẫu, lịch còn 3 ca xung đột high (23/10, 25/10, 28/11) và 1 ca low (10/11). Bản nháp xin xử lý ba ca high.

Nemotron nhận các xung đột còn lại cùng shift context và thông báo nguồn để tạo nháp. Python kiểm tra đủ ngày/giờ hiện tại và bắt các dòng xin đổi ca không còn cần xử lý. Ngày của thay đổi đã xác nhận chỉ được nhắc để ghi nhận thay đổi. Decision model kiểm tra nội dung, tính lịch sự và việc không xin đổi lại ca đã xử lý, với ngưỡng 0.8. Nếu kiểm tra trượt, tạo lại tối đa một lần rồi trả bản nháp cùng các vấn đề để sửa tay. Lỗi tạo nháp không làm mất kết quả đã có. Không còn ca high thì không gọi AI tạo nháp.

`POST /api/review/draft/check?cache_mode=off` nhận `{"text": "...", "notifications": [...]}` để kiểm tra bản sửa. Gửi cùng các thông báo gốc đã dùng khi Analyze. Server đọc lại calendar, đối chiếu ngữ cảnh thông báo và tính lại các xung đột còn lại trước khi kiểm tra bản sửa. Không phân loại hay ghép lại từng thông báo và không tạo lại bản nháp. Nếu bỏ notifications thì chỉ dùng lịch gốc. Kết quả gồm `facts_ok`, `ai_ok`, `ai_probability`, `issues` và `passed`. Giữ các dòng ca làm ở định dạng `YYYY-MM-DD HH:MM-HH:MM` để Python kiểm tra chính xác.

`POST /api/review/matches` nhận `{"notifications": [...]}` với các `NotificationAnalysis` đã phân loại (cùng cấu trúc kết quả của `/api/notifications/analyze`). Endpoint đọc lịch và gọi model chat cho từng thông báo đã phân loại có category khác not_related; không phân loại lại. Không có danh sách nguồn được phép. Kết quả có sẵn trong cache thì không gọi mạng.

`POST /api/calendar/load_event` trả danh sách sự kiện lịch.

`GET /api/calendar/conflicts?buffer_minutes=30` kiểm tra ca WORK với lịch SWIM/SCHOOL độc lập với thông báo. Kết quả gồm buffer_minutes và conflicts; mỗi ca có work_shift, commitments và priority. Mỗi commitment chỉ rõ `overlap` hoặc `travel_buffer`. Chỉ trùng lịch tùy chọn thì priority là low, còn lại là high. Đây là quy tắc cố định, không phải đánh giá AI.

```bash
curl -X POST http://127.0.0.1:8000/api/review -H 'Content-Type: application/json' --data-binary @data/notifications.json
curl 'http://127.0.0.1:8000/api/calendar/conflicts?buffer_minutes=30'
```

Mỗi kết quả ghép có matched_events (sự kiện model đề xuất ghép), candidate_events (ứng viên cần xác nhận), match_status, reason và needs_review. Trạng thái là matched, partial, ambiguous hoặc not_found. Cờ needs_review cũng giữ lại sự không chắc chắn từ bước phân loại.

Endpoint `/api/review/matches` chạy vòng lặp riêng trong ReviewService. Mỗi lượt gửi một thông báo kèm received_at và danh sách sự kiện lịch. Model xử lý ngày tương đối theo received_at ở America/Halifax rồi trả ID sự kiện. Python kiểm tra JSON, ID và trạng thái trước khi lấy sự kiện tương ứng. Cờ needs_review và lý do giúp người dùng kiểm tra kết quả chưa rõ.

Kết quả mong đợi để đối chiếu dữ liệu mẫu: n1/n2/n6/n10/n11 ghép được ca làm gốc; n3 chỉ ghép được xe ngày 23/10 (thiếu warm-up); n7 ghép được giải 28-29/11 (thiếu xe ngày 27/11); n4/n5 không có sự kiện tương ứng. n12 chưa ghép được vào calendar gốc nhưng bước đối chiếu ngữ cảnh tạo ca mới trong lịch phân tích. Đây là dữ liệu đối chiếu, không phải quy tắc được hard-code trong service. n8/n9 được kỳ vọng có category not_related. Cả hai vẫn được gửi tới model phân loại và giữ trong kết quả; thông báo có category not_related không gọi model ghép và không bị đánh dấu cần xem lại nếu phân loại có đủ confidence. Endpoint chỉ ghép `/api/review/matches` không thêm, xóa hay đổi giờ sự kiện; `/api/review` mới tạo lịch phân tích tạm.

Khoảng đệm xung đột nhận 0–180 phút. Khoảng cách đúng bằng đệm không bị báo; hai sự kiện chỉ chạm nhau không trùng nếu đệm bằng 0. So sánh dùng UTC, trả thời gian gốc để hiển thị.

`GET /health` trả `{"status":"ok"}`.

`POST /api/notifications/analyze` nhận JSON:

```json
{
  "notifications": [
    {
      "id": "shift-101",
      "source": "ShiftPal",
      "sender": "ShiftPal",
      "received_at": "2026-11-23T10:00:00-04:00",
      "text": "New shift: Wed Nov 25, 4:00 PM to 10:00 PM."
    }
  ]
}
```

`received_at` bắt buộc có múi giờ và là mốc tham chiếu để hiểu ngày tương đối như tomorrow khi ghép sự kiện. Dữ liệu thiếu hoặc sai kiểu trả HTTP 422. Kết quả gồm:

- `notifications`: thông báo được phép đọc, kèm category, confidence và needs_review. Nội dung gốc được giữ lại trong text.

Thử với request mẫu:

```bash
curl -X POST http://127.0.0.1:8000/api/notifications/analyze -H 'Content-Type: application/json' --data-binary @data/notifications.json
```

Mọi nguồn đều được chấp nhận. Mỗi thông báo hợp lệ được gửi riêng tới Decisions API với một câu hỏi category. Model phân loại theo nội dung, không dựa riêng vào app hoặc người gửi. Các category gồm new_shift, swap_result, team_schedule, deadline, info_only và not_related. info_only là thông tin liên quan đến công việc/bơi/học nhưng không yêu cầu hành động; not_related là nội dung không hữu ích cho các lĩnh vực này, như lượt thích mạng xã hội hoặc lời chào cá nhân. Model từ chối, thiếu dữ liệu hoặc confidence dưới 0.60 sẽ được đánh dấu cần xem lại.

## Cấu hình

| Biến | Ý nghĩa |
|---|---|
| `OPENROUTER_API_KEY` | Key OpenRouter; bắt buộc khi cần gọi AI mới |
| `CACHE_MODE` | `readwrite` mặc định; `readonly` chỉ đọc cache; `off` gọi AI mới, không đọc hoặc ghi cache |
| `CACHE_DIR` | Thư mục cache; mặc định `var/cache`, đường dẫn tương đối tính từ gốc dự án |
| `JEV_MODEL` | Model Decisions API; mặc định `perplexity/pplx-decider-flash-v1.3:free` |
| `CHAT_MODEL` | Model chat dành riêng cho ReviewService; mặc định `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `BE_PORT` / `FE_PORT` | Cổng host của Compose; mặc định 8000 và 8501 |

Dependency truyền `decision_model` vào NotificationService và `chat_model` vào ReviewService. NotificationService chỉ dùng Decisions API; ReviewService dùng Chat API để ghép sự kiện. Việc tạo OpenRouterClient chưa phát sinh request AI.

Có thể ghi đè chế độ cache cho một request bằng `?cache_mode=readonly`, `?cache_mode=readwrite` hoặc `?cache_mode=off`. UI dùng `off` để mỗi lần bấm Analyze notifications luôn phân tích mới và cần API key. `readonly` cần cache tương ứng đã được tạo trước; đổi model hoặc prompt sẽ tạo khóa cache khác. Cache và `.env` không được commit.

Client retry tối đa 3 lần sau request đầu với HTTP 429/500/502/503/524/529, chờ 2/4/8 giây. Thiếu key/cache hoặc lỗi dịch vụ trả HTTP 503 kèm `detail`; không trả credentials hay phản hồi lỗi thô của nhà cung cấp.

## Phát triển và kiểm tra

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Tests kiểm tra phân loại mọi nguồn, nhãn not_related, dữ liệu đầu vào, kết quả AI lỗi, retry/cache, ghép sự kiện, xung đột lịch và giao diện bằng Streamlit AppTest. Lời gọi HTTP/AI trong tests giao diện được giả lập; tests không đo độ chính xác của model AI thật.

Tests đã được chia vào `be/tests/` và `fe/tests/`; `pytest.ini` ở gốc thiết lập đường dẫn import cho cả hai. Có thể chạy riêng bằng `python -m pytest be/tests -q` hoặc `python -m pytest fe/tests -q`.

Khi chạy backend trực tiếp ngoài môi trường phát triển, từ thư mục `be/` và bỏ `--reload`:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Backend cung cấp phân loại nội dung, ghép thông báo với lịch, kiểm tra xung đột và tạo/kiểm tra bản nháp cho Dana. Streamlit hiển thị dữ liệu gốc cùng luồng phân tích, sửa và copy bản nháp. App không gửi tin nhắn hoặc sửa calendar.

## Dữ liệu lịch mẫu

Lịch nằm ở `be/app/models/calendar.py`, `be/app/services/calendar_service.py` và `be/app/controllers/calendar.py`. Dependency trỏ đến `data/calendar.ics`; các sự kiện mẫu là VEVENT riêng lẻ với giờ và múi giờ. Bộ dữ liệu hiện là snapshot demo, không phải cặp dữ liệu trước/sau cập nhật đồng nhất. Các endpoint chỉ đọc, không sửa tệp.

`data/calendar.ics` chứa 101 sự kiện giả lập từ 17/10 đến 29/11/2026, múi giờ America/Halifax, gồm đủ ba nhóm WORK (ca làm), SWIM (bơi) và SCHOOL (học). Mỗi sự kiện có UID, SUMMARY, DTSTART, DTEND và CATEGORIES. Nhóm học tùy chọn được đánh dấu `X-SHIFTCHECK-OPTIONAL:TRUE`. Các buổi lặp được ghi thành từng VEVENT riêng. Với đệm 30 phút, kết quả là 5 ca ưu tiên cao (17/10, 23/10, 24/10, 14/11, 28/11) và 1 ca ưu tiên thấp (10/11).
