from fastapi import APIRouter, FastAPI

app = FastAPI()
countries = APIRouter(prefix="/countries", tags=["countries"])
files = APIRouter(prefix="/files", tags=["files"])
posts = APIRouter(prefix="/posts", tags=["posts"])


app.include_router(countries)


@app.get("/")
def read_root():
    return {"docs": app.docs_url, "openapi": app.openapi_url, "redoc": app.redoc_url}


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/version")
def version():
    return {"version": "1.0.0"}


@countries.get("")
def get_countries(): ...
@countries.get("/{code}")
def get_country(code: str): ...


@files.post("/upload")
def upload_file(): ...


@files.get("/download/{file_id}")
def download_file(file_id: str): ...


@files.delete("/delete/{file_id}")
def delete_file(file_id: str): ...


@files.get("/info/{file_id}")
def get_file_info(file_id: str): ...


@posts.post("/CreatePost")
def create_post(): ...


@posts.post("/QueryPosts")
def query_posts(post_id: str | None = None, creator: str | None = None): ...


@posts.post("/UpdatePost")
def update_post(post_id: str, content: str): ...


@posts.post("/DeletePost")
def delete_post(post_id: str): ...
