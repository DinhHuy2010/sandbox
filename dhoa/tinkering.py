import httpx2 as httpx
import msgspec

from dhoa_models_generated import Work

API_URL = "https://api.openalex.org"
client = httpx.Client(base_url=API_URL, timeout=10.0)
resp = client.get("/works/https://doi.org/10.1038/s41586-020-2649-2")

work = msgspec.json.decode(resp.content, type=Work)
# aii = work.abstract_inverted_index
# max_idx = max(i for x in aii.values() for i in x)
# arr = [""] * (max_idx + 1)
# for word, indices in aii.items():
#     for idx in indices:
#         arr[idx] = word
# print(" ".join(arr))
