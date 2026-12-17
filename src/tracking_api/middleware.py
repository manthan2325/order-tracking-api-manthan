from uuid import uuid4

from fastapi import FastAPI,Request,Response
from starlette.middleware.base import RequestResponseEndpoint

def install_request_id_middleware(app: FastAPI) -> None:

    @app.middleware("http")
    async def add_request_id(
        request : Request,
        call_next : RequestResponseEndpoint
    ) -> Response:

        request.state.request_id = f"req-{uuid4().hex}"

        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id

        return response
        
