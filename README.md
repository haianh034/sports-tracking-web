# Sports Tracking Web

Web app theo dõi lịch thi đấu, kết quả, chỉ số cá nhân và tin tức thể thao cho các vận động viên và đội tuyển.

## Chạy Local

```bash
uvicorn main:app --reload --port 8000
```

Hoặc bằng Docker Compose:

```bash
docker compose up --build
```

## Chạy từ xa qua GitHub Codespaces (WFH)

1. Thêm `DATABASE_URL` vào **GitHub Settings → Codespaces → Secrets** (chọn repo này).
2. Vào repo trên GitHub → bấm **Code → Codespaces → Create codespace on main**.
3. Server tự động khởi chạy ở cổng `8000` và mở trình duyệt web.
