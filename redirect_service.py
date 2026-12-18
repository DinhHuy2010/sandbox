import fastapi
import httpx

app = fastapi.FastAPI()
client = httpx.AsyncClient()

@app.get("/redirect/doi/{doi:path}")
async def redirect_doi(doi: str):
    # Construct the redirect URL based on the DOI
    api_handle_uri = f"https://doi.org/api/handles/{doi}"
    r = await client.get(api_handle_uri)
    d = r.json()
    if "values" in d and len(d["values"]) > 0:
        for value in d["values"]:
            if value.get("type") == "URL":
                api_handle_uri = value.get("data", {}).get("value", api_handle_uri)
                break
    return fastapi.responses.RedirectResponse(url=api_handle_uri)
