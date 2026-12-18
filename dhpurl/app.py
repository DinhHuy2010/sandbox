from fastapi import FastAPI, Query
from packageurl import PackageURL
from packageurl.contrib import purl2url

app = FastAPI()


@app.get("/")
def dontpanic():
    return {"message": "Don't panic!", "docs": app.docs_url, "openapi": app.openapi_url}


@app.get(
    "/api/v1/info",
    summary="Get information about a package URL",
    description="Returns information about a package URL.",
    response_model=dict,
)
def info(
    purl: str = Query(
        ...,
        title="Package URL",
        description="The package URL to get information about.",
        examples=[
            "pkg:npm/@angular/cli@1.0.0",
            "pkg:maven/org.apache.commons/commons-lang3@3.5",
            "pkg:pypi/django@1.11.1",
        ],
    ),
):
    p = PackageURL.from_string(purl)
    return p.to_dict()


@app.get(
    "/api/v1/urls",
    summary="Get URLs for a package URL",
    description="Returns URLs for a package URL.",
    response_model=list,
)
def urls(
    purl: str = Query(
        ...,
        title="Package URL",
        description="The package URL to get URLs for.",
        examples=[
            "pkg:npm/@angular/cli@1.0.0",
            "pkg:maven/org.apache.commons/commons-lang3@3.5",
            "pkg:pypi/django@1.11.1",
        ],
    ),
):
    urls = purl2url.get_inferred_urls(purl)
    return urls
