from fastapi import FastAPI,HTTPException, Request, status
from pydantic import BaseModel
from typing import Optional, Any
from fastapi.responses import JSONResponse
from datetime import datetime
from fastapi.exceptions import RequestValidationError
orders_list = [
    {"id": 1, "code": "SP001", "payment_status": "PAID", "method": "BANK_TRANSFER"},
    {"id": 2, "code": "SP002", "payment_status": "UNPAID", "method": "NONE"}
]

order_dict = {order["id"]: order for order in orders_list}

app = FastAPI()

class CreateResponse(BaseModel):
    status_code : int
    message : str
    data : Optional[Any] = None
    errors : Optional[Any] = None
    time_stamp : str
    path : str

def create_response(request: Request, status_code: int, message: str, data = None, errors = None):
    return CreateResponse(
        status_code = status_code,
        message = message,
        data = data,
        errors = errors,
        time_stamp = datetime.now().isoformat(),
        path = request.url.path
    )

@app.exception_handler(Exception)
async def universal_exception_handler(request: Request, exc: Exception):
    response = create_response(request, status.HTTP_500_INTERNAL_SERVER_ERROR, "Failed", errors = str(exc))
    return JSONResponse(
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
        content = response.model_dump()
    )

@app.exception_handler(HTTPException)
async def http_exception(request: Request, exc: HTTPException):
    response = create_response(request, exc.status_code, "Failed", errors = exc.detail)
    return JSONResponse(
        status_code= exc.status_code,
        content = response.model_dump()
    )

@app.exception_handler(RequestValidationError)
def request_validation(request: Request, exc: RequestValidationError):
    response = create_response(request, status.HTTP_422_UNPROCESSABLE_CONTENT, "Validation Failed", errors = exc.errors())
    return JSONResponse(
        status_code= status.HTTP_422_UNPROCESSABLE_CONTENT,
        content= response.model_dump()
    )

@app.get("/orders/{order_id}/payment")
def get_order_id(order_id : int, request: Request):
    try:
        # find = next((id for id in orders_list if id["id"] == order_id), None)
        find = order_dict.get(order_id)
        if find:
            return create_response(request, status.HTTP_200_OK, "Success!", find).model_dump()
        else:
            raise HTTPException(
                status_code= status.HTTP_404_NOT_FOUND,
                detail= "Đơn hàng không tồn tại"
            )
        
    except HTTPException as http_exc:
        raise http_exc
    
    except Exception as e:
        raise Exception(e)
    
