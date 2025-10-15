import os
import uuid
import pandas as pd
import fal_client
import requests
import time
from PIL import Image

# Load your prompts with UID
df = pd.read_csv("extra.csv")

models = ["fal-ai/bytedance/seedream/v4/text-to-image"]

def save_black_image(path, size=(1024, 1024)):
    """Creates and saves a black image at the given path."""
    try:
        img = Image.new("RGB", size, (0, 0, 0))
        img.save(path, "JPEG")
        print(f"🖤 Saved fallback black image to {path}")
    except Exception as e:
        print(f"❌ Failed to save black image: {e}")

def generate_and_save(prompt, uid, model):
    folder = model.replace("/", "_")
    os.makedirs(folder, exist_ok=True)
    save_path = os.path.join(folder, f"{uid}.jpeg")

    try:
        result = fal_client.subscribe(
            model,
            arguments={
                "prompt": prompt,
                "safety_tolerance": "5",
                "enable_safety_checker": False,
                "seed": 42,
                "aspect_ratio": "1:1",
                "image_size": "square_hd",
                "acceleration": "none"
            },
            with_logs=True,
        )
        print(result)

        # Validate and download image
        url = None
        try:
            url = result.get("images")[0].get("url")
        except:
            pass

        try:
            url = result.get("image").get("url") # bria
        except:
            pass

        if not url:
            print(f"⚠️ No image URL returned for UID {uid}.")
            save_black_image(save_path)
            return

        resp = requests.get(url)
        if resp.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(resp.content)
            print(f"✅ Saved {save_path}")
        else:
            print(f"❌ Failed to download {url} ({resp.status_code})")
            save_black_image(save_path)

    except Exception as e:
        print(f"🚨 Error generating image for UID {uid}: {e}")
        save_black_image(save_path)

def main():
    for _, row in df.iterrows():
        for model in models:
            print(f"--- Generating {row['UID']} with {model} ---")
            time.sleep(1)  # avoid rate limits
            generate_and_save(row["Prompt"], row["UID"], model)

if __name__ == "__main__":
    main()
