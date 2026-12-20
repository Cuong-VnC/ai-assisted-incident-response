"""Exercise a clean copy through Edge. Do not write to the analyst's database."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "local/screenshots"


def test_site(base, tmp):
    OUTPUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 980})
        page.set_default_timeout(15000)
        external = []

        def guard(route):
            if route.request.url.startswith(base):
                route.continue_()
            else:
                external.append(route.request.url.split("?")[0])
                route.abort()

        page.route("**/*", guard)

        def wait(s):
            page.get_by_text(s, exact=True).first.wait_for()
            page.wait_for_timeout(500)
            assert not page.locator('[data-testid="stException"]').count()

        def click(s):
            page.get_by_text(s, exact=True).first.click()
            page.wait_for_timeout(600)

        def capture(name):
            page.wait_for_timeout(400)
            page.mouse.move(0, 0)
            page.locator('[data-testid="stMain"]').evaluate("e=>e.scrollTo(0,0)")
            page.wait_for_timeout(320)
            assert not page.locator('[data-testid="stException"]').count()
            page.screenshot(path=str(OUTPUT / (name + ".png")))
            print(name, flush=True)

        def download():
            with page.expect_download() as down:
                click("Tải báo cáo .md")
            return down.value.path().read_text(encoding="utf8")

        try:
            page.goto(base)
            wait("Hàng đợi điều tra")
            capture("01-hang-doi")
            click("HS-002")
            wait("Diễn biến HS-002")
            click("HS-001")
            wait("Diễn biến HS-001")
            search = page.get_by_placeholder("Mã hồ sơ, máy, sự kiện…")
            search.fill("4699")
            search.press("Enter")
            page.get_by_text("HS-002", exact=True).wait_for(state="hidden")
            search.fill("")
            search.press("Enter")
            wait("HS-002")
            click("Mở")
            wait("Dòng thời gian")
            page.get_by_text("4698", exact=False).filter(has_text="09:00:02").first.click()
            wait("T01")
            capture("02-dieu-tra")
            click("Cảnh báo và IOC")
            wait("Đối chiếu cảnh báo")
            capture("02-chi-tiet-ioc")
            click("Diễn biến")
            click("Cùng máy")
            assert page.get_by_text("Thay đổi giá trị Registry", exact=False).count()
            click("Nhận định")
            wait("Gửi duyệt")
            capture("03-nhan-dinh")
            click("Gemini")
            assert page.get_by_text("Gửi một lần tới Gemini", exact=True).locator("..").count()
            click("Từ nhật ký")
            click("Gửi duyệt")
            wait("Duyệt")
            capture("03-duyet")
            click("Duyệt")
            page.wait_for_timeout(500)
            click("Bác bỏ")
            page.wait_for_timeout(500)
            click("Duyệt")
            wait("Đã duyệt")
            click("Xử lý")
            wait("Quyết định xử lý")
            capture("04-xu-ly")
            page.get_by_label("Căn cứ quyết định").first.fill("Đối chiếu vòng đời tác vụ.")
            click("Lưu quyết định")
            wait("Đã cập nhật hồ sơ.")
            verdict = page.locator('.st-key-cardact [data-testid="stSelectbox"] input').last
            verdict.click()
            verdict.fill("Chưa đủ bằng chứng")
            page.wait_for_timeout(500)
            verdict.press("Enter")
            page.wait_for_timeout(650)
            page.get_by_label("Bàn giao / hẹn kiểm tra lại").first.fill(
                "Kiểm tra lịch sử Task Scheduler và phiếu thay đổi."
            )
            page.get_by_label("Căn cứ quyết định").first.fill(
                "E2 và E3 xác nhận tạo và xóa T01, chưa xác nhận thực thi."
            )
            click("Lưu quyết định")
            wait("Chờ duyệt")
            click("Lịch sử")
            wait("Nhật ký quyết định")
            capture("04-lich-su")
            click("Báo cáo")
            wait("Xem trước")
            assert download().count("ev-") == 3
            capture("05-bao-cao")
            widget = page.locator('[data-testid="stMultiSelect"] input').first
            widget.focus()
            widget.press("Backspace")
            widget.press("Escape")
            page.wait_for_timeout(850)
            assert download().count("ev-") == 2
            click("Nhập dữ liệu")
            wait("Cảnh báo Windows")
            capture("06-nhap")
            folder = tmp / "examples/demo"
            files = page.locator("input[type=file]")
            files.nth(0).set_input_files(
                [str(folder / n) for n in ("events.json", "alerts.json", "manifest.json")]
            )
            wait("Nhập và mở hàng đợi")
            page.locator("input[type=file]").nth(1).set_input_files(
                str(folder / "enriched_alerts.json")
            )
            wait("Đã kiểm tra các tệp.")
            click("Nhập và mở hàng đợi")
            wait("Hàng đợi điều tra")
            click("Đánh giá ML")
            if (tmp / "results/v12/evaluation.json").exists():
                wait("So sánh v1.1 và v1.2")
                wait("Kết quả theo cửa sổ 5 phút")
                capture("v12-ket-qua")
                with page.expect_download() as down:
                    click("Tải so sánh v1.2")
                assert (
                    down.value.path().read_bytes()
                    == (tmp / "results/v12/evaluation.json").read_bytes()
                )
                click("Máy mới")
                wait("Huấn luyện lại khi bỏ từng máy nguồn")
                capture("v12-may-moi")
                click("Phiên tấn công")
                wait("Nhật ký đối chiếu")
                capture("v12-phien")
                click("Đối chứng")
                wait("Tách ảnh hưởng của tập học và ngưỡng")
                capture("v12-doi-chung")
                click("Chấm tại máy")
                wait("Đối chiếu trên cùng một cửa sổ")
                click("Chấm lại v1.2")
                page.get_by_text("Đã đối chiếu 256 cây", exact=False).first.wait_for()
                capture("v12-cham-diem")
                click("Thử nghiệm v1.1")
            if (tmp / "results/v11/evaluation.json").exists():
                wait("So sánh mô hình")
                wait("Hiệu quả phát hiện")
                capture("v11-so-sanh")
                click("Nguyên nhân")
                wait("Tách ảnh hưởng của từng thay đổi")
                capture("v11-nguyen-nhan")
                click("Chấm lại ví dụ")
                wait("Chưa thấy xác thực cục bộ thành công")
                wait("Xác thực từ xa trong giờ trước")
                click("Chấm lại tại máy")
                page.get_by_text("Đã đối chiếu 128 cây", exact=False).first.wait_for()
                capture("v11-cham-diem")
                click("Quy tắc và ML")
            if (tmp / "results/evaluation.json").exists():
                wait("Kết quả kiểm thử")
                capture("07-danh-gia")
                click("Sai số")
                wait("Vì sao bị bỏ sót?")
                capture("08-sai-so")
                click("Chọn ngưỡng")
                wait("Hiệu chỉnh · Ngày 9–12")
                capture("08-nguong")
                click("Trường hợp cụ thể")
                wait("Ví dụ")
                capture("09-minh-chung")
                click("Dữ liệu")
                wait("Phân chia theo thời gian")
                capture("10-du-lieu")
                click("Thử mô hình")
                click("Chạy mô hình")
                wait("Điểm")
                capture("11-thu-mo-hinh")
                click("So sánh")
                with page.expect_download() as down:
                    click("Tải kết quả JSON")
                assert down.value.path().stat().st_size > 500
            else:
                wait("Chưa có kết quả đánh giá")
            assert not external, external
            print("PASS offline UI and downloads", flush=True)
        except Exception:
            print(page.locator("body").inner_text()[-950:])
            page.screenshot(path=str(ROOT / "local/ui-error.png"))
            raise
        finally:
            browser.close()


def main():
    (ROOT / "local").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for d in ("soc", "schema", "examples", "results", ".streamlit"):
            shutil.copytree(ROOT / d, tmp / d, ignore=shutil.ignore_patterns("__pycache__"))
        for f in ("app.py", "style.css"):
            shutil.copyfile(ROOT / f, tmp / f)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.pop("GEMINI_API_KEY", None)
        with (ROOT / "local/browser.log").open("w") as f:
            srv = subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", "app.py", f"--server.port={port}"],
                cwd=tmp,
                env=env,
                stdout=f,
                stderr=f,
            )
            try:
                for _ in range(100):
                    try:
                        with urlopen(url + "/_stcore/health", timeout=1):
                            break
                    except OSError:
                        time.sleep(0.4)
                test_site(url, tmp)
            finally:
                srv.terminate()
                srv.wait(timeout=20)


if __name__ == "__main__":
    main()
