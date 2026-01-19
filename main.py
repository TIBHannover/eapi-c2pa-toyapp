import requests
import os
import tqdm
from dotenv import load_dotenv

load_dotenv()

# Access variables using os.getenv()
API_key = os.getenv("API_KEY")

BASE_URL = "https://api.europeana.eu/record/v2/search.json"
name = str(input("Enter the name to search: "))
def fetch_data(query, rows=10, media=True):
    params = {
        "wskey": API_key,
        "query": query,
        "rows": rows,
        "media": str(media).lower(),
        "profile": "standard"
    }
    response = requests.get(BASE_URL, params=params)
    response.raise_for_status()
    data = response.json()

    images = []

    for item in data.get("items", []):
        record = {
            "id": item.get("id"),
            "title": item.get("title", [""])[0],
            "thumbnail": None,
            "full_image": None,
            "rights": item.get("rights", [])
        }

        if "edmPreview" in item:
            record["thumbnail"] = item["edmPreview"][0]

        if "edmIsShownBy" in item:
            record["full_image"] = item["edmIsShownBy"][0]
    
        images.append(record)

    return images

def download_file(url, dest_path, timeout=30):
    try:
        with requests.get(url, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            with open(dest_path, "wb") as f, tqdm.tqdm(
                total=total, unit="B", unit_scale=True, desc=os.path.basename(dest_path), leave=False
            ) as bar:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        bar.update(len(chunk))
        return True
    except Exception as e:
        print(f"Failed to download {url}: {e}")
        return False

if __name__ == "__main__":
    path = f"C:\\Users\\manoharas\\Desktop\\C2PA_example\\c2pa-python-example\\tests\\{name}.jpeg".replace(" ", "_")
    results = fetch_data(query=f"{name}", rows=5)
    download_file(results[0]["full_image"], path)
    for item in results:
        print(f"ID: {item['id']}")
        print(f"Title: {item['title']}")
        print(f"Full Image: {item['full_image']}")
        print(f"Thumbnail: {item['thumbnail']}")
        print(f"Rights: {item['rights']}")
        print("-" * 40)

