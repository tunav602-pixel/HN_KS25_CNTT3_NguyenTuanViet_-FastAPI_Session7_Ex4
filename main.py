from fastapi import FastAPI, HTTPException, Request, status
from pydantic import BaseModel
from typing import Optional, Any
from fastapi.responses import JSONResponse
from datetime import datetime
from fastapi.exceptions import RequestValidationError

# -----------------------------------------------------------------------------
# DỮ LIỆU BAN ĐẦU (Mô phỏng Database ban đầu dạng List)
# -----------------------------------------------------------------------------
orders_list = [
    {"id": 1, "code": "SP001", "payment_status": "PAID", "method": "BANK_TRANSFER"},
    {"id": 2, "code": "SP002", "payment_status": "UNPAID", "method": "NONE"},
]

# -----------------------------------------------------------------------------
# PHÂN TÍCH GIẢI PHÁP TỐI ƯU: Chuyển đổi List sang Dict (Look-up Table)
# - Key: order["id"] -> Định dạng số nguyên để tra cứu trực tiếp.
# - Value: Toàn bộ thông tin đơn hàng.
# - Độ phức tạp tìm kiếm giảm từ O(n) xuống O(1), giải quyết triệt để bài toán High Latency.
# -----------------------------------------------------------------------------
order_dict = {order["id"]: order for order in orders_list}

app = FastAPI()


# -----------------------------------------------------------------------------
# ĐỊNH DẠNG OUTPUT CHUẨN (Standard Response Schema)
# Giúp đồng bộ hóa cấu trúc dữ liệu trả về cho đối tác kế toán cả khi thành công lẫn thất bại.
# -----------------------------------------------------------------------------
class CreateResponse(BaseModel):
    status_code: int
    message: str
    data: Optional[Any] = None
    errors: Optional[Any] = None
    time_stamp: str
    path: str


def create_response(
    request: Request, status_code: int, message: str, data=None, errors=None
):
    return CreateResponse(
        status_code=status_code,
        message=message,
        data=data,
        errors=errors,
        time_stamp=datetime.now().isoformat(),
        path=request.url.path,
    )


# =============================================================================
# XỬ LÝ NGOẠI LỆ TOÀN CỤC (EXCEPTION HANDLERS) - CHẶN ĐỨNG CÁC BẪY DỮ LIỆU
# =============================================================================


# -----------------------------------------------------------------------------
# BẪY 2: Xử lý lỗi hệ thống thô (Crash Error - OWASP A05: Security Misconfiguration)
# - Phân tích bảo mật: Nếu lỗi không được bắt, Python sẽ ném Stack Trace (tên file, dòng lỗi)
#   ra client. Kẻ tấn công có thể lợi dụng điều này để dò tìm lỗ hổng hệ thống.
# - Giải pháp: Bọc ngoại lệ `Exception` tổng, ẩn hoàn toàn log kỹ thuật, thay bằng thông báo thân thiện.
# -----------------------------------------------------------------------------
@app.exception_handler(Exception)
async def universal_exception_handler(request: Request, exc: Exception):
    # Thay vì in str(exc) chứa chi tiết lỗi hệ thống ra ngoài, ta ghi log nội bộ (internal log)
    # và trả về một thông báo chung "Internal Server Error" để bảo mật tuyệt đối.
    friendly_error_message = "Hệ thống gặp sự cố ngoài ý muốn. Vui lòng thử lại sau!"

    response = create_response(
        request,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Failed",
        errors=friendly_error_message,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=response.model_dump()
    )


# -----------------------------------------------------------------------------
# BẪY 1: Xử lý ngoại lệ chủ động (HTTPException)
# - Phân tích nghiệp vụ: Dùng để bắt các lỗi logic được chủ động định nghĩa từ trước,
#   ví dụ: Đơn hàng không tồn tại (404 Not Found).
# -----------------------------------------------------------------------------
@app.exception_handler(HTTPException)
async def http_exception(request: Request, exc: HTTPException):
    response = create_response(request, exc.status_code, "Failed", errors=exc.detail)
    return JSONResponse(status_code=exc.status_code, content=response.model_dump())


# -----------------------------------------------------------------------------
# BẪY PHỤ: Xử lý lỗi Validation dữ liệu đầu vào (RequestValidationError)
# - Phân tích: Tránh trường hợp đối tác truyền order_id là chữ (ví dụ: /orders/abc/payment).
# - Hệ thống sẽ tự động phát hiện sai kiểu dữ liệu (int) và trả về HTTP 422 chuẩn RESTful.
# -----------------------------------------------------------------------------
@app.exception_handler(RequestValidationError)
def request_validation(request: Request, exc: RequestValidationError):
    response = create_response(
        request,
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "Validation Failed",
        errors="Định dạng dữ liệu đầu vào không hợp lệ (order_id phải là số nguyên).",
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=response.model_dump()
    )


# =============================================================================
# API ENDPOINT CHÍNH THỨC
# =============================================================================
@app.get("/orders/{order_id}/payment")
def get_order_payment_history(order_id: int, request: Request):
    """
    API lấy lịch sử thanh toán của một đơn hàng dựa trên ID.
    - Input: order_id (int) thông qua Path Parameter.
    - Logic: Tra cứu trực tiếp từ bảng băm order_dict với độ phức tạp O(1).
    """
    try:
        # --- PHÂN TÍCH SO SÁNH CODE ---
        # Giải pháp 1 (Đã loại bỏ): Duyệt mảng tuyến tính O(n)
        # find = next((id for id in orders_list if id["id"] == order_id), None)

        # Giải pháp 2 (Áp dụng): Tra cứu trực tiếp qua Key O(1) bằng hàm .get() tránh lỗi KeyError
        find = order_dict.get(order_id)

        # Kiểm tra nghiệp vụ: Nếu tìm thấy đơn hàng, trả về kết quả thành công HTTP 200
        if find:
            # Chỉ lấy thông tin liên quan đến thanh toán phục vụ đối tác kế toán
            payment_info = {
                "id": find["id"],
                "code": find["code"],
                "payment_status": find["payment_status"],
                "method": find["method"],
            }
            return create_response(
                request, status.HTTP_200_OK, "Success!", payment_info
            ).model_dump()

        # BẪY 1: Nếu không tìm thấy, chủ động ném lỗi HTTP 404 để dừng luồng xử lý
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Đơn hàng không tồn tại trên hệ thống.",
            )

    # Bẫy chặn lỗi 1: Cho phép các HTTPException chủ động đi qua để bộ handler xử lý đúng mã lỗi (404)
    except HTTPException as http_exc:
        raise http_exc

    # Bẫy chặn lỗi 2: Nếu có bất kỳ lỗi logic tính toán hoặc lỗi cú pháp bất ngờ phát sinh bên trong block try,
    # ngoại lệ tổng Exception sẽ bắt lại và ném lên universal_exception_handler để giấu Stack Trace (OWASP A05).
    except Exception:
        # Ở đây ta có thể thực hiện ghi log lỗi thực tế vào hệ thống lưu trữ tập trung (như ELK, Grafana)
        # Ví dụ: logger.error(f"Crash hệ thống: {str(e)}")
        raise Exception("Internal Crash Triggered")
