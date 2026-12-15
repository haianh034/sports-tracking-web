---
title: Sports Tracking Web
emoji: ⚽
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# Sports Tracking Web

Web app theo dõi lịch thi đấu, kết quả, chỉ số cá nhân và tin tức thể thao cho các vận động viên và đội tuyển.

## Chạy Local

```bash
uvicorn main:app --reload --port 8000
```

Hoặc bằng Docker Compose (chạy trên cổng `8000`):

```bash
docker compose up --build
```

## Triển khai trên Hugging Face Spaces (Docker)

- **SDK**: Docker (`app_port: 7860`)
- **Secret bắt buộc**: `DATABASE_URL` (chuỗi kết nối PostgreSQL/Supabase) trong **Settings → Variables and secrets**.
