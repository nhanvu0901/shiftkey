> Tài liệu thiết kế gốc, lưu để tham khảo. Cấu trúc mã và hướng dẫn chạy hiện tại nằm trong README.md ở gốc dự án.

# ShiftCheck: kế hoạch code cho agent (persona Chloe Nguyen)

> File này là bản hướng dẫn cho coding agent (ví dụ Claude Code) hoặc cho chính bạn.
> Làm **lần lượt từng phase**. Phase trước chạy đúng (đạt "Tiêu chí hoàn thành") thì mới sang phase sau.
> Phần giải thích viết bằng tiếng Việt. Code, tên file, tên biến và nội dung dữ liệu mẫu viết bằng tiếng Anh.


---

## 0. Tóm tắt dự án

**Vấn đề:** ca làm của Chloe ở Harbour Foods (app ShiftPal) hay trùng với lịch thi bơi và xe bus của đội. Cô thường chỉ phát hiện vào tối hôm trước, đến lúc xin đổi ca thì bị từ chối.

**Agent làm gì:**
1. Đọc **thông báo** từ ShiftPal, TeamHub (HLV) và trường (`notifications.json`).
   Thông báo cá nhân (Mom, Instagram...) bị **lọc bỏ trước khi gọi AI**. AI không bao giờ thấy chúng.
2. Dùng **Jev** để phân loại từng thông báo: loại gì, có ngày giờ không, khẩn cấp đến đâu.
3. Dùng **Nemotron** để lấy ngày giờ ra khỏi các thông báo có liên quan đến lịch.
4. So với `calendar.ics` bằng **Python thường** để tìm chỗ trùng.
5. Dùng Jev để chấm mức độ nghiêm trọng của từng lần trùng. Nemotron viết nháp tin nhắn gửi quản lý Dana, sau đó Jev kiểm tra lại bản nháp.
6. Hiển thị tất cả trên web app **Streamlit**.

**Agent KHÔNG làm:** không tự đổi ca, không tự gửi tin, không sửa lịch, không lưu mật khẩu, không đọc chat cá nhân hay mạng xã hội.

**Chia việc giữa AI và code:**

| Việc | Ai làm | Lý do |
|---|---|---|
| Phân loại thông báo, chấm độ khẩn cấp, trả lời có/không | **Jev** (`typesafe/jev-1.14`, Decisions API) | Trả về đáp án có kiểu (typed), có xác suất, rẻ, nhanh |
| Lấy ngày/giờ ra khỏi câu chữ ("tomorrow at 2") | **Nemotron** (`nvidia/nemotron-3-ultra-550b-a55b:free`, Chat API) | Jev không lấy giá trị (ngày, số) ra khỏi văn bản |
| Viết tin nhắn cho Dana | **Nemotron** | Jev không viết chữ |
| Tìm chỗ trùng giờ | **Python** | Phép tính chính xác, test được, không cần AI |

---

## 1. Công nghệ và cấu trúc thư mục

- Python 3.11+
- Phase 1: `fastapi`, `uvicorn`, `requests`, `python-dotenv`, `pytest`; `httpx` phục vụ tests. Phase 2/3 thêm `icalendar` và `streamlit`.
- API key: `OPENROUTER_API_KEY` để trong file `.env`. **Không commit file `.env`.**
- Backend dùng **FastAPI**. Giao diện Streamlit ở Phase 3 sẽ gọi API này.

```
shiftcheck/
├── .env.example                # OPENROUTER_API_KEY=
├── .gitignore                  # .env, data/cache/, __pycache__/
├── requirements.txt
├── README.md
├── data/
│   ├── notifications.json      # Phase 1: thông báo mẫu
│   ├── calendar.ics            # Phase 2: lịch mẫu (script tạo ra)
│   ├── expected.json           # đáp án để chấm điểm
│   └── cache/                  # câu trả lời AI đã lưu (cho demo)
├── shiftcheck/
│   ├── __init__.py
│   ├── config.py               # hằng số: model, URL, ngưỡng, "today" giả
│   ├── models.py               # dataclass: Notification, Decision, Event, Conflict
│   ├── loader.py               # đọc notifications.json, lọc nguồn
│   ├── openrouter.py           # gọi HTTP chung: retry, cache
│   ├── jev_client.py           # gọi Decisions API (Jev)
│   ├── llm_client.py           # gọi Chat API (Nemotron)
│   ├── classify.py             # Phase 1: pipeline phân loại
│   ├── calendar_check.py       # Phase 2: đọc .ics, tìm chỗ trùng
│   ├── drafts.py               # Phase 2: viết + kiểm tra tin nhắn cho Dana
│   └── pipeline.py             # chạy toàn bộ, trả về 1 kết quả cho UI
├── scripts/
│   ├── make_fake_calendar.py   # tạo data/calendar.ics
│   ├── run_phase1.py
│   ├── run_phase2.py
│   └── evaluate.py             # so kết quả với expected.json
├── app.py                      # Phase 3: Streamlit
└── tests/
    ├── test_loader.py
    ├── test_calendar_check.py
    └── test_drafts.py
```

**`config.py` (các giá trị chính):**
```python
OPENROUTER_BASE = "https://openrouter.ai"
JEV_MODEL = "typesafe/jev-1.14"          # nếu lỗi thì thử "typesafe/jev-1.13"
CHAT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
TIMEZONE = "America/Halifax"
FAKE_NOW = "2026-10-22T23:59:00-03:00"   # "hôm nay" trong demo = tối thứ Năm 22/10
ALLOWED_SOURCES = {"ShiftPal", "TeamHub", "Brightspace", "Clinical Placement Office"}
CONFIDENCE_MIN = 0.60                    # dưới mức này thì "cần Chloe xem lại"
TRAVEL_BUFFER_MIN = 30                   # phút đi lại trước/sau ca làm
ALERT_IMPORTANCE_MIN = 2                 # mức quan trọng (0–3) từ đó trở lên mới báo động
```

---

## PHASE 1: Backend, cài đặt AI, dữ liệu giả, phân loại bằng AI

### 1.1 Cài đặt
- Tạo cấu trúc thư mục, `requirements.txt`, `.env.example`, `.gitignore`.
- `README.md`: cách cài (`pip install -r requirements.txt`) và cách chạy từng script.

### 1.2 Dữ liệu giả: `data/notifications.json`

Mỗi object có: `id`, `source`, `sender`, `received_at` (ISO, giờ Halifax), `text`.
Đáp án đúng **không** nằm trong file này mà nằm ở `expected.json` (mục 1.6), để AI không bao giờ thấy đáp án.

```json
[
  {"id": "n1", "source": "ShiftPal", "sender": "ShiftPal",
   "received_at": "2026-10-22T20:15:00-03:00",
   "text": "Swap request declined: Your request to swap Sat Oct 24, 9:00 AM to 3:00 PM was declined. You are still scheduled."},
  {"id": "n2", "source": "ShiftPal", "sender": "ShiftPal",
   "received_at": "2026-10-22T23:58:00-03:00",
   "text": "Swap request declined: Your request to swap Fri Oct 23, 4:00 to 10:00 PM was declined. You are still scheduled."},
  {"id": "n3", "source": "TeamHub", "sender": "Tide Swim - Coach Darcy",
   "received_at": "2026-10-22T22:31:00-03:00",
   "text": "Bus leaves 2:00 sharp tomorrow. Lights out by 10 tonight, warm-up is 6:45 AM Saturday."},
  {"id": "n4", "source": "Clinical Placement Office", "sender": "Clinical Placement Office",
   "received_at": "2026-10-22T09:00:00-03:00",
   "text": "SECOND NOTICE: Immunization records due Oct 30. Winter placements can't be confirmed without updated records. Upload to the placement portal by Fri Oct 30."},
  {"id": "n5", "source": "Brightspace", "sender": "NURS 2100",
   "received_at": "2026-10-22T07:02:00-03:00",
   "text": "Quiz 4 opens Mon Oct 26."},
  {"id": "n6", "source": "ShiftPal", "sender": "ShiftPal",
   "received_at": "2026-10-22T12:10:00-03:00",
   "text": "New schedule posted: You're scheduled Sat Nov 14, 10:00 AM - 4:00 PM at Harbour Foods."},
  {"id": "n7", "source": "TeamHub", "sender": "Tide Swim - Coach Darcy",
   "received_at": "2026-10-22T18:40:00-03:00",
   "text": "Atlantic Winter Champs Nov 28-29 is confirmed! Bus leaves Fri Nov 27 at 2 PM from the Aquatic Centre."},
  {"id": "n8", "source": "Messages", "sender": "Mom",
   "received_at": "2026-10-22T21:12:00-03:00",
   "text": "Good luck this weekend sweetie! Call me Sunday"},
  {"id": "n9", "source": "Instagram", "sender": "Instagram",
   "received_at": "2026-10-23T00:48:00-03:00",
   "text": "maddie.swims and 3 others liked your story."}
]
```
n1–n5 lấy từ ảnh chụp điện thoại của Chloe. n6–n7 là tin thêm vào để thử các trận tháng 11. n8–n9 dùng để thử bước lọc quyền riêng tư.

### 1.3 `loader.py`
- `load_notifications(path) -> list[Notification]`
- `split_by_source(items) -> (allowed, skipped)`: chỉ giữ lại các tin có `source` nằm trong `ALLOWED_SOURCES`.
- **Bắt buộc:** tin trong `skipped` không bao giờ được truyền vào bất kỳ hàm gọi AI nào. Phải có test kiểm tra điều này.

### 1.4 `openrouter.py`: hàm gọi HTTP chung
- `post_json(path, body) -> dict`, gửi kèm header `Authorization: Bearer <OPENROUTER_API_KEY>`.
- **Retry:** khi gặp lỗi 429/500/502/503/524/529 thì thử lại tối đa 3 lần, chờ 2s, 4s, rồi 8s.
- **Cache:** lấy `sha256` của `path + body JSON (sort_keys)` để đặt tên file `data/cache/<hash>.json`.
  - `CACHE_MODE = "readwrite"` (mặc định): có cache thì dùng, chưa có thì gọi API rồi lưu lại.
  - `CACHE_MODE = "readonly"` (chế độ demo): chỉ đọc cache, không gọi mạng. Chưa có cache thì báo lỗi rõ ràng.
- Ghi log `usage.cost` nếu API trả về.

### 1.5 `jev_client.py`: gọi Jev

Endpoint: `POST https://openrouter.ai/api/alpha/decisions`

Định dạng request:
```json
{
  "model": "typesafe/jev-1.14",
  "state": {"source": "...", "sender": "...", "received_at": "...", "text": "..."},
  "questions": {
    "<tên>": {"type": "choice", "instructions": "...", "criteria": {"<nhãn>": "<mô tả>"}},
    "<tên>": {"type": "noul",   "instructions": "...", "criteria": {"true": "...", "false": "..."}},
    "<tên>": {"type": "score",  "instructions": "...", "criteria": ["thấp nhất", "...", "cao nhất"]}
  }
}
```
Định dạng response: `answers.<tên>` gồm:
- choice: `choice`, `confidence`, `probabilities`
- noul: `noul` (xác suất đúng)
- score: `score`, `confidence`, `legend`, `probabilities`
- `type` có thể là `"refusal"`. Khi đó coi là "cần xem lại", **không** để chương trình crash.

Lưu ý quan trọng:
- **Tên câu hỏi (key) không được gửi cho model.** Mọi ý nghĩa phải nằm trong `instructions` và `criteria`. Hãy viết mô tả như đang dặn việc cho người mới vào làm.
- Đây là endpoint **alpha**, định dạng có thể đổi. Gói toàn bộ phần gọi Jev trong file này và kiểm tra key tồn tại trước khi đọc.

Hàm: `ask_jev(state: dict, questions: dict) -> dict[str, Decision]`

### 1.6 `classify.py`: phân loại từng thông báo

Gọi **mỗi thông báo một lần** (loop), không gửi cả file. Ba câu hỏi gửi chung trong **một** request:

```python
NOTIFICATION_QUESTIONS = {
  "category": {
    "type": "choice",
    "instructions": "What kind of notification is this for a student who works retail shifts and swims on a varsity team?",
    "criteria": {
      "new_shift": "A work shift was newly scheduled or its time changed.",
      "swap_result": "The result of a request to swap or drop a work shift.",
      "team_schedule": "A swim meet, practice, warm-up, or team travel time.",
      "deadline": "Something she must submit or complete by a date (forms, records, quizzes).",
      "info_only": "No date-based action is needed."
    }
  },
  "has_datetime": {
    "type": "noul",
    "instructions": "Does the notification name a specific date or time when she must be somewhere or finish something?",
    "criteria": {
      "true": "It names a day, date, or clock time tied to an action or event.",
      "false": "It has no specific date or time tied to an action."
    }
  },
  "urgency": {
    "type": "score",
    "instructions": "How soon does she need to act on this, given the received_at time?",
    "criteria": ["No action needed", "Within the month", "Within the week", "Within 48 hours"]
  }
}
```

Sau khi có câu trả lời của Jev:
- Nếu `category.confidence < CONFIDENCE_MIN` hoặc kết quả là refusal: đặt `needs_review = True`.
- Nếu `has_datetime.noul >= 0.5` và category thuộc `{new_shift, swap_result, team_schedule, deadline}`: gọi **Nemotron** để lấy ngày giờ (mục 1.7).

### 1.7 `llm_client.py`: Nemotron lấy ngày giờ

Endpoint: `POST https://openrouter.ai/api/v1/chat/completions`, `model = CHAT_MODEL`, `temperature = 0`.

Prompt (system):
```
You extract calendar items from one notification. Use received_at to resolve words like
"tomorrow" or "Saturday". Timezone is America/Halifax. Reply with JSON only, no prose:
{"items": [{"title": str, "kind": "shift"|"team"|"deadline",
            "date": "YYYY-MM-DD", "start": "HH:MM"|null, "end": "HH:MM"|null}]}
If there is nothing to extract, reply {"items": []}.
```
User message: nội dung `state` của thông báo, dạng JSON.

Xử lý kết quả:
- Lấy đoạn JSON đầu tiên `{...}` trong câu trả lời (model miễn phí có khi viết thêm chữ).
- Kiểm tra định dạng bằng Python: ngày phải parse được, giờ đúng dạng `HH:MM`.
- Sai định dạng thì thử lại 1 lần. Vẫn sai thì đặt `needs_review = True`.

### 1.8 `expected.json` và `scripts/evaluate.py`

```json
{
  "notifications": {
    "n1": {"category": "swap_result",   "items": [{"date": "2026-10-24", "start": "09:00", "end": "15:00"}]},
    "n2": {"category": "swap_result",   "items": [{"date": "2026-10-23", "start": "16:00", "end": "22:00"}]},
    "n3": {"category": "team_schedule", "items": [{"date": "2026-10-23", "start": "14:00"}, {"date": "2026-10-24", "start": "06:45"}]},
    "n4": {"category": "deadline",      "items": [{"date": "2026-10-30"}]},
    "n5": {"category": "deadline",      "items": [{"date": "2026-10-26"}]},
    "n6": {"category": "new_shift",     "items": [{"date": "2026-11-14", "start": "10:00", "end": "16:00"}]},
    "n7": {"category": "team_schedule", "items": [{"date": "2026-11-27", "start": "14:00"}]},
    "n8": {"skipped": true},
    "n9": {"skipped": true}
  },
  "important_conflicts": ["2026-10-17", "2026-10-23", "2026-10-24", "2026-11-14", "2026-11-28"],
  "low_conflicts": ["2026-11-10"]
}
```
Lưu ý: n5 có thể bị chấm là `deadline` hoặc `info_only`. Cả hai đều chấp nhận được. Ghi chú điều này trong `evaluate.py`.

`evaluate.py` in ra một bảng: id | nhãn mong đợi | nhãn của Jev | confidence | đúng/sai, kèm tổng điểm (ví dụ `Category: 7/7`).

### 1.9 `scripts/run_phase1.py`
Đọc dữ liệu, lọc nguồn, phân loại, lấy ngày giờ, rồi in kết quả dạng bảng và lưu vào `data/phase1_output.json`.

### ✅ Tiêu chí hoàn thành Phase 1
- [ ] `python scripts/run_phase1.py` chạy không lỗi.
- [ ] n8 và n9 hiện là "skipped (personal)", và test chứng minh chúng không được gửi tới AI.
- [ ] Jev phân loại đúng ít nhất 6/7 tin được phép đọc.
- [ ] Nemotron lấy đúng ngày giờ của n1, n2, n3, n6, n7.
- [ ] Chạy lần thứ hai với `CACHE_MODE=readonly` vẫn ra cùng kết quả mà không cần mạng.

---

## PHASE 2: So với `calendar.ics`

### 2.1 `scripts/make_fake_calendar.py`: tạo lịch giả
Tạo `data/calendar.ics` bằng thư viện `icalendar`, với **từng sự kiện riêng lẻ** (không dùng RRULE, để khỏi phải xử lý lịch lặp lại). Mỗi sự kiện có `CATEGORIES` là `WORK`, `SWIM` hoặc `SCHOOL`. Múi giờ `America/Halifax`. Khoảng thời gian: 17/10 đến 29/11/2026.

| Loại | Sự kiện | Thời gian |
|---|---|---|
| SWIM | Swim practice | T2–T6, 05:30–07:00 |
| SWIM | Dryland | Mỗi thứ Hai, 16:00–17:00 |
| SWIM | Tide Classic (home meet) | T7 17/10, 08:00–17:00 |
| SWIM | Team bus to Saint John | T6 23/10, 14:00–18:00 |
| SWIM | Fundy Invitational | T7 24/10 và CN 25/10, 08:00–17:00 |
| SWIM | Team bus home | CN 25/10, 17:00–21:00 |
| SWIM | Bluenose Dual Meet (home) | T7 14/11, 08:00–17:00 |
| SWIM | Atlantic Winter Champs | T7 28/11 và CN 29/11, 08:00–18:00 |
| SCHOOL | NURS 2050 | T2/T4/T6, 08:35–09:55 |
| SCHOOL | NURS 2090 | T3/T5, 10:00–11:00 |
| SCHOOL | Skills lab | T3/T5, 13:30–15:30 |
| SCHOOL | Patho study group (optional) | Mỗi thứ Ba, 19:00–21:00 |
| WORK | Harbour Foods shift (ShiftPal) | T7 17/10 10:00–16:00 · T2 19/10 18:00–22:00 · T4 21/10 17:00–22:00 · T6 23/10 16:00–22:00 · T7 24/10 09:00–15:00 · T3 10/11 18:00–22:00 · T7 14/11 10:00–16:00 · T4 18/11 17:00–22:00 · T7 28/11 09:00–15:00 |

Kết quả mong đợi:
- **5 lần trùng quan trọng:** 17/10, 23/10, 24/10, 14/11, 28/11.
- **1 lần trùng nhẹ:** 10/11 (trùng nhóm học không bắt buộc, không cần báo động).
- **Không báo nhầm:** thứ Hai 19/10, dryland kết thúc 17:00, ca làm bắt đầu 18:00, khoảng cách 60 phút lớn hơn 30 phút đi lại, nên không trùng.

### 2.2 `calendar_check.py`
- `load_events(path) -> list[Event]`: Event gồm `title, start, end, category, source`.
- `events_from_phase1(output) -> list[Event]`: đổi các item có giờ (kind `shift`/`team`) thành Event.
  - Item thiếu `end` thì mặc định team = start + 2 giờ, shift = start + 6 giờ.
  - Item kind `deadline` **không** đưa vào phần so trùng. Chúng được đưa vào danh sách `deadlines` riêng.
- `merge_events(...)`: bỏ sự kiện trùng lặp (cùng ngày, cùng giờ bắt đầu ±15 phút, cùng category). Ví dụ: xe bus 23/10 vừa có trong lịch vừa có trong n3.
- `find_conflicts(events, buffer_min) -> list[Conflict]`:
  - So mỗi sự kiện `WORK` với mọi sự kiện `SWIM`/`SCHOOL`.
  - Hai sự kiện bị coi là trùng nếu `work.start - buffer < other.end` **và** `other.start < work.end + buffer`.
  - **Gom theo ca làm:** mỗi ca làm bị trùng tạo ra **một** Conflict, kèm danh sách mọi sự kiện bị trùng. Ví dụ: ca 24/10 trùng cả Fundy Invitational lẫn giờ khởi động 06:45 lấy từ n3, nhưng vẫn chỉ tính là 1 conflict. Nhờ vậy số conflict quan trọng bằng đúng 5.
  - Chỉ dùng Python, **không gọi AI** ở bước này.

### 2.3 Jev chấm mức độ của từng lần trùng
Mỗi conflict gọi Jev một lần. `state` gồm thông tin hai sự kiện (tiêu đề, ngày, giờ, category) và số ngày còn lại tính từ `FAKE_NOW`.

```python
CONFLICT_QUESTIONS = {
  "conflict_type": {
    "type": "choice",
    "instructions": "A work shift overlaps another commitment. What is the other commitment?",
    "criteria": {
      "competition": "A swim meet or competition day.",
      "team_travel": "Team bus or travel to or from a meet.",
      "training": "A regular practice or dryland session.",
      "class_or_lab": "A required class, lab, or exam.",
      "optional": "An optional or flexible activity such as a study group."
    }
  },
  "importance": {
    "type": "score",
    "instructions": "How important is it to fix this clash for a scholarship athlete who also needs the job for rent?",
    "criteria": ["Can ignore", "Nice to fix", "Should fix", "Must fix"]
  }
}
```
- `alert = round(importance.score) >= ALERT_IMPORTANCE_MIN`
- Confidence thấp hoặc refusal: đặt `needs_review = True` và **vẫn hiển thị**, không tự bỏ qua.

### 2.4 `drafts.py`: tin nhắn cho Dana
1. **Nemotron viết nháp.** Đầu vào là danh sách các conflict có `alert = True`. Yêu cầu: ngắn, lịch sự, liệt kê từng ngày và giờ không đi làm được, ký tên Chloe. Thêm phần "ShiftPal availability" dạng gạch đầu dòng.
2. **Python kiểm tra:** mỗi ngày trong danh sách phải xuất hiện trong bản nháp.
3. **Jev kiểm tra** (noul):
   ```python
   {"draft_ok": {"type": "noul",
     "instructions": "Does the draft mention every conflict date in state.conflicts and no other dates, in a polite tone?",
     "criteria": {"true": "Every listed date appears, no extra dates, polite.",
                  "false": "A date is missing or wrong, or the tone is not polite."}}}
   ```
   `state = {"conflicts": [...], "draft": "..."}`
4. Nếu bước 2 hoặc bước 3 trượt (`noul < 0.8`): viết lại một lần. Vẫn trượt thì gắn cờ "Chloe cần sửa tay".
5. **Không có hàm nào gửi tin nhắn.** Bản nháp chỉ để hiển thị và copy.

### 2.5 `pipeline.py`
`run_all(cache_mode) -> dict` trả về: `notifications` (kết quả phase 1), `skipped`, `conflicts`, `deadlines`, `draft`, `draft_checks`, `evaluation`, `total_cost`.

### 2.6 Test (`pytest`)
- `test_calendar_check.py`: ra đúng 5 lần trùng quan trọng + 1 lần nhẹ, ngày 19/10 không bị báo, và test riêng cho buffer 30 phút. Không cần mạng.
- `test_drafts.py`: bước kiểm tra Python bắt được bản nháp thiếu ngày.
- `test_loader.py`: tin cá nhân không đi vào hàm gọi AI (dùng mock).

### ✅ Tiêu chí hoàn thành Phase 2
- [ ] `python scripts/run_phase2.py` in ra danh sách trùng lịch, deadline và bản nháp cho Dana.
- [ ] Tìm đủ 5/5 lần trùng quan trọng, không báo nhầm, 10/11 được đánh dấu "nhẹ".
- [ ] Hạn nộp hồ sơ tiêm chủng (30/10) nằm trong danh sách deadlines.
- [ ] Bản nháp vượt qua cả hai bước kiểm tra (Python + Jev).
- [ ] `pytest` chạy xanh hết.

---

## PHASE 3: Giao diện Streamlit (`app.py`)

`st.set_page_config(page_title="ShiftCheck", layout="centered")`. Bố cục dọc, xem tốt trên điện thoại.

**Sidebar**
- Toggle **Demo mode (cached AI)**, mặc định bật, tương ứng `CACHE_MODE=readonly`.
- Hiện "Today: Thu Oct 22, 2026 (demo date)".
- Nút **Run ShiftCheck**. Kết quả lưu vào `st.session_state` để không gọi AI lại mỗi lần bấm.
- Tổng chi phí AI (`total_cost`).

**Màn hình chính, theo thứ tự từ trên xuống:**
1. **Alerts:** mỗi lần trùng quan trọng là một thẻ đỏ (`st.error`), ghi: ngày, "Shift 4–10 PM vs Team bus to Saint John 2–6 PM", còn bao nhiêu ngày, loại (competition / team_travel). Sắp theo ngày gần nhất trước.
2. **Low-priority clashes:** thẻ vàng (`st.warning`), ví dụ ngày 10/11.
3. **Deadlines:** danh sách (hồ sơ tiêm chủng 30/10, Quiz 4 ngày 26/10).
4. **Message to Dana:** `st.text_area` cho phép sửa bản nháp. Hiện kết quả kiểm tra (✅ đủ ngày, ✅ Jev xác nhận 0.93). Nút **Copy** dùng `st.code` hoặc copy button. **Không có nút gửi.**
5. **Notifications:** bảng `st.dataframe` gồm nguồn, nội dung, nhãn Jev, confidence, urgency. Tin bị lọc hiện mờ: "Not read: personal".
6. **Tab "How well it works":** bảng từ `evaluate.py` (Category x/7, Conflicts 5/5, False alarms 0).

**Xử lý lỗi trên UI:** thiếu API key, hết cache trong demo mode, hoặc API lỗi 429 thì hiện `st.warning` dễ hiểu, không hiện traceback.

### ✅ Tiêu chí hoàn thành Phase 3
- [ ] `streamlit run app.py` mở được. Demo mode chạy không cần mạng.
- [ ] Ngay phần đầu trang thấy 5 thẻ đỏ đúng ngày.
- [ ] Sửa được bản nháp, không có nút nào gửi tin hay sửa lịch.
- [ ] Mở trên điện thoại (trình duyệt) vẫn đọc dễ.
- [ ] (Không bắt buộc) Deploy lên Streamlit Community Cloud. API key đặt trong Secrets, không đặt trong code.

---

## Quy tắc chung cho coding agent
- Chỉ dùng **dữ liệu giả** trong `data/`. Không kết nối tài khoản thật, không đọc file ngoài thư mục dự án.
- Không hard-code API key. Thiếu key thì báo lỗi rõ ràng.
- Mọi lần gọi AI đều đi qua `openrouter.py` (để có retry, cache và log chi phí).
- Mỗi lần trùng hay quyết định của Jev đều hiện **confidence**. Confidence thấp thì "hỏi Chloe", không tự quyết.
- Làm xong mỗi phase thì chạy tiêu chí hoàn thành và báo kết quả trước khi sang phase sau.

## Chuẩn bị demo (nộp ngày 27/11)
1. Chạy toàn bộ một lần với mạng (`readwrite`) để lưu cache.
2. Quay video 1–2 phút: bấm Run, thấy 5 cảnh báo, sửa tin cho Dana, mở tab "How well it works".
3. Chụp màn hình tab kết quả để đưa vào bài nộp.
